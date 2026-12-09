// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Embedded formal properties of pe_engine (included at the end of the module only when
// FORMAL is defined). All host and pin inputs are free; any program, any config.
// Proved by verif/formal/run_formal.sh (BMC from reset + k-induction).
  reg f_init = 1'b1;
  always @(posedge clk) f_init <= 1'b0;
  always @* if (f_init) assume (!rst_n);
  // host protocol rule (docs/isa.md §9): EXEC / STEP only while the engine is disabled
  always @* if (exec_valid || step) assume (!en);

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
