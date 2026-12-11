// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
// Formal harness for pe_core (3 engines, as on silicon): every input is free.
// The properties are embedded in pe_core (fv_core_props.vh) and pe_engine (FORMAL only).
`default_nettype none
module fv_core (
    input wire clk, input wire rst_n, input wire [4:0] pin_in_lo, input wire [7:0] uio_in,
    input wire h_valid, input wire [3:0] h_cmd, input wire [3:0] h_eng, input wire [7:0] h_addr,
    input wire [15:0] h_data, input wire h_abort
);
  wire [6:0] uo_pins; wire [7:0] uio_out, uio_oe, flags; wire [15:0] h_rdata, h_status, err;
  wire [14:0] pin_conflict;
  wire [128*3-1:0] dbg_flat;
  pe_core #(.N(3)) dut (.clk(clk), .rst_n(rst_n), .pin_in_lo(pin_in_lo), .uio_in(uio_in),
    .uo_pins(uo_pins), .uio_out(uio_out), .uio_oe(uio_oe), .h_valid(h_valid), .h_cmd(h_cmd),
    .h_eng(h_eng), .h_addr(h_addr), .h_data(h_data), .h_abort(h_abort), .h_rdata(h_rdata),
    .h_status(h_status), .dbg_flat(dbg_flat), .flags(flags), .err(err),
    .pin_conflict(pin_conflict));
endmodule
