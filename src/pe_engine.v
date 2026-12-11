/*
 * Copyright (c) 2026 Hashin Israq
 * SPDX-License-Identifier: Apache-2.0
 *
 * pe_engine: one programmable pin engine (ISA spec v0.1, docs/isa.md).
 * Cycle-exact implementation of model/sim.py class Engine.
 *
 * Host-side timing (matches Chip.cycle in the model):
 *   - read data (rxf_rdata, dbg) is the pre-edge state;
 *   - rxf_pop frees a slot for an engine PUSH in the same cycle;
 *   - txf_push may use the slot freed by an engine PULL in the same cycle;
 *   - restart has priority over everything the engine does in that cycle, except pin
 *     drives (out_*), which restart does not touch;
 *   - pin_release clears out_* (raw pin ownership and stored values) and wins over the
 *     engine's own drives in that cycle;
 *   - exec_valid / step are only legal while the engine is disabled.
 */
`default_nettype none

module pe_engine (
    input  wire         clk,
    input  wire         rst_n,
    // ---- host side ----
    input  wire         en,
    input  wire         restart,
    input  wire         pin_release, // CTRL[10:8]: clear pin ownership and pin values
    input  wire         cfg_we,
    input  wire [3:0]   cfg_addr,
    input  wire [15:0]  cfg_wdata,
    input  wire         imem_we,
    input  wire [4:0]   imem_addr,
    input  wire [15:0]  imem_wdata,
    input  wire         txf_push,
    input  wire [15:0]  txf_wdata,
    output wire         txf_full,
    output wire         txf_rej,     // host push refused this cycle (FIFO full, no pop)
    input  wire         rxf_pop,
    output wire [15:0]  rxf_rdata,
    output wire         rxf_nempty,
    input  wire         exec_valid,
    input  wire [15:0]  exec_instr,
    input  wire         step,
    // ---- chip side ----
    input  wire [19:0]  pins_in,     // synchronized pin values
    input  wire [7:0]   flags_in,    // FLAGS (pre-edge)
    output reg  [19:0]  out_val,
    output reg  [19:0]  out_own,
    output reg  [19:0]  oe_val,
    output reg  [19:0]  oe_own,
    output reg          flag_we,     // combinational flag write request
    output reg  [2:0]   flag_idx,
    output reg          flag_val,
    output reg          irq,
    output reg          push_drop,   // noblock PUSH dropped its word this cycle
    output wire [14:0]  allow,       // cfg 11 ALLOW: may own pins 5..19 effectively
    output wire         pin_denied,  // this cycle drives a pin 5..19 outside ALLOW
    output wire [127:0] dbg
);

  // ------------------------------------------------------------------
  // helpers
  // ------------------------------------------------------------------
  /* verilator lint_off UNUSEDSIGNAL */
  function [4:0] mod20;
    input [5:0] v;
    reg   [5:0] r;
    begin
      if (v >= 6'd60)      r = v - 6'd60;
      else if (v >= 6'd40) r = v - 6'd40;
      else if (v >= 6'd20) r = v - 6'd20;
      else                 r = v;
      mod20 = r[4:0];
    end
  endfunction
  /* verilator lint_on UNUSEDSIGNAL */

  function [19:0] rotl20;             // b = 0..19
    input [19:0] v;
    input [4:0]  b;
    begin
      rotl20 = (v << b) | (v >> (5'd20 - b));
    end
  endfunction

  function [19:0] rotr20;             // b = 0..19
    input [19:0] v;
    input [4:0]  b;
    begin
      rotr20 = (v >> b) | (v << (5'd20 - b));
    end
  endfunction

  function [15:0] nmask;            // n = 1..16 -> low n bits set
    input [4:0] n;
    begin
      nmask = (n >= 5'd16) ? 16'hFFFF : ((16'h1 << n) - 16'h1);
    end
  endfunction

  // {mask20, val20} for writing `cnt` pins starting at `base`
  function [39:0] drv;
    input [4:0]  base;
    input [4:0]  cnt;
    input [15:0] value;
    reg   [15:0] m;
    reg   [4:0]  b;
    begin
      m   = (cnt == 5'd0) ? 16'h0 : nmask(cnt);
      b   = mod20({1'b0, base});
      drv = {rotl20({4'b0, m}, b), rotl20({4'b0, value & m}, b)};
    end
  endfunction

  function [15:0] bitrev16;
    input [15:0] v;
    integer k;
    begin
      for (k = 0; k < 16; k = k + 1) bitrev16[k] = v[15-k];
    end
  endfunction

  function [4:0] sat16;             // min(v, 16)
    input [5:0] v;
    begin
      sat16 = (v > 6'd16) ? 5'd16 : v[4:0];
    end
  endfunction

  // CRC is stored LEFT-aligned (MSB at bit 15). All 16 bit-steps are computed
  // unconditionally and the result after `nb` steps is selected at the end, so the
  // serial chain has no per-step mux.
  function [15:0] crc_run;
    input [15:0] c_in;
    input [15:0] strm;
    input [4:0]  nb;            // 0..16
    input [15:0] poly_al;
    integer k;
    reg [16*17-1:0] st;         // st[16*k +: 16] = CRC after k bits
    reg [15:0] c;
    reg top;
    begin
      c  = c_in;
      st = {(16*17){1'b0}};
      st[15:0] = c;
      for (k = 0; k < 16; k = k + 1) begin
        top = c[15] ^ strm[k];
        c   = {c[14:0], 1'b0} ^ ({16{top}} & poly_al);
        st[16*(k+1) +: 16] = c;
      end
      crc_run = st[16*nb +: 16];
    end
  endfunction

  // ------------------------------------------------------------------
  // config registers (written by host; not affected by restart)
  // ------------------------------------------------------------------
  reg [15:0] cfg [0:10];
  reg [14:0] allow_q;                // cfg 11 (ALLOW), reset: every pin 5..19
  integer ci;
  always @(posedge clk) begin
    if (!rst_n) begin
      for (ci = 0; ci < 11; ci = ci + 1) cfg[ci] <= 16'h0;
      cfg[0] <= 16'h1;
      allow_q <= 15'h7FFF;
    end else if (cfg_we && cfg_addr < 4'd11) begin
      cfg[cfg_addr] <= cfg_wdata;
    end else if (cfg_we && cfg_addr == 4'd11) begin
      allow_q <= cfg_wdata[14:0];
    end
  end
  assign allow = allow_q;

  wire [15:0] r0 = cfg[0], r1 = cfg[1], r2 = cfg[2], r3 = cfg[3], r4 = cfg[4];
  wire [15:0] r5 = cfg[5], r6 = cfg[6], r7 = cfg[7], r8 = cfg[8], r9 = cfg[9];
  wire [15:0] r10 = cfg[10];

  wire [4:0] out_base    = r2[4:0];
  wire [4:0] out_count   = r2[9:5];
  wire [4:0] in_base     = r2[14:10];
  wire [4:0] set_base    = r3[4:0];
  wire [2:0] set_count   = r3[7:5];
  wire [4:0] side_base   = r3[12:8];
  wire [1:0] side_count  = r3[14:13];
  wire       side_opt    = r3[15];
  wire [4:0] jmp_pin     = r4[4:0];
  wire       out_shr     = r4[5];
  wire       in_shr      = r4[6];
  wire       autopull    = r4[7];
  wire       autopush    = r4[8];
  wire       side_pindir = r4[9];
  wire [4:0] pull_t      = (r5[4:0] == 5'd0 || r5[4:0] > 5'd16) ? 5'd16 : r5[4:0];
  wire [4:0] push_t      = (r5[9:5] == 5'd0 || r5[9:5] > 5'd16) ? 5'd16 : r5[9:5];
  wire [4:0] wrap_bottom = r6[4:0];
  wire [4:0] wrap_top    = r6[9:5];
  wire [15:0] crc_poly   = r7;
  wire [15:0] crc_init   = r8;
  wire [4:0] crc_w       = (r9[4:0] == 5'd0 || r9[4:0] > 5'd16) ? 5'd16 : r9[4:0];
  wire       crc_snoop_in = r9[6];
  wire [15:0] crc_mask   = nmask(crc_w);
  wire [4:0]  crc_sh     = 5'd16 - crc_w;                   // 0..15
  wire [15:0] crc_poly_al = (crc_poly & crc_mask) << crc_sh;
  wire [15:0] crc_init_al = (crc_init & crc_mask) << crc_sh;
  // line coder (LINECODE): 0 off, 1 NRZ, 2 NRZI (toggle on 0), 3 Manchester
  wire [1:0] lc_mode     = r10[1:0];
  wire [3:0] stuff_n     = r10[5:2];
  wire       stuff_any   = r10[6];
  wire       lc_diff     = r10[7];

  // ------------------------------------------------------------------
  // instruction memory (no reset: always loaded by host before use)
  // ------------------------------------------------------------------
  reg [15:0] imem [0:31];
  always @(posedge clk)
    if (imem_we) imem[imem_addr] <= imem_wdata;

  // ------------------------------------------------------------------
  // FIFOs (4 x 16)
  // ------------------------------------------------------------------
  reg [15:0] tx_mem [0:3];
  reg [1:0]  tx_rd;
  reg [2:0]  tx_cnt;
  reg [15:0] rx_mem [0:3];
  reg [1:0]  rx_rd;
  reg [2:0]  rx_cnt;

  wire        tx_nempty = (tx_cnt != 3'd0);
  wire [15:0] tx_head   = tx_mem[tx_rd];
  assign txf_full   = (tx_cnt == 3'd4);
  assign rxf_nempty = (rx_cnt != 3'd0);
  assign rxf_rdata  = rxf_nempty ? rx_mem[rx_rd] : 16'h0;
  wire   rx_can_push = (rx_cnt != 3'd4) || rxf_pop;

  // ------------------------------------------------------------------
  // engine state
  // ------------------------------------------------------------------
  reg [4:0]  pc;
  reg [15:0] x, y, osr, isr, crc;
  reg [4:0]  osr_cnt, isr_cnt, delay;
  reg        crc_on;
  reg        pend_v;                  // CRC pipeline: bits fed last clock
  reg [15:0] pend_strm;
  reg [4:0]  pend_nb;
  reg [24:0] acc;
  reg        lc_lvl, lc_last, lc_stuff, lc_half, lc_h1;
  reg [3:0]  lc_run;
  wire [15:0] crc_val = crc >> crc_sh;              // right-aligned CRC (software view)
  // CRC pipeline stage: absorb last clock's bits (off the execute critical path)
  wire [15:0] crc_base = pend_v ? crc_run(crc, pend_strm, pend_nb, crc_poly_al) : crc;
  wire [19:0] pins_rot = rotr20(pins_in, mod20({1'b0, in_base}));

  // fractional clock divider: tick when acc + 256 >= div
  wire [16:0] div_int  = (r0 == 16'h0) ? 17'h10000 : {1'b0, r0};
  wire [24:0] div      = {div_int, r1[7:0]};
  wire [24:0] acc_add  = acc + 25'd256;
  wire        tick_now = en && (acc_add >= div);

  wire issue     = exec_valid || step || (tick_now && delay == 5'd0);
  wire dec_delay = tick_now && delay != 5'd0 && !exec_valid && !step;
  wire [15:0] instr = exec_valid ? exec_instr : imem[pc];
  wire [4:0]  jmp_idx  = mod20({1'b0, jmp_pin});
  wire [4:0]  wpin_idx = mod20({1'b0, in_base} + {1'b0, instr[4:0]});
  wire [4:0]  wgpio_idx = mod20({1'b0, instr[4:0]});

  // ------------------------------------------------------------------
  // execute (combinational next state)
  // ------------------------------------------------------------------
  reg [4:0]  n_pc, n_osr_cnt, n_isr_cnt, n_delay;
  reg [15:0] n_x, n_y, n_osr, n_isr, n_crc;
  reg        n_crc_on, n_irq;
  reg        n_pend_v;
  reg [15:0] n_pend_strm;
  reg [4:0]  n_pend_nb;
  reg [19:0] n_out_val, n_out_own, n_oe_val, n_oe_own;
  reg        tx_pop, rx_push;
  reg [15:0] rx_push_data;
  reg        n_lc_lvl, n_lc_last, n_lc_stuff, n_lc_half, n_lc_h1;
  reg [3:0]  n_lc_run;
  reg        lc_act, lc_hold, lc_b, lc_s, lc_raw, lc_l, lc_emit_v;

  reg [2:0]  op;
  reg [4:0]  sd, dly, n, nbits;
  reg [7:0]  args;
  reg [2:0]  dbits, sc;
  reg [2:0]  sv;
  /* verilator lint_off UNUSEDSIGNAL */
  reg [4:0]  sv5;                     // only [2:0] used (max 3 side-set pins)
  /* verilator lint_on UNUSEDSIGNAL */
  reg        side_en, stall, take, will_push, feed;
  reg [4:0]  jaddr;
  reg [15:0] v, data, osr_src, strm, m;
  reg [4:0]  cnt_src;
  reg [39:0] dr;
  reg [19:0] drv_any;                 // every pin driven this cycle (value or direction)
  reg        ed_valid, ed_dirs;
  reg [4:0]  ed_base, ed_cnt;
  reg [15:0] ed_val;

  always @* begin
    n_pc = pc; n_x = x; n_y = y; n_osr = osr; n_isr = isr; n_crc = crc_base;
    n_pend_v = 1'b0; n_pend_strm = 16'h0; n_pend_nb = 5'd0;
    n_osr_cnt = osr_cnt; n_isr_cnt = isr_cnt; n_delay = delay;
    n_crc_on = crc_on; n_irq = irq;
    n_out_val = out_val; n_out_own = out_own; n_oe_val = oe_val; n_oe_own = oe_own;
    tx_pop = 1'b0; rx_push = 1'b0; rx_push_data = 16'h0;
    flag_we = 1'b0; flag_idx = 3'd0; flag_val = 1'b0; push_drop = 1'b0;
    stall = 1'b0; take = 1'b0; jaddr = 5'd0; feed = 1'b0; strm = 16'h0; nbits = 5'd0;
    ed_valid = 1'b0; ed_dirs = 1'b0; ed_base = 5'd0; ed_cnt = 5'd0; ed_val = 16'h0;
    v = 16'h0; data = 16'h0; osr_src = osr; cnt_src = osr_cnt; m = 16'h0;
    will_push = 1'b0; dr = 40'h0; drv_any = 20'h0;
    n_lc_lvl = lc_lvl; n_lc_last = lc_last; n_lc_stuff = lc_stuff;
    n_lc_half = lc_half; n_lc_h1 = lc_h1; n_lc_run = lc_run;
    lc_act = 1'b0; lc_hold = 1'b0; lc_b = 1'b0; lc_s = 1'b0; lc_raw = 1'b0;
    lc_l = 1'b0; lc_emit_v = 1'b0;

    op    = instr[15:13];
    sd    = instr[12:8];
    args  = instr[7:0];
    sc    = {1'b0, side_count};
    dbits = 3'd5 - sc - {2'b0, side_opt};
    dly   = sd & ((5'h1 << dbits) - 5'h1);
    sv5   = (sd >> dbits) & ((5'h1 << sc) - 5'h1);
    sv    = sv5[2:0];
    side_en = (sc != 3'd0) && (!side_opt || sd[4]);
    n     = (args[4:0] == 5'd0 || args[4:0] > 5'd16) ? 5'd16 : args[4:0];

    if (dec_delay) n_delay = delay - 5'd1;
    if (step)      n_delay = 5'd0;

    if (issue) begin
      // ---- side-set: applied at issue, even if the instruction stalls ----
      if (side_en) begin
        dr = drv(side_base, {2'b0, sc}, {13'b0, sv});
        drv_any = drv_any | dr[39:20];
        if (side_pindir) begin
          n_oe_val = (n_oe_val & ~dr[39:20]) | dr[19:0];
          n_oe_own = n_oe_own | dr[39:20];
        end else begin
          n_out_val = (n_out_val & ~dr[39:20]) | dr[19:0];
          n_out_own = n_out_own | dr[39:20];
        end
      end

      case (op)
        // ---------------- JMP ----------------
        3'd0: begin
          case (args[7:5])
            3'd0: take = 1'b1;
            3'd1: take = (x == 16'h0);
            3'd2: take = (x != 16'h0);
            3'd3: take = (y == 16'h0);
            3'd4: take = (y != 16'h0);
            3'd5: take = (x != y);
            3'd6: take = (lc_mode != 2'd0) ? (pins_in[jmp_idx] == lc_lvl) : pins_in[jmp_idx];
            3'd7: take = (osr_cnt < pull_t) || (lc_stuff && (lc_mode == 2'd1 || lc_mode == 2'd2));
          endcase
          if (args[7:5] == 3'd2) n_x = x - 16'h1;
          if (args[7:5] == 3'd4) n_y = y - 16'h1;
          jaddr = args[4:0];
        end

        // ---------------- WAIT ----------------
        3'd1: begin
          case (args[6:5])
            2'd0: v[0] = pins_in[wpin_idx];
            2'd1: v[0] = pins_in[wgpio_idx];
            2'd2: v[0] = flags_in[args[2:0]];
            default: v[0] = args[7];
          endcase
          if (v[0] != args[7]) begin
            stall = 1'b1;
          end else if (args[6:5] == 2'd2 && args[7]) begin
            flag_we = 1'b1; flag_idx = args[2:0]; flag_val = 1'b0;
          end
        end

        // ---------------- IN ----------------
        3'd2: begin
          lc_act  = (lc_mode != 2'd0) && (args[7:5] == 3'd0) && (n == 5'd1);
          lc_s    = pins_rot[0];
          lc_b    = (lc_mode == 2'd2) ? (lc_s == lc_lvl) : lc_s;
          lc_hold = lc_act && ((lc_mode == 2'd3) ? !lc_half : lc_stuff);
          will_push = autopush && (sat16({1'b0, isr_cnt} + {1'b0, n}) >= push_t);
          if (lc_hold) begin
            // Manchester first half / stuff bit: consume nothing (slip)
            if (lc_mode == 2'd3) begin
              n_lc_h1 = lc_s; n_lc_half = 1'b1; n_lc_lvl = lc_s;
            end else begin
              if (lc_b != (stuff_any ? ~lc_last : 1'b0)) begin          // stuff error
                n_irq = 1'b1; n_isr = 16'h0; n_isr_cnt = 5'd0;
                take = 1'b1; jaddr = wrap_bottom;
              end
              n_lc_lvl = lc_s; n_lc_stuff = 1'b0; n_lc_last = lc_b;
              n_lc_run = stuff_any ? 4'd1 : 4'd0;
            end
          end else if (will_push && !rx_can_push) begin
            stall = 1'b1;
          end else begin
            case (args[7:5])
              3'd0: v = pins_rot[15:0];
              3'd1: v = x;
              3'd2: v = y;
              3'd4: v = isr;
              3'd5: v = osr;
              3'd6: v = crc_val;
              default: v = 16'h0;
            endcase
            if (lc_act) begin
              v = {15'b0, lc_b};
              if (lc_mode == 2'd3) begin
                n_lc_half = 1'b0; n_lc_lvl = lc_s;
              end else begin
                n_lc_lvl = lc_s;
                if (stuff_any) n_lc_run = (lc_b == lc_last) ? ((lc_run == 4'd15) ? 4'd15 : lc_run + 4'd1) : 4'd1;
                else           n_lc_run = lc_b ? ((lc_run == 4'd15) ? 4'd15 : lc_run + 4'd1) : 4'd0;
                n_lc_last = lc_b;
                if (stuff_n != 4'd0 && n_lc_run >= stuff_n) n_lc_stuff = 1'b1;
              end
            end
            v = v & nmask(n);
            if (in_shr) n_isr = (isr >> n) | (v << (5'd16 - n));
            else        n_isr = (isr << n) | v;
            n_isr_cnt = sat16({1'b0, isr_cnt} + {1'b0, n});
            if (crc_on && crc_snoop_in) begin
              feed = 1'b1; strm = v; nbits = n;
            end
            if (will_push) begin
              rx_push = 1'b1; rx_push_data = n_isr;
              n_isr = 16'h0; n_isr_cnt = 5'd0;
            end
            if (lc_act && lc_mode == 2'd3 && lc_h1 == lc_s) begin
              // Manchester code violation: drop the bit and the partial ISR
              n_irq = 1'b1; n_isr = 16'h0; n_isr_cnt = 5'd0;
              feed = 1'b0; rx_push = 1'b0;
              take = 1'b1; jaddr = wrap_bottom;
            end
          end
        end

        // ---------------- OUT ----------------
        3'd3: begin
          lc_act = (lc_mode != 2'd0) && (args[7:5] == 3'd0) && (n == 5'd1);
          if (lc_act && lc_mode != 2'd3 && lc_stuff) begin
            // stuff bit: drive it, consume nothing (slip)
            lc_hold = 1'b1; lc_emit_v = 1'b1;
            lc_raw = stuff_any ? ~lc_last : 1'b0;
            n_lc_stuff = 1'b0; n_lc_last = lc_raw; n_lc_run = stuff_any ? 4'd1 : 4'd0;
          end else if (autopull && osr_cnt >= pull_t) begin
            if (!tx_nempty) begin
              stall = 1'b1;
            end else begin
              tx_pop = 1'b1; osr_src = tx_head; cnt_src = 5'd0;
            end
          end
          if (!stall && !lc_hold) begin
            m = nmask(n);
            if (out_shr) begin
              data  = osr_src & m;
              n_osr = osr_src >> n;
              strm  = osr_src;                  // bits fed in order osr[0], osr[1], ...
            end else begin
              data  = (osr_src >> (5'd16 - n)) & m;
              n_osr = osr_src << n;
              strm  = bitrev16(osr_src);        // bits fed in order osr[15], osr[14], ...
            end
            n_osr_cnt = sat16({1'b0, cnt_src} + {1'b0, n});
            if (crc_on && !crc_snoop_in) begin
              feed = 1'b1; nbits = n;
            end
            if (lc_act) begin
              lc_b = data[0]; lc_emit_v = 1'b1;
              if (lc_mode == 2'd3 && !lc_half) begin
                // Manchester first half: keep the (refilled) OSR, drive ~bit
                lc_hold = 1'b1;
                n_osr = osr_src; n_osr_cnt = cnt_src; feed = 1'b0;
                lc_l = ~lc_b; n_lc_half = 1'b1;
              end else if (lc_mode == 2'd3) begin
                lc_l = lc_b; n_lc_half = 1'b0;
              end else begin
                lc_raw = lc_b;
                if (stuff_any) n_lc_run = (lc_b == lc_last) ? ((lc_run == 4'd15) ? 4'd15 : lc_run + 4'd1) : 4'd1;
                else           n_lc_run = lc_b ? ((lc_run == 4'd15) ? 4'd15 : lc_run + 4'd1) : 4'd0;
                n_lc_last = lc_b;
                if (stuff_n != 4'd0 && n_lc_run >= stuff_n) n_lc_stuff = 1'b1;
              end
            end else case (args[7:5])
              3'd0: begin ed_valid = 1'b1; ed_base = out_base; ed_cnt = out_count; ed_val = data; end
              3'd1: n_x = data;
              3'd2: n_y = data;
              3'd4: begin ed_valid = 1'b1; ed_dirs = 1'b1; ed_base = out_base; ed_cnt = out_count; ed_val = data; end
              3'd5: begin take = 1'b1; jaddr = data[4:0]; end
              3'd6: begin n_isr = data; n_isr_cnt = n; end
              default: ;
            endcase
          end
          if (lc_emit_v) begin
            // line level: NRZ = raw bit, NRZI toggles on 0, Manchester = lc_l
            if (lc_mode == 2'd1)      n_lc_lvl = lc_raw;
            else if (lc_mode == 2'd2) n_lc_lvl = lc_raw ? lc_lvl : ~lc_lvl;
            else                      n_lc_lvl = lc_l;
            ed_valid = 1'b1; ed_base = out_base; ed_cnt = lc_diff ? 5'd2 : 5'd1;
            ed_val = {14'b0, ~n_lc_lvl, n_lc_lvl};
          end
        end

        // ---------------- PUSH / PULL ----------------
        3'd4: begin
          if (args[7]) begin                                  // PULL
            if (args[6] && osr_cnt < pull_t) begin
              // ifempty not satisfied: no-op
            end else if (tx_nempty) begin
              tx_pop = 1'b1; n_osr = tx_head; n_osr_cnt = 5'd0;
            end else if (args[5]) begin
              stall = 1'b1;
            end else begin
              n_osr = x; n_osr_cnt = 5'd0;
            end
          end else begin                                      // PUSH
            if (args[6] && isr_cnt < push_t) begin
              // iffull not satisfied: no-op
            end else if (rx_can_push) begin
              rx_push = 1'b1; rx_push_data = isr; n_isr = 16'h0; n_isr_cnt = 5'd0;
            end else if (args[5]) begin
              stall = 1'b1;
            end else begin
              n_isr = 16'h0; n_isr_cnt = 5'd0;                  // noblock + full: drop
              push_drop = 1'b1;
            end
          end
        end

        // ---------------- MOV ----------------
        3'd5: begin
          case (args[2:0])
            3'd0: v = pins_rot[15:0];
            3'd1: v = x;
            3'd2: v = y;
            3'd3: v = 16'h0;
            3'd4: v = tx_nempty ? 16'h0 : 16'hFFFF;
            3'd5: v = isr;
            3'd6: v = osr;
            3'd7: v = crc_val;
          endcase
          if (args[4:3] == 2'd1)      v = ~v;
          else if (args[4:3] == 2'd2) v = bitrev16(v);
          case (args[7:5])
            3'd0: begin ed_valid = 1'b1; ed_base = out_base; ed_cnt = out_count; ed_val = v; end
            3'd1: n_x = v;
            3'd2: n_y = v;
            3'd3: begin ed_valid = 1'b1; ed_dirs = 1'b1; ed_base = out_base; ed_cnt = out_count; ed_val = v; end
            3'd4: n_crc = (v & crc_mask) << crc_sh;
            3'd5: begin take = 1'b1; jaddr = v[4:0]; end
            3'd6: begin n_isr = v; n_isr_cnt = 5'd0; end
            3'd7: begin n_osr = v; n_osr_cnt = 5'd0; end
          endcase
        end

        // ---------------- SET ----------------
        3'd6: begin
          case (args[7:5])
            3'd0: begin ed_valid = 1'b1; ed_base = set_base; ed_cnt = {2'b0, set_count}; ed_val = {11'b0, args[4:0]}; end
            3'd1: n_x = {11'b0, args[4:0]};
            3'd2: n_y = {11'b0, args[4:0]};
            3'd4: begin ed_valid = 1'b1; ed_dirs = 1'b1; ed_base = set_base; ed_cnt = {2'b0, set_count}; ed_val = {11'b0, args[4:0]}; end
            default: ;
          endcase
        end

        // ---------------- SYS ----------------
        default: begin
          case (args[7:5])
            3'd0: begin flag_we = 1'b1; flag_idx = args[2:0]; flag_val = 1'b1; end
            3'd1: begin flag_we = 1'b1; flag_idx = args[2:0]; flag_val = 1'b0; end
            3'd2: n_crc = crc_init_al;
            3'd3: n_crc_on = 1'b1;
            3'd4: n_crc_on = 1'b0;
            3'd5: n_irq = 1'b1;
            3'd6: begin                                   // lc reset [level]
              n_lc_lvl = args[0]; n_lc_run = 4'd0; n_lc_last = 1'b0;
              n_lc_stuff = 1'b0; n_lc_half = 1'b0; n_lc_h1 = 1'b0;
            end
            default: ;
          endcase
        end
      endcase

      // ---- commit / discard ----
      if (stall) begin
        // keep only the side-set: undo every other effect
        n_pc = pc; n_x = x; n_y = y; n_osr = osr; n_isr = isr; n_crc = crc_base;
        n_osr_cnt = osr_cnt; n_isr_cnt = isr_cnt;
        n_crc_on = crc_on; n_irq = irq;
        n_lc_lvl = lc_lvl; n_lc_last = lc_last; n_lc_stuff = lc_stuff;
        n_lc_half = lc_half; n_lc_h1 = lc_h1; n_lc_run = lc_run;
        tx_pop = 1'b0; rx_push = 1'b0;
        flag_we = 1'b0;
      end else begin
        if (ed_valid) begin
          dr = drv(ed_base, ed_cnt, ed_val);
          drv_any = drv_any | dr[39:20];
          if (ed_dirs) begin
            n_oe_val = (n_oe_val & ~dr[39:20]) | dr[19:0];
            n_oe_own = n_oe_own | dr[39:20];
          end else begin
            n_out_val = (n_out_val & ~dr[39:20]) | dr[19:0];
            n_out_own = n_out_own | dr[39:20];
          end
        end
        if (feed) begin
          n_pend_v = 1'b1; n_pend_strm = strm; n_pend_nb = nbits;
        end
        if (!exec_valid) n_delay = dly;
        if (take)               n_pc = jaddr;
        else if (exec_valid)    n_pc = pc;
        else if (pc == wrap_top) n_pc = wrap_bottom;
        else                    n_pc = pc + 5'd1;
      end
    end
  end

  // ------------------------------------------------------------------
  // sequential
  // ------------------------------------------------------------------
  wire tx_push_ok = txf_push && (!txf_full || tx_pop);
  wire rx_pop_ok  = rxf_pop && rxf_nempty;
  assign txf_rej  = txf_push && !tx_push_ok;
  // drive outside ALLOW (pins 0..4 are inputs only: never denied); raw state still updates
  assign pin_denied = |(drv_any[19:5] & ~allow_q);

  always @(posedge clk) begin
    if (!rst_n || pin_release) begin
      out_val <= 20'h0; out_own <= 20'h0; oe_val <= 20'h0; oe_own <= 20'h0;
    end else begin
      out_val <= n_out_val; out_own <= n_out_own; oe_val <= n_oe_val; oe_own <= n_oe_own;
    end
  end

  always @(posedge clk) begin
    if (!rst_n || restart) begin
      pc <= 5'd0; x <= 16'h0; y <= 16'h0;
      osr <= 16'h0; osr_cnt <= 5'd16; isr <= 16'h0; isr_cnt <= 5'd0;
      delay <= 5'd0; acc <= 25'd0; crc <= 16'h0; crc_on <= 1'b0; irq <= 1'b0;
      pend_v <= 1'b0; pend_strm <= 16'h0; pend_nb <= 5'd0;
      lc_lvl <= 1'b0; lc_last <= 1'b0; lc_stuff <= 1'b0; lc_half <= 1'b0;
      lc_h1 <= 1'b0; lc_run <= 4'd0;
      tx_rd <= 2'd0; tx_cnt <= 3'd0; rx_rd <= 2'd0; rx_cnt <= 3'd0;
    end else begin
      pc <= n_pc; x <= n_x; y <= n_y;
      osr <= n_osr; osr_cnt <= n_osr_cnt; isr <= n_isr; isr_cnt <= n_isr_cnt;
      delay <= n_delay; crc <= n_crc; crc_on <= n_crc_on; irq <= n_irq;
      pend_v <= n_pend_v; pend_strm <= n_pend_strm; pend_nb <= n_pend_nb;
      lc_lvl <= n_lc_lvl; lc_last <= n_lc_last; lc_stuff <= n_lc_stuff;
      lc_half <= n_lc_half; lc_h1 <= n_lc_h1; lc_run <= n_lc_run;
      if (en) acc <= tick_now ? acc_add - div : acc_add;

      // TX FIFO: engine pops, host pushes
      if (tx_push_ok) tx_mem[tx_rd + tx_cnt[1:0]] <= txf_wdata;
      if (tx_pop) tx_rd <= tx_rd + 2'd1;
      tx_cnt <= tx_cnt + {2'b0, tx_push_ok} - {2'b0, tx_pop};

      // RX FIFO: engine pushes, host pops
      if (rx_push) rx_mem[rx_rd + rx_cnt[1:0]] <= rx_push_data;
      if (rx_pop_ok) rx_rd <= rx_rd + 2'd1;
      rx_cnt <= rx_cnt + {2'b0, rx_push} - {2'b0, rx_pop_ok};
    end
  end

  // unused config bits / rotation bits (spare for future features)
  wire _unused = &{1'b0, r1[15:8], r2[15], r4[15:10], r5[15:10], r6[15:10],
                   r9[15:7], r9[5], r10[15:8], pins_rot[19:16]};

  // debug / lockstep observation port
  assign dbg = {5'h0, crc_val, rx_cnt, tx_cnt, crc_on, crc, delay, isr_cnt, osr_cnt,
                isr, osr, y, x, pc};

`ifdef FORMAL
`include "fv_engine_props.vh"
`endif

endmodule
