// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Gate-level testbench with SDF back-annotation and a glitch monitor (M2 G4).
// Same ports as test/tb.v. The routed netlist and an SDF file are given by the Makefile
// (SDF_FILE). Glitch monitor: every bit of uo_out, uio_out and uio_oe; a pulse narrower than
// one clock period (GLITCH_PS) is a glitch, since every output is meant to change at most
// once per clock edge. Counts, the narrowest pulse and the first glitches are kept in
// variables that the cocotb test reads (glitches, transitions, min_pulse, first_*).
`default_nettype none
`timescale 1ns / 1ps

module tb ();
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  tt_um_hashinisraq_protoemu user_project (
      .ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(ena), .clk(clk), .rst_n(rst_n));

`ifdef SDF_FILE
  initial $sdf_annotate(`SDF_FILE, user_project);
`endif

  parameter real GLITCH_PS = 33334.0;
`ifdef MON_SELFTEST
  // monitor self-test: a 1 ns pulse on uo_out[0] as seen by the monitor, 50 us after start
  reg st_pulse = 1'b0;
  initial begin #50000; st_pulse = 1'b1; #1; st_pulse = 1'b0; end
  wire [23:0] mon = {uio_oe, uio_out, uo_out} ^ {23'h0, st_pulse};
`else
  wire [23:0] mon = {uio_oe, uio_out, uo_out};
`endif
  reg  [23:0] mon_q;
  real        last_t [0:23];
  integer     glitches, transitions, first_bit, i;
  real        min_pulse, first_t, first_w;
  reg         armed;                         // set at the first release of reset
  always @(posedge rst_n) armed = 1'b1;
  real        clk_t, min_c2o;                // smallest clk rise -> output change (annotation check)
  always @(posedge clk) clk_t = $realtime * 1000.0;
  initial begin
    glitches = 0; transitions = 0; first_bit = -1; min_pulse = 1.0e12; first_t = 0; first_w = 0;
    armed = 1'b0; clk_t = 0.0; min_c2o = 1.0e12;
    for (i = 0; i < 24; i = i + 1) last_t[i] = 0.0;
    mon_q = 24'h0;
  end
  always @(mon) begin
    for (i = 0; i < 24; i = i + 1)
      if (mon[i] !== mon_q[i]) begin
        if (armed) begin
          transitions = transitions + 1;
          if (clk_t > 0.0 && $realtime * 1000.0 - clk_t < min_c2o) min_c2o = $realtime * 1000.0 - clk_t;
          if ($realtime * 1000.0 - last_t[i] < min_pulse) min_pulse = $realtime * 1000.0 - last_t[i];
          if ($realtime * 1000.0 - last_t[i] < GLITCH_PS) begin
            glitches = glitches + 1;
            if (first_bit < 0) begin
              first_bit = i; first_t = $realtime; first_w = $realtime * 1000.0 - last_t[i];
            end
          end
        end
        last_t[i] = $realtime * 1000.0;
      end
    mon_q = mon;
  end
endmodule
