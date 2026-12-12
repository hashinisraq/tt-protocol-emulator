// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Compatibility miter (frozen spec 6.1): Step 3a pe_core against the approved Step 1 pe_core
// (tag step1-approved, d176db7; renamed copies pe_core_s1 / pe_engine_s1 made by
// gen_step1.sh). N = 3 (silicon). Both cores get the same free inputs.
//
// Input constraints (6.1), applied to the host bus whenever h_valid is high:
//   commands 10 (WR_GLB) and 11 (RD_GLB) absent; CTRL[10:8] = 0; WR_CFG address != 11;
//   RD_DBG address <= 6 (both on the decoded register address h_addr[3:0], which both cores
//   use; -DCOMPAT_LITERAL applies them to the 8-bit frame address instead); no instruction word (WR_IMEM / EXEC data) with IN source 7
//   (op 010, args[7:5] = 7) or PUSH bit 4 (op 100, dir 0, args[4] = 1).
//   Commands 12..15 and ENG >= 3 are left unconstrained. No other host rule is assumed
//   (EXEC / STEP to an enabled engine is allowed). Pins and h_abort are free.
// Compared every cycle: uo_out[6:0] (uo_pins), uio_out, uio_oe, status[11:0], and h_rdata
//   in a cycle with a common read: RD_RXF and RD_DBG (address <= 6) all 16 bits, RD_STATUS
//   bits 11:0 (the read returns status, whose bit 12 is ERR-any and outside the contract).
// Not compared (outside the contract): ERR (not readable without RD_GLB), status bit 12+,
//   RD_DBG 7 / 8, PIN_CONFLICT, the lockstep observation ports.
// Power-up: the miter flow gives every register without reset the same initial value (0)
// in both cores (setundef -init -zero); reset is asserted in the first cycle.
`default_nettype none

module fv_compat (
    input wire        clk,
    input wire        rst_n,
    input wire [4:0]  pin_in_lo,
    input wire [7:0]  uio_in,
    input wire        h_valid,
    input wire [3:0]  h_cmd,
    input wire [3:0]  h_eng,
    input wire [7:0]  h_addr,
    input wire [15:0] h_data,
    input wire        h_abort
);
  localparam WR_IMEM = 4'd1, WR_CFG = 4'd2, RD_RXF = 4'd4, RD_STATUS = 4'd5, CTRL = 4'd6,
             EXEC = 4'd7, RD_DBG = 4'd9, WR_GLB = 4'd10, RD_GLB = 4'd11;

  wire [6:0]  a_uo,  b_uo;
  wire [7:0]  a_out, b_out, a_oe, b_oe;
  wire [15:0] a_rd,  b_rd, a_st, b_st;

  pe_core #(.N(3)) u_3a (
    .clk(clk), .rst_n(rst_n), .pin_in_lo(pin_in_lo), .uio_in(uio_in),
    .uo_pins(a_uo), .uio_out(a_out), .uio_oe(a_oe),
    .h_valid(h_valid), .h_cmd(h_cmd), .h_eng(h_eng), .h_addr(h_addr), .h_data(h_data),
    .h_abort(h_abort), .h_rdata(a_rd), .h_status(a_st),
    .dbg_flat(), .flags(), .err(), .pin_conflict());

  pe_core_s1 #(.N(3)) u_s1 (
    .clk(clk), .rst_n(rst_n), .pin_in_lo(pin_in_lo), .uio_in(uio_in),
    .uo_pins(b_uo), .uio_out(b_out), .uio_oe(b_oe),
    .h_valid(h_valid), .h_cmd(h_cmd), .h_eng(h_eng), .h_addr(h_addr), .h_data(h_data),
    .h_abort(h_abort), .h_rdata(b_rd), .h_status(b_st),
    .dbg_flat(), .flags(), .err());

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;

  wire [2:0] w_op = h_data[15:13];
  wire [7:0] w_args = h_data[7:0];
  wire instr_ok = !(w_op == 3'b010 && w_args[7:5] == 3'd7) &&
                  !(w_op == 3'b100 && !w_args[7] && w_args[4]);

  always @* begin
    if (init) assume (!rst_n);
    if (h_valid) begin
      assume (h_cmd != WR_GLB && h_cmd != RD_GLB);
      if (h_cmd == CTRL)               assume (h_data[10:8] == 3'b000);
`ifdef COMPAT_LITERAL                    // the 8-bit frame address, as worded
      if (h_cmd == WR_CFG)             assume (h_addr != 8'd11);
      if (h_cmd == RD_DBG)             assume (h_addr <= 8'd6);
`else                                    // the decoded register address (h_addr[3:0])
      if (h_cmd == WR_CFG)             assume (h_addr[3:0] != 4'd11);
      if (h_cmd == RD_DBG)             assume (h_addr[3:0] <= 4'd6);
`endif
      if (h_cmd == WR_IMEM || h_cmd == EXEC) assume (instr_ok);
    end
  end

  wire common_read = h_valid && (h_cmd == RD_RXF || h_cmd == RD_DBG);
  wire status_read = h_valid && h_cmd == RD_STATUS;

  always @* if (!init) begin
    assert (a_uo == b_uo);
    assert (a_out == b_out);
    assert (a_oe == b_oe);
    assert (a_st[11:0] == b_st[11:0]);
    if (common_read) assert (a_rd == b_rd);
    if (status_read) assert (a_rd[11:0] == b_rd[11:0]);   // RD_STATUS: status[11:0] only
  end
endmodule
