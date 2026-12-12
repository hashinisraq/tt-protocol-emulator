// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// Compatibility (frozen spec 6.1) as a sequential equivalence: compat_gold wraps the approved
// Step 1 core, compat_gate the Step 3a core (N = 3). Both get the same input sanitizer, which
// turns every host transaction outside the 6.1 constraints into "no transaction"; on any input
// sequence that meets the constraints the sanitizer is the identity, so equality of the two
// wrappers on all sequences implies equality on the constrained ones. The wrappers expose only
// the compared outputs (uo_out[6:0], uio_out, uio_oe, status[11:0], h_rdata of common reads).
// compat_gold also names the Step 3a-only ALLOW registers with their reset value 0x7FFF, so
// equiv_make pairs them and the proof shows ALLOW stays 0x7FFF under the constraints.
`default_nettype none

module compat_san (
    input  wire        h_valid, input wire [3:0] h_cmd, input wire [7:0] h_addr,
    input  wire [15:0] h_data,
    output wire        v
);
  wire [2:0] op = h_data[15:13];
  wire [7:0] ar = h_data[7:0];
  wire instr_ok = !(op == 3'b010 && ar[7:5] == 3'd7) && !(op == 3'b100 && !ar[7] && ar[4]);
  assign v = h_valid && h_cmd != 4'd10 && h_cmd != 4'd11 &&
             !(h_cmd == 4'd6 && h_data[10:8] != 3'b000) &&
             !(h_cmd == 4'd2 && h_addr[3:0] == 4'd11) &&
             !(h_cmd == 4'd9 && h_addr[3:0] > 4'd6) &&
             !((h_cmd == 4'd1 || h_cmd == 4'd7) && !instr_ok);
endmodule

`define COMPAT_PORTS \
    input  wire clk, input wire rst_n, input wire [4:0] pin_in_lo, input wire [7:0] uio_in, \
    input  wire h_valid, input wire [3:0] h_cmd, input wire [3:0] h_eng, input wire [7:0] h_addr, \
    input  wire [15:0] h_data, input wire h_abort, \
    output wire [6:0] uo, output wire [7:0] uio_o, output wire [7:0] uio_e, \
    output wire [11:0] st, output wire [15:0] rd

`define COMPAT_BODY(CORE) \
  wire v; \
  compat_san u_san (.h_valid(h_valid), .h_cmd(h_cmd), .h_addr(h_addr), .h_data(h_data), .v(v)); \
  wire [15:0] rdata, status; \
  CORE #(.N(3)) u_core (.clk(clk), .rst_n(rst_n), .pin_in_lo(pin_in_lo), .uio_in(uio_in), \
    .uo_pins(uo), .uio_out(uio_o), .uio_oe(uio_e), .h_valid(v), .h_cmd(h_cmd), .h_eng(h_eng), \
    .h_addr(h_addr), .h_data(h_data), .h_abort(h_abort), .h_rdata(rdata), .h_status(status), \
    .dbg_flat(), .flags(), .err()); \
  assign st = status[11:0]; \
  assign rd = (v && (h_cmd == 4'd4 || h_cmd == 4'd9)) ? rdata : \
              (v && h_cmd == 4'd5) ? {4'h0, rdata[11:0]} : 16'h0;

module compat_gold (`COMPAT_PORTS);
  `COMPAT_BODY(pe_core_s1)
  (* keep *) wire [14:0] \u_core.g_eng[0].u_eng.allow_q = 15'h7FFF;
  (* keep *) wire [14:0] \u_core.g_eng[1].u_eng.allow_q = 15'h7FFF;
  (* keep *) wire [14:0] \u_core.g_eng[2].u_eng.allow_q = 15'h7FFF;
endmodule

module compat_gate (`COMPAT_PORTS);
  `COMPAT_BODY(pe_core)
endmodule
