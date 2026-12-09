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
  // Pin ownership: a pin shows the value of the highest-numbered engine that owns it,
  // and is low / not driven when no engine owns it.
  always @* if (fc_ok) begin
    for (fp = 0; fp < 20; fp = fp + 1) begin
      for (fe = 0; fe < N; fe = fe + 1) begin
        fc_higher = 1'b0;
        for (fh = fe + 1; fh < N; fh = fh + 1) fc_higher = fc_higher | e_out_own[20*fh + fp];
        if (e_out_own[20*fe + fp] && !fc_higher) assert (pin_val[fp] == e_out_val[20*fe + fp]);
        fc_higher = 1'b0;
        for (fh = fe + 1; fh < N; fh = fh + 1) fc_higher = fc_higher | e_oe_own[20*fh + fp];
        if (e_oe_own[20*fe + fp] && !fc_higher) assert (pin_oe[fp] == e_oe_val[20*fe + fp]);
      end
      fc_higher = 1'b0;
      for (fe = 0; fe < N; fe = fe + 1) fc_higher = fc_higher | e_out_own[20*fe + fp];
      if (!fc_higher) assert (!pin_val[fp]);
      fc_higher = 1'b0;
      for (fe = 0; fe < N; fe = fe + 1) fc_higher = fc_higher | e_oe_own[20*fe + fp];
      if (!fc_higher) assert (!pin_oe[fp]);
    end
  end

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
    assert (err_q[15:11] == 5'h0);                  // CONFLICT_ANY, PIN_DENIED: not yet
    assert (h_status[12] == |err_q[14:0]);          // ERR_ANY
    assert (h_status[15:13] == 3'h0);
    if (h_valid && h_cmd == 4'd11) begin            // RD_GLB, pre-edge values
      case (fa)
        4'd2, 4'd3: assert (h_rdata == {8'h0, flags_q});
        4'd4:       assert (h_rdata == err_q);
        4'd8, 4'd9: assert (h_rdata[15:12] == 4'h0 && h_rdata[3] == 1'b0 && h_rdata[7] == 1'b0
                            && h_rdata[11] == 1'b0);
        default:    assert (h_rdata == 16'h0);
      endcase
    end
    if (h_valid && h_cmd == 4'd9 && h_eng < N && fa >= 4'd7) assert (h_rdata == 16'h0);
  end
