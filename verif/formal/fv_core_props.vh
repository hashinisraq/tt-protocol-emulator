// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Embedded formal properties of pe_core (included at the end of the module only when
// FORMAL is defined): pin ownership, shared flags, input synchronizer, engine select.
  reg fc_init = 1'b1;
  always @(posedge clk) fc_init <= 1'b0;
  always @* if (fc_init) assume (!rst_n);
  wire fc_ok = !fc_init && rst_n;

  integer fp, fe, fh;
  reg fc_higher;
  // Effective ownership, re-derived from the spec (docs/isa.md 9.4): raw ownership AND the
  // engine's ALLOW bit for the pin; pins 0..4 never.
  function fc_eff;
    input [20*N-1:0] own; input [15*N-1:0] alw; input integer eng; input integer pin;
    begin
      fc_eff = own[20*eng + pin] && pin >= 5 && alw[15*eng + pin - 5];
    end
  endfunction
  // F_RESOLVE_VAL / F_RESOLVE_OE (independently): a pin shows the value (OE) of the highest
  // engine that effectively owns its value (OE), and is low / not driven when none does.
  always @* if (fc_ok) begin
    for (fp = 0; fp < 20; fp = fp + 1) begin
      for (fe = 0; fe < N; fe = fe + 1) begin
        fc_higher = 1'b0;
        for (fh = fe + 1; fh < N; fh = fh + 1) fc_higher = fc_higher | fc_eff(e_out_own, e_allow, fh, fp);
        if (fc_eff(e_out_own, e_allow, fe, fp) && !fc_higher) assert (pin_val[fp] == e_out_val[20*fe + fp]);
        fc_higher = 1'b0;
        for (fh = fe + 1; fh < N; fh = fh + 1) fc_higher = fc_higher | fc_eff(e_oe_own, e_allow, fh, fp);
        if (fc_eff(e_oe_own, e_allow, fe, fp) && !fc_higher) assert (pin_oe[fp] == e_oe_val[20*fe + fp]);
      end
      fc_higher = 1'b0;
      for (fe = 0; fe < N; fe = fe + 1) fc_higher = fc_higher | fc_eff(e_out_own, e_allow, fe, fp);
      if (!fc_higher) assert (!pin_val[fp]);           // F_EFF: nothing outside ALLOW shows
      fc_higher = 1'b0;
      for (fe = 0; fe < N; fe = fe + 1) fc_higher = fc_higher | fc_eff(e_oe_own, e_allow, fe, fp);
      if (!fc_higher) assert (!pin_oe[fp]);            // uio_oe only for an effective OE owner
    end
  end

  // F_CONF_NEXT: PIN_CONFLICT[k] (pin 5+k) latches 2+ effective value owners (pins 5..19) or
  // 2+ effective OE owners (pins 12..19 only); a conflict present before the edge wins over
  // the W1C; writing 0 changes nothing. CONFLICT_ANY = |PIN_CONFLICT, read-only.
  reg [14:0] fc_cond;
  integer fc_nv, fc_no;
  always @* begin
    fc_cond = 15'h0;
    for (fp = 5; fp < 20; fp = fp + 1) begin
      fc_nv = 0; fc_no = 0;
      for (fe = 0; fe < N; fe = fe + 1) begin
        fc_nv = fc_nv + fc_eff(e_out_own, e_allow, fe, fp);
        fc_no = fc_no + fc_eff(e_oe_own, e_allow, fe, fp);
      end
      fc_cond[fp - 5] = fc_nv >= 2 || (fp >= 12 && fc_no >= 2);
    end
  end
  wire [14:0] fc_cw1c = (h_valid && h_cmd == 4'd10 && h_addr[3:0] == 4'd5) ? h_data[14:0] : 15'h0;
  always @(posedge clk) if (fc_ok && $past(fc_ok)) begin
    // the condition uses registered ownership and ALLOW, so a conflict created at edge t (by a
    // drive or by an ALLOW write over existing raw ownership) is latched exactly at edge t+1
    assert (conf_q == (($past(conf_q) & ~$past(fc_cw1c)) | $past(fc_cond)));
    // a denied drive always reaches ERR, also when the engine is restarted or released in
    // that cycle and when the host clears ERR in that cycle
    for (fe = 0; fe < N && fe < 3; fe = fe + 1)
      if ($past(e_pin_denied[fe])) assert (err_q[12 + fe]);
  end
  // engine pin_release is CTRL[8+g] for engines 0..2 only
  always @* if (fc_ok)
    for (fe = 0; fe < N; fe = fe + 1)
      assert (e_release[fe] == (fe < 3 && h_valid && h_cmd == 4'd6 && h_data[8 + fe]));

  // Flags: a flag written by an engine takes that value next cycle unless a higher engine
  // writes the same flag in the same cycle; a host W1S / W1C applies only to flags no engine
  // writes in that cycle (host first, engines after); untouched flags keep their value.
  reg [7:0] fc_written, fc_hset, fc_hclr;
  always @* begin
    fc_written = 8'h0;
    for (fe = 0; fe < N; fe = fe + 1) if (e_flag_we[fe]) fc_written[e_flag_idx[3*fe +: 3]] = 1'b1;
    fc_hset = (h_valid && h_cmd == 4'd10 && h_addr[3:0] == 4'd2) ? h_data[7:0] : 8'h0;
    fc_hclr = (h_valid && h_cmd == 4'd10 && h_addr[3:0] == 4'd3) ? h_data[7:0] : 8'h0;
  end
  always @(posedge clk) if (fc_ok && $past(fc_ok)) begin
    for (fp = 0; fp < 8; fp = fp + 1)
      if (!$past(fc_written[fp])) begin
        if ($past(fc_hset[fp]))      assert (flags_q[fp]);
        else if ($past(fc_hclr[fp])) assert (!flags_q[fp]);
        else                         assert (flags_q[fp] == $past(flags_q[fp]));
      end
  end
  always @* if (fc_ok) begin
    for (fe = 0; fe < N; fe = fe + 1) begin
      fc_higher = 1'b0;
      for (fh = fe + 1; fh < N; fh = fh + 1)
        fc_higher = fc_higher | (e_flag_we[fh] && e_flag_idx[3*fh +: 3] == e_flag_idx[3*fe +: 3]);
      if (e_flag_we[fe] && !fc_higher) assert (flags_d[e_flag_idx[3*fe +: 3]] == e_flag_val[fe]);
    end
  end

  // Input synchronizer: engines see the pins exactly two clocks late.
  always @(posedge clk) if (fc_ok && $past(fc_ok)) begin
    assert (sync1 == $past(raw));
    assert (sync2 == $past(sync1));
  end

  // Engine enables follow CTRL frames only.
  always @(posedge clk) if (fc_ok && $past(fc_ok))
    if (!($past(h_valid) && $past(h_cmd) == CTRL)) assert (en == $past(en));

  // ---------------- Global register block, ERR, BAD_CMD (spec section 9) ----------------
  // Spec-level re-derivation from the host bus, independent of the RTL decode.
  reg        fb_bad;
  reg [15:0] fb_set;
  wire [3:0] fa = h_addr[3:0];
  always @* begin
    fb_bad = 1'b0;
    if (h_valid) begin
      case (h_cmd)
        4'd0, 4'd5, 4'd6:  fb_bad = 1'b0;                              // NOP, RD_STATUS, CTRL
        4'd1, 4'd3, 4'd4:  fb_bad = !(h_eng < N);                      // WR_IMEM, WR_TXF, RD_RXF
        4'd2:              fb_bad = !(h_eng < N) || fa >= 4'd12;       // WR_CFG
        4'd7, 4'd8:        fb_bad = !(h_eng < N) || en[h_eng[1:0]];    // EXEC / STEP while enabled
        4'd9:              fb_bad = !(h_eng < N) || fa >= 4'd9;        // RD_DBG
        4'd10:             fb_bad = fa >= 4'd10 || fa == 4'd0 || fa == 4'd8 || fa == 4'd9;
        4'd11:             fb_bad = fa >= 4'd10;
        default:           fb_bad = 1'b1;                              // 12..15
      endcase
    end
    fb_set = 16'h0;
    for (fe = 0; fe < N && fe < 3; fe = fe + 1) begin
      fb_set[fe]     = e_txf_rej[fe];
      fb_set[4 + fe] = h_valid && h_cmd == 4'd4 && h_eng == fe && !e_rxf_nempty[fe];
      fb_set[8 + fe] = e_push_drop[fe] && !(h_valid && h_cmd == 4'd6 && h_data[4 + fe]);
      fb_set[12 + fe] = e_pin_denied[fe];
    end
    fb_set[3] = h_abort;
    fb_set[7] = fb_bad;
  end
  wire [15:0] fb_w1c = (h_valid && h_cmd == 4'd10 && fa == 4'd4) ? (h_data & 16'h77FF) : 16'h0;

  always @(posedge clk) if (fc_ok && $past(fc_ok)) begin
    // ERR next state: sticky, write-one-to-clear, an event in the clear cycle wins
    assert (err_q == (($past(err_q) & ~$past(fb_w1c)) | $past(fb_set)));
  end
  always @* if (fc_ok) begin
    assert (err_q[15] == 1'b0 && err_q[11] == 1'b0); // bit 11 is not stored (mirror)
    assert (h_status[12] == (|err_q[14:0] || |conf_q));   // ERR_ANY includes CONFLICT_ANY
    assert (h_status[15:13] == 3'h0);
    if (h_valid && h_cmd == 4'd11) begin            // RD_GLB, pre-edge values
      case (fa)
        4'd2, 4'd3: assert (h_rdata == {8'h0, flags_q});
        4'd4:       assert (h_rdata == (err_q | {4'h0, |conf_q, 11'h0}));
        4'd5:       assert (h_rdata == {1'b0, conf_q});
        4'd8, 4'd9: assert (h_rdata[15:12] == 4'h0 && h_rdata[3] == 1'b0 && h_rdata[7] == 1'b0
                            && h_rdata[11] == 1'b0);
        default:    assert (h_rdata == 16'h0);
      endcase
    end
    // RD_DBG 7 / 8: raw ownership of the addressed engine, not masked by ALLOW
    if (h_valid && h_cmd == 4'd9 && h_eng < N && fa == 4'd7)
      assert (h_rdata == {1'b0, e_out_own[20*h_eng[1:0] + 5 +: 15]});
    if (h_valid && h_cmd == 4'd9 && h_eng < N && fa == 4'd8)
      assert (h_rdata == {8'h0, e_oe_own[20*h_eng[1:0] + 12 +: 8]});
    if (h_valid && h_cmd == 4'd9 && h_eng < N && fa >= 4'd9) assert (h_rdata == 16'h0);
  end


  // F_HOST_EXCL: one host transaction per cycle reaches an engine as at most one kind of
  // strobe. The CTRL strobes (restart, release) never coincide with WR_TXF, WR_CFG, WR_IMEM,
  // RD_RXF, EXEC or STEP to the same engine; in particular restart never coincides with a
  // host TX FIFO push. (The engine proof itself does not assume this exclusivity.)
  genvar fx;
  generate
    for (fx = 0; fx < N; fx = fx + 1) begin : g_fv_excl
      wire f_sel  = h_valid && h_eng == fx;          // command addressed to engine fx (spec)
      wire f_ctrl = e_restart[fx] || e_release[fx];
      wire f_other = f_sel && (h_cmd == WR_TXF || h_cmd == WR_CFG || h_cmd == WR_IMEM ||
                               h_cmd == RD_RXF || h_cmd == EXEC || h_cmd == STEP);
      always @* if (!fc_init && rst_n) begin
        assert (!(f_ctrl && f_other));
        if (f_ctrl) assert (h_valid && h_cmd == CTRL);
      end
    end
  endgenerate

`ifdef FV_EXEC_ANY
  // Reachability of the illegal case (checked with yosys-smtbmc -c, see run_formal.sh
  // cover_exec_any): EXEC and STEP to an enabled engine, and the BAD_CMD they set.
  always @(posedge clk) if (fc_ok) begin
    cover (h_valid && h_cmd == 4'd7 && h_eng == 4'd1 && en[1]);
    cover (h_valid && h_cmd == 4'd8 && h_eng == 4'd2 && en[2]);
    cover ($past(fc_ok) && $past(h_valid && h_cmd == 4'd7 && en[0]) && err_q[7]);
  end
`endif
