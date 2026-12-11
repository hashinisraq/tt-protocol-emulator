/*
 * Copyright (c) 2026 Hashin Israq
 * SPDX-License-Identifier: Apache-2.0
 *
 * pe_core: N engines + pin mux + input synchronizers + shared flags +
 * parallel host bus (one transaction per cycle). Cycle-exact implementation
 * of model/sim.py class Chip (Chip.cycle). The SPI host front end wraps this.
 *
 * Host bus: h_valid with h_cmd/h_eng/h_addr/h_data for one cycle.
 *   Reads (RD_RXF=4, RD_STATUS=5, RD_DBG=9, RD_GLB=11): h_rdata is valid combinationally
 *   in the same cycle (pre-edge state); RD_RXF pops at the edge.
 *   Writes (WR_IMEM=1, WR_CFG=2, WR_TXF=3, CTRL=6, EXEC=7, STEP=8, WR_GLB=10) act at the
 *   edge. Commands 12..15 are invalid (BAD_CMD).
 * Global registers (WR_GLB / RD_GLB, h_addr[3:0]; docs/isa.md section 9):
 *   0 TS (not yet, reads 0, read-only)   1 TS_DIV (not yet)   2 FLAGS / W1S   3 FLAGS / W1C
 *   4 ERR (W1C)   5 PIN_CONFLICT (W1C)   6 IRQ, 7 IRQ_CFG (not yet)   8 TX_LEVEL   9 RX_LEVEL
 *   10..15 reserved (BAD_CMD).
 * ERR: [2:0] TXF_OVF  [3] SPI_ABORT  [6:4] RXF_UDF  [7] BAD_CMD  [10:8] PUSH_DROP
 *      [11] CONFLICT_ANY (read-only, = |PIN_CONFLICT)  [14:12] PIN_DENIED.
 *   Sticky, write-one-to-clear; an event in the same cycle as the clear wins.
 * Pin ownership (docs/isa.md section 9.4): effective ownership = raw ownership (engine out_own
 *   / oe_own) AND the engine's ALLOW (cfg 11, pins 5..19; pins 0..4 never). Value and OE are
 *   resolved independently, highest effective owner wins. PIN_CONFLICT[k] (pin 5+k) latches
 *   2+ effective value owners (pins 5..19) or 2+ effective OE owners (pins 12..19); a present
 *   conflict wins over its W1C. CTRL[10:8] releases engine 0..2's pins. RD_DBG 7 / 8 return
 *   raw value ownership of pins 5..19 / raw OE ownership of pins 12..19.
 */
`default_nettype none

module pe_core #(
    parameter N = 4
) (
    input  wire          clk,
    input  wire          rst_n,
    // pins
    input  wire [4:0]    pin_in_lo,   // engine pins 0..4   (ui[3..7])
    input  wire [7:0]    uio_in,      // engine pins 12..19
    output wire [6:0]    uo_pins,     // engine pins 5..11  (uo[0..6])
    output wire [7:0]    uio_out,
    output wire [7:0]    uio_oe,
    // host bus
    input  wire          h_valid,
    input  wire [3:0]    h_cmd,
    input  wire [3:0]    h_eng,
    input  wire [7:0]    h_addr,
    input  wire [15:0]   h_data,
    input  wire          h_abort,     // SPI frame aborted by CS (pulse from pe_host_spi)
    output reg  [15:0]   h_rdata,
    output wire [15:0]   h_status,    // same layout as RD_STATUS
    // lockstep observation
    output wire [128*N-1:0] dbg_flat,
    output wire [7:0]    flags,
    output wire [15:0]   err,         // stored ERR bits (bit 11 is computed, reads via RD_GLB)
    output wire [14:0]   pin_conflict
);

  localparam WR_IMEM = 4'd1, WR_CFG = 4'd2, WR_TXF = 4'd3, RD_RXF = 4'd4,
             RD_STATUS = 4'd5, CTRL = 4'd6, EXEC = 4'd7, STEP = 4'd8, RD_DBG = 4'd9,
             WR_GLB = 4'd10, RD_GLB = 4'd11;
  localparam G_TS = 4'd0, G_FLAGS_SET = 4'd2, G_FLAGS_CLR = 4'd3, G_ERR = 4'd4,
             G_PIN_CONFLICT = 4'd5, G_TX_LEVEL = 4'd8, G_RX_LEVEL = 4'd9;
  localparam NE = (N < 3) ? N : 3;      // engines that report in ERR

  // ---------------- per-engine wiring ----------------
  wire [20*N-1:0] e_out_val, e_out_own, e_oe_val, e_oe_own;
  wire [N-1:0]    e_flag_we, e_flag_val, e_irq, e_txf_full, e_rxf_nempty;
  wire [N-1:0]    e_txf_rej, e_push_drop, e_restart, e_release, e_pin_denied;
  wire [15*N-1:0] e_allow;
  wire [3*N-1:0]  e_flag_idx;
  wire [16*N-1:0] e_rxf_rdata;

  reg  [N-1:0]    en;
  reg  [7:0]      flags_q;
  reg  [19:0]     sync1, sync2;

  wire            sel_valid = h_valid && (h_eng < N);

  genvar g;
  generate
    for (g = 0; g < N; g = g + 1) begin : g_eng
      wire sel = sel_valid && (h_eng == g);
      assign e_restart[g] = h_valid && h_cmd == CTRL && h_data[4+g];
      if (g < 3) begin : g_rel
        assign e_release[g] = h_valid && h_cmd == CTRL && h_data[8+g];
      end else begin : g_norel
        assign e_release[g] = 1'b0;
      end
      pe_engine u_eng (
        .clk        (clk),
        .rst_n      (rst_n),
        .en         (en[g]),
        .restart    (e_restart[g]),
        .pin_release(e_release[g]),
        .cfg_we     (sel && h_cmd == WR_CFG),
        .cfg_addr   (h_addr[3:0]),
        .cfg_wdata  (h_data),
        .imem_we    (sel && h_cmd == WR_IMEM),
        .imem_addr  (h_addr[4:0]),
        .imem_wdata (h_data),
        .txf_push   (sel && h_cmd == WR_TXF),
        .txf_wdata  (h_data),
        .txf_full   (e_txf_full[g]),
        .txf_rej    (e_txf_rej[g]),
        .rxf_pop    (sel && h_cmd == RD_RXF),
        .rxf_rdata  (e_rxf_rdata[16*g +: 16]),
        .rxf_nempty (e_rxf_nempty[g]),
        .exec_valid (sel && h_cmd == EXEC),
        .exec_instr (h_data),
        .step       (sel && h_cmd == STEP),
        .pins_in    (sync2),
        .flags_in   (flags_q),
        .out_val    (e_out_val[20*g +: 20]),
        .out_own    (e_out_own[20*g +: 20]),
        .oe_val     (e_oe_val[20*g +: 20]),
        .oe_own     (e_oe_own[20*g +: 20]),
        .flag_we    (e_flag_we[g]),
        .flag_idx   (e_flag_idx[3*g +: 3]),
        .flag_val   (e_flag_val[g]),
        .irq        (e_irq[g]),
        .push_drop  (e_push_drop[g]),
        .allow      (e_allow[15*g +: 15]),
        .pin_denied (e_pin_denied[g]),
        .dbg        (dbg_flat[128*g +: 128])
      );
    end
  endgenerate

  // ---------------- pin resolution: highest engine that effectively owns the pin wins -----
  // effective ownership = raw ownership AND ALLOW (pins 5..19); value and OE independent
  wire [20*N-1:0] e_out_eff, e_oe_eff;
  generate
    for (g = 0; g < N; g = g + 1) begin : g_eff
      assign e_out_eff[20*g +: 20] = e_out_own[20*g +: 20] & {e_allow[15*g +: 15], 5'b0};
      assign e_oe_eff[20*g +: 20]  = e_oe_own[20*g +: 20]  & {e_allow[15*g +: 15], 5'b0};
    end
  endgenerate

  reg [19:0] pin_val, pin_oe;
  reg [19:0] v_seen, v_dup, o_seen, o_dup;
  integer p, e;
  always @* begin
    pin_val = 20'h0;
    pin_oe  = 20'h0;
    v_seen = 20'h0; v_dup = 20'h0; o_seen = 20'h0; o_dup = 20'h0;
    for (p = 0; p < 20; p = p + 1)
      for (e = 0; e < N; e = e + 1) begin
        if (e_out_eff[20*e + p]) begin
          pin_val[p] = e_out_val[20*e + p];
          v_dup[p]   = v_dup[p] | v_seen[p];
          v_seen[p]  = 1'b1;
        end
        if (e_oe_eff[20*e + p]) begin
          pin_oe[p] = e_oe_val[20*e + p];
          o_dup[p]  = o_dup[p] | o_seen[p];
          o_seen[p] = 1'b1;
        end
      end
  end
  // conflict condition (pins 5..19 in bits 14:0): OE has no effect on output-only pins 5..11
  wire [14:0] conf_cond = v_dup[19:5] | {o_dup[19:12], 7'b0};

  assign uo_pins = pin_val[11:5];
  assign uio_out = pin_val[19:12];
  assign uio_oe  = pin_oe[19:12];

  // ---------------- 2-flop input synchronizer ----------------
  wire [19:0] raw = {uio_in, pin_val[11:5], pin_in_lo};

  // ---------------- global register decode ----------------
  wire [3:0] g_addr  = h_addr[3:0];
  wire       glb_wr  = h_valid && h_cmd == WR_GLB;
  wire       glb_rd  = h_valid && h_cmd == RD_GLB;
  wire       host_fset = glb_wr && g_addr == G_FLAGS_SET;
  wire       host_fclr = glb_wr && g_addr == G_FLAGS_CLR;
  wire       err_w1c   = glb_wr && g_addr == G_ERR;
  wire       conf_w1c  = glb_wr && g_addr == G_PIN_CONFLICT;

  // ---------------- flags: host write first, then engines in index order (higher wins) ----
  reg [7:0] flags_d;
  integer f;
  always @* begin
    flags_d = flags_q;
    if (host_fset) flags_d = flags_d | h_data[7:0];
    if (host_fclr) flags_d = flags_d & ~h_data[7:0];
    for (f = 0; f < N; f = f + 1)
      if (e_flag_we[f]) flags_d[e_flag_idx[3*f +: 3]] = e_flag_val[f];
  end
  assign flags = flags_q;

  // ---------------- ERR: sticky error register, write-one-to-clear (events win) ----------
  wire eng_cmd = h_cmd == WR_IMEM || h_cmd == WR_CFG || h_cmd == WR_TXF || h_cmd == RD_RXF ||
                 h_cmd == EXEC || h_cmd == STEP || h_cmd == RD_DBG;
  reg        bad_cmd;
  reg [15:0] err_set;
  reg [15:0] err_q;
  integer x;
  always @* begin
    bad_cmd = 1'b0;
    if (h_valid) begin
      if (h_cmd >= 4'd12)                                   bad_cmd = 1'b1;   // invalid command
      if (eng_cmd && !(h_eng < N))                          bad_cmd = 1'b1;   // no such engine
      if (h_cmd == WR_CFG && g_addr >= 4'd12)               bad_cmd = 1'b1;
      if (h_cmd == RD_DBG && g_addr >= 4'd9)                bad_cmd = 1'b1;
      if ((h_cmd == WR_GLB || h_cmd == RD_GLB) && g_addr >= 4'd10) bad_cmd = 1'b1;
      if (h_cmd == WR_GLB && (g_addr == G_TS || g_addr == G_TX_LEVEL || g_addr == G_RX_LEVEL))
                                                            bad_cmd = 1'b1;   // read-only
      for (x = 0; x < N; x = x + 1)                                           // EXEC/STEP only
        if ((h_cmd == EXEC || h_cmd == STEP) && h_eng == x[3:0] && en[x]) bad_cmd = 1'b1;
    end
    err_set = 16'h0;
    for (x = 0; x < NE; x = x + 1) begin
      err_set[0 + x] = e_txf_rej[x];                                          // TXF_OVF
      err_set[4 + x] = h_valid && h_cmd == RD_RXF && h_eng == x[3:0] && !e_rxf_nempty[x]; // RXF_UDF
      err_set[8 + x] = e_push_drop[x] && !e_restart[x];                       // PUSH_DROP
      err_set[12 + x] = e_pin_denied[x];                                      // PIN_DENIED
    end
    err_set[3] = h_abort;                                                     // SPI_ABORT
    err_set[7] = bad_cmd;                                                     // BAD_CMD
  end
  assign err = err_q;

  always @(posedge clk) begin
    if (!rst_n)       err_q <= 16'h0;
    else if (err_w1c) err_q <= (err_q & ~(h_data & 16'h77FF)) | err_set;
    else              err_q <= err_q | err_set;
  end

  // PIN_CONFLICT: sticky, W1C; a conflict present before the edge wins over the clear
  reg [14:0] conf_q;
  always @(posedge clk) begin
    if (!rst_n)        conf_q <= 15'h0;
    else if (conf_w1c) conf_q <= (conf_q & ~h_data[14:0]) | conf_cond;
    else               conf_q <= conf_q | conf_cond;
  end
  assign pin_conflict = conf_q;
  wire [15:0] err_rd = err_q | {4'h0, |conf_q, 11'h0};    // [11] CONFLICT_ANY

  always @(posedge clk) begin
    if (!rst_n) begin
      sync1 <= 20'h0; sync2 <= 20'h0; flags_q <= 8'h0; en <= {N{1'b0}};
    end else begin
      sync1   <= raw;
      sync2   <= sync1;
      flags_q <= flags_d;
      if (h_valid && h_cmd == CTRL) en <= h_data[N-1:0];
    end
  end

  // ---------------- status (RD_STATUS layout) ----------------
  reg [15:0] status_w;
  always @* begin
    status_w = 16'h0;
    status_w[N-1:0]   = e_txf_full;
    status_w[4+N-1:4] = e_rxf_nempty;
    status_w[8+N-1:8] = e_irq;
    status_w[12]      = |err_rd[14:0];                  // ERR_ANY
  end
  assign h_status = status_w;

  // ---------------- FIFO levels (engines 0..3, one nibble each) ----------------
  reg [15:0] tx_level, rx_level;
  integer l;
  always @* begin
    tx_level = 16'h0; rx_level = 16'h0;
    for (l = 0; l < N && l < 4; l = l + 1) begin
      tx_level[4*l +: 3] = dbg_flat[128*l + 101 +: 3];
      rx_level[4*l +: 3] = dbg_flat[128*l + 104 +: 3];
    end
  end

  // ---------------- host read data (pre-edge) ----------------
  reg [127:0] dsel;
  reg [19:0]  osel, oesel;
  integer s;
  always @* begin
    h_rdata = 16'h0;
    dsel    = 128'h0;
    osel    = 20'h0;
    oesel   = 20'h0;
    for (s = 0; s < N; s = s + 1)
      if (h_eng == s[3:0]) begin
        dsel  = dbg_flat[128*s +: 128];
        osel  = e_out_own[20*s +: 20];
        oesel = e_oe_own[20*s +: 20];
      end
    if (h_valid) begin
      case (h_cmd)
        RD_RXF: if (sel_valid) h_rdata = e_rxf_rdata[16*h_eng[1:0] +: 16];
        RD_STATUS: h_rdata = status_w;
        RD_DBG: if (sel_valid) begin
          case (g_addr)
            4'd0: h_rdata = {11'h0, dsel[4:0]};     // PC
            4'd1: h_rdata = dsel[20:5];             // X
            4'd2: h_rdata = dsel[36:21];            // Y
            4'd3: h_rdata = dsel[52:37];            // OSR
            4'd4: h_rdata = dsel[68:53];            // ISR
            4'd5: h_rdata = dsel[122:107];          // CRC (right-aligned value)
            4'd6: h_rdata = {8'h0, flags_q};        // FLAGS
            4'd7: h_rdata = {1'b0, osel[19:5]};     // raw value ownership, pins 5..19
            4'd8: h_rdata = {8'h0, oesel[19:12]};   // raw OE ownership, pins 12..19
            default: h_rdata = 16'h0;               // 9..15 bad
          endcase
        end
        RD_GLB: case (g_addr)
            G_FLAGS_SET, G_FLAGS_CLR: h_rdata = {8'h0, flags_q};
            G_ERR:      h_rdata = err_rd;
            G_PIN_CONFLICT: h_rdata = {1'b0, conf_q};
            G_TX_LEVEL: h_rdata = tx_level;
            G_RX_LEVEL: h_rdata = rx_level;
            default:    h_rdata = 16'h0;            // TS, TS_DIV, IRQ, IRQ_CFG
          endcase                                   // (not yet), 10..15 reserved
        default: ;
      endcase
    end
  end

  wire _unused = &{1'b0, pin_oe[11:0], pin_val[4:0], h_addr[7:4], glb_rd,
                   dsel[127:123], dsel[106:69], osel[4:0], oesel[11:0], v_seen, o_seen,
                   v_dup[4:0], o_dup[11:0]};

`ifdef FORMAL
`include "fv_core_props.vh"
`endif

endmodule
