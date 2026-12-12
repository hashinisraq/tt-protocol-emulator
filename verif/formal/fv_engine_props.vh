// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Embedded formal properties of pe_engine (included at the end of the module only when
// FORMAL is defined). All host and pin inputs are free; any program, any config.
// Proved by verif/formal/run_formal.sh (BMC from reset + k-induction).
  reg f_init = 1'b1;
  always @(posedge clk) f_init <= 1'b0;
  always @* if (f_init) assume (!rst_n);
  // host protocol rule (docs/isa.md §9): EXEC / STEP only while the engine is disabled.
  // FV_EXEC_ANY drops the rule: the illegal case (BAD_CMD, command still executes) is then
  // part of the proof as well (run_formal.sh proofs engine_exec_any / core_exec_any).
`ifndef FV_EXEC_ANY
  always @* if (exec_valid || step) assume (!en);
`endif

  wire f_ok = !f_init && rst_n;

  // ---------------- FIFO bookkeeping ----------------
  always @(posedge clk) if (f_ok) begin
    assert (tx_cnt <= 3'd4 && rx_cnt <= 3'd4);
    assert (txf_full == (tx_cnt == 3'd4));
    assert (rxf_nempty == (rx_cnt != 3'd0));
    assert (osr_cnt <= 5'd16 && isr_cnt <= 5'd16);
  end
  // the engine never pops an empty TX FIFO and never overflows the RX FIFO
  always @* if (f_ok && !restart) begin
    if (tx_pop)  assert (tx_cnt != 3'd0);
    if (rx_push) assert (rx_cnt != 3'd4 || rxf_pop);
  end

  // ---------------- FIFO ordering: track one arbitrary word through each FIFO ----------------
  // A free input picks one accepted push; its data must come out after exactly the words
  // that were in front of it, unchanged.
  (* anyseq *) reg f_pick_tx, f_pick_rx;
  reg        ft_v, fr_v;
  reg [2:0]  ft_pos, fr_pos;      // words in front of the tracked word
  reg [15:0] ft_d, fr_d;
  always @(posedge clk) begin
    if (!rst_n || restart) begin
      ft_v <= 1'b0; fr_v <= 1'b0;
    end else begin
      // TX: host pushes, engine pops
      if (ft_v) begin
        if (tx_pop) begin
          if (ft_pos == 3'd0) ft_v <= 1'b0;
          else ft_pos <= ft_pos - 3'd1;
        end
      end else if (tx_push_ok && f_pick_tx) begin
        ft_v <= 1'b1; ft_d <= txf_wdata; ft_pos <= tx_cnt - {2'b0, tx_pop};
      end
      // RX: engine pushes, host pops
      if (fr_v) begin
        if (rx_pop_ok) begin
          if (fr_pos == 3'd0) fr_v <= 1'b0;
          else fr_pos <= fr_pos - 3'd1;
        end
      end else if (rx_push && f_pick_rx) begin
        fr_v <= 1'b1; fr_d <= rx_push_data; fr_pos <= rx_cnt - {2'b0, rx_pop_ok};
      end
    end
  end
  always @* if (f_ok && !restart) begin
    if (ft_v && tx_pop && ft_pos == 3'd0) assert (tx_head == ft_d);      // TX order and data
    if (fr_v && rxf_pop && fr_pos == 3'd0) assert (rxf_rdata == fr_d);   // RX order and data
  end
  // inductive strengthening
  always @(posedge clk) if (f_ok) begin
    if (ft_v) assert (ft_pos < tx_cnt && tx_mem[tx_rd + ft_pos[1:0]] == ft_d);
    if (fr_v) assert (fr_pos < rx_cnt && rx_mem[rx_rd + fr_pos[1:0]] == fr_d);
  end

  // ---------------- line coder: stuffing guarantee ----------------
  // With bit stuffing on and the config unchanged since the last restart / lc reset, the
  // run counter never passes STUFF_N: at most STUFF_N data bits of a run go out (or come
  // in) before a stuff bit.
  reg f_cfg_dirty;
  always @(posedge clk) begin
    if (!rst_n || restart) f_cfg_dirty <= 1'b0;
    else if (cfg_we) f_cfg_dirty <= 1'b1;
  end
  // (STUFF_ANY with STUFF_N = 1 is excluded: the stuff bit itself starts the next run.)
  always @(posedge clk) if (f_ok && !f_cfg_dirty && stuff_n != 4'd0 &&
                            (!stuff_any || stuff_n >= 4'd2) &&
                            (lc_mode == 2'd1 || lc_mode == 2'd2)) begin
    assert (lc_run <= stuff_n);
    assert (lc_stuff == (lc_run == stuff_n));   // a stuff bit is pending exactly at STUFF_N
  end

  // ---------------- error outputs (Step 1) ----------------
  // txf_rej: a host push that the FIFO does not take (full and no engine pop this cycle)
  always @* if (f_ok) assert (txf_rej == (txf_push && txf_full && !tx_pop));
  // push_drop: only a noblock PUSH that finds the RX FIFO full (and no host pop) drops a word
  always @* if (f_ok && push_drop) begin
    assert (issue && op == 3'd4 && !args[7] && !args[5]);
    assert (rx_cnt == 3'd4 && !rxf_pop);
    assert (!rx_push && !stall);
  end

  // ---------------- pin ownership (Step 3a, docs/isa.md 9.4) ----------------
  wire [19:0] f_own_all = out_own | oe_own;
  always @(posedge clk) if (f_ok && $past(f_ok)) begin
    // ALLOW register: reset 0x7FFF, changes only through a WR_CFG to address 11
    if ($past(cfg_we) && $past(cfg_addr) == 4'd11) assert (allow == $past(cfg_wdata[14:0]));
    else                                            assert (allow == $past(allow));
    // F_RELEASE: release clears raw ownership and stored values on every pin, and wins over
    // any drive of the same cycle
    if ($past(pin_release)) begin
      assert (out_own == 20'h0 && oe_own == 20'h0 && out_val == 20'h0 && oe_val == 20'h0);
    end else begin
      // without release, raw ownership never shrinks (restart and ALLOW do not touch it)
      assert ((out_own & $past(out_own)) == $past(out_own));
      assert ((oe_own & $past(oe_own)) == $past(oe_own));
      // F_ALLOW_KEEP / no drive, no change: with no instruction issued, raw state holds
      if (!$past(issue)) begin
        assert (out_own == $past(out_own) && out_val == $past(out_val));
        assert (oe_own == $past(oe_own) && oe_val == $past(oe_val));
      end
      // a pin 5..19 that becomes owned while outside ALLOW was a denied drive
      if (|((f_own_all & ~$past(f_own_all) & ~{$past(allow), 5'b0}) & 20'hFFFE0))
        assert ($past(pin_denied));
    end
  end
  // "issue" = an instruction is presented on a tick (or by EXEC / STEP), whether it then
  // completes or stalls: a stalled instruction is presented again on every tick and applies
  // its side-set each time. All drive events happen in issue cycles.
  always @* if (f_ok) begin
    // PIN_DENIED needs a drive event, so an issue cycle (ALLOW changes alone never set it)
    if (pin_denied) assert (issue);
  end
  // Every drive event outside ALLOW sets PIN_DENIED, whatever else happens in that cycle:
  // restart and pin_release are free inputs and not excluded here, so neither suppresses it.
  reg [39:0] f_dr_side, f_dr_ed;
  always @* begin
    f_dr_side = drv(side_base, {2'b0, sc}, {13'b0, sv});
    f_dr_ed   = drv(ed_base, ed_cnt, ed_val);
  end
  always @* if (f_ok && issue) begin
    // side-set, also of an instruction that stalls in this cycle
    if (side_en && |(f_dr_side[39:25] & ~allow)) assert (pin_denied);
    // the instruction's own drive (OUT / SET / MOV pins or pindirs, line coder) when it completes
    if (!stall && ed_valid && |(f_dr_ed[39:25] & ~allow)) assert (pin_denied);
    // and nothing else sets it
    if (pin_denied) assert ((side_en && |(f_dr_side[39:25] & ~allow)) ||
                            (!stall && ed_valid && |(f_dr_ed[39:25] & ~allow)));
  end
  always @(posedge clk) if (f_ok && $past(f_ok) && $past(pin_denied) && !$past(pin_release))
    assert (|(f_own_all[19:5] & ~$past(allow)));

  // ---------------- divider (frozen spec, Step 3b section "Fractional CLKDIV") ----------------
  // In every enabled cycle acc advances by 256 and wraps by div when it reaches it, whatever
  // the host does in that cycle (EXEC / STEP included); restart clears it; disabled: holds.
  always @(posedge clk) if (f_ok && $past(f_ok)) begin
    if ($past(restart))      assert (acc == 25'd0);
    else if (!$past(en))     assert (acc == $past(acc));
    else if ($past(acc) + 25'd256 >= $past(div)) assert (acc == $past(acc) + 25'd256 - $past(div));
    else                     assert (acc == $past(acc) + 25'd256);
  end
  // EXEC (never in the same cycle as STEP: one host command per cycle) never touches the
  // delay counter (an ordinary tick in that cycle is consumed: no
  // decrement); STEP clears it before executing, so afterwards it holds the executed
  // instruction's delay. Holds with and without the host rule (FV_EXEC_ANY).
  always @(posedge clk) if (f_ok && $past(f_ok) && !$past(restart) && $past(exec_valid) && !$past(step))
    assert (delay == $past(delay));
