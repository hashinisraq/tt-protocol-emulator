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
  // writes the same flag in the same cycle; unwritten flags keep their value.
  reg [7:0] fc_written;
  always @* begin
    fc_written = 8'h0;
    for (fe = 0; fe < N; fe = fe + 1) if (e_flag_we[fe]) fc_written[e_flag_idx[3*fe +: 3]] = 1'b1;
  end
  always @(posedge clk) if (fc_ok && $past(fc_ok)) begin
    for (fp = 0; fp < 8; fp = fp + 1)
      if (!$past(fc_written[fp])) assert (flags_q[fp] == $past(flags_q[fp]));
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
