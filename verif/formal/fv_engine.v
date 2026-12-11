// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
// Formal harness for pe_engine: every host and pin input is free.
// The properties are embedded in the module (fv_engine_props.vh, FORMAL only).
`default_nettype none
module fv_engine (
    input wire clk, input wire rst_n, input wire en, input wire restart, input wire pin_release,
    input wire cfg_we, input wire [3:0] cfg_addr, input wire [15:0] cfg_wdata,
    input wire imem_we, input wire [4:0] imem_addr, input wire [15:0] imem_wdata,
    input wire txf_push, input wire [15:0] txf_wdata, input wire rxf_pop,
    input wire exec_valid, input wire [15:0] exec_instr, input wire step,
    input wire [19:0] pins_in, input wire [7:0] flags_in
);
  wire txf_full, txf_rej, rxf_nempty, flag_we, flag_val, irq, push_drop, pin_denied;
  wire [14:0] allow;
  wire [15:0] rxf_rdata;
  wire [19:0] out_val, out_own, oe_val, oe_own;
  wire [2:0] flag_idx;
  wire [127:0] dbg;
  pe_engine dut (.clk(clk), .rst_n(rst_n), .en(en), .restart(restart), .pin_release(pin_release), .cfg_we(cfg_we),
    .cfg_addr(cfg_addr), .cfg_wdata(cfg_wdata), .imem_we(imem_we), .imem_addr(imem_addr),
    .imem_wdata(imem_wdata), .txf_push(txf_push), .txf_wdata(txf_wdata), .txf_full(txf_full), .txf_rej(txf_rej),
    .rxf_pop(rxf_pop), .rxf_rdata(rxf_rdata), .rxf_nempty(rxf_nempty),
    .exec_valid(exec_valid), .exec_instr(exec_instr), .step(step), .pins_in(pins_in),
    .flags_in(flags_in), .out_val(out_val), .out_own(out_own), .oe_val(oe_val),
    .oe_own(oe_own), .flag_we(flag_we), .flag_idx(flag_idx), .flag_val(flag_val), .irq(irq), .push_drop(push_drop),
    .allow(allow), .pin_denied(pin_denied),
    .dbg(dbg));
endmodule
