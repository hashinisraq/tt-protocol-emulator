// SPDX-FileCopyrightText: © 2026 Hashin Israq
// SPDX-License-Identifier: Apache-2.0
//
// JavaScript port of the assembler (model/asm.py) and of the cycle-accurate model
// (model/sim.py) for the web playground. Cross-checked against the Python model clock by
// clock by playground/crosscheck.py. Works in a browser (window.ProtoEmu) and in Node.
(function (root) {
  "use strict";
  const MASK16 = 0xFFFF, NPINS = 20, FIFO_DEPTH = 4, IMEM_DEPTH = 32;

  // ------------------------------------------------------------------ assembler
  const JMP_COND = { "": 0, "!x": 1, "x--": 2, "!y": 3, "y--": 4, "x!=y": 5, "pin": 6, "!osre": 7 };
  const WAIT_SRC = { pin: 0, gpio: 1, flag: 2 };
  const IN_SRC = { pins: 0, x: 1, y: 2, null: 3, isr: 4, osr: 5, crc: 6 };
  const OUT_DST = { pins: 0, x: 1, y: 2, null: 3, pindirs: 4, pc: 5, isr: 6 };
  const MOV_DST = { pins: 0, x: 1, y: 2, pindirs: 3, crc: 4, pc: 5, isr: 6, osr: 7 };
  const MOV_SRC = { pins: 0, x: 1, y: 2, null: 3, status: 4, isr: 5, osr: 6, crc: 7 };
  const SET_DST = { pins: 0, x: 1, y: 2, pindirs: 4 };
  const SYS_SUB = { "flag set": 0, "flag clr": 1, "crc reset": 2, "crc on": 3, "crc off": 4,
                    "irq": 5, "lc reset": 6 };

  class AsmError extends Error {}
  const has = (t, k) => Object.prototype.hasOwnProperty.call(t, k);
  function lookup(t, k, what, ln) {
    if (!has(t, k)) throw new AsmError(`line ${ln}: unknown ${what} '${k}' (valid: ${Object.keys(t).filter(x => x).join(", ")})`);
    return t[k];
  }
  function num(tok, ln, labels) {
    tok = tok.trim();
    if (labels && has(labels, tok)) return labels[tok];
    if (/^[+-]?(0x[0-9a-f]+|0b[01]+|0o[0-7]+|[1-9][0-9]*|0)$/.test(tok)) {
      const neg = tok[0] === "-"; const t = tok.replace(/^[+-]/, "");
      let v = t.startsWith("0x") ? parseInt(t.slice(2), 16) : t.startsWith("0b") ? parseInt(t.slice(2), 2)
            : t.startsWith("0o") ? parseInt(t.slice(2), 8) : parseInt(t, 10);
      return neg ? -v : v;
    }
    throw new AsmError(`line ${ln}: bad number or unknown label '${tok}'`);
  }
  function range(v, lo, hi, what, ln) {
    if (v < lo || v > hi) throw new AsmError(`line ${ln}: ${what} ${v} out of range ${lo}..${hi}`);
    return v;
  }
  function encodeSd(delay, side, sc, sopt, ln) {
    const dbits = 5 - sc - sopt;
    range(delay, 0, (1 << dbits) - 1, "delay", ln);
    if (side !== null && sc === 0) throw new AsmError(`line ${ln}: 'side' used but .side_set is 0`);
    if (sc && !sopt && side === null) throw new AsmError(`line ${ln}: side-set is mandatory (use '.side_set ${sc} opt' to make it optional)`);
    let sd = delay;
    if (sc && side !== null) {
      range(side, 0, (1 << sc) - 1, "side value", ln);
      sd |= side << dbits;
      if (sopt) sd |= 1 << 4;
    }
    return sd;
  }
  function encodeBody(text, labels, ln) {
    const toks = text.replace(/,/g, " ").split(/\s+/).filter(x => x);
    const mn = toks[0], a = toks.slice(1);
    if (mn === "nop") return [5, (MOV_DST.y << 5) | MOV_SRC.y];
    if (mn === "jmp") {
      let cond, tgt;
      if (a.length === 1) { cond = ""; tgt = a[0]; } else if (a.length === 2) { [cond, tgt] = a; }
      else throw new AsmError(`line ${ln}: jmp [cond,] target`);
      const c = lookup(JMP_COND, cond, "jmp condition", ln);
      return [0, (c << 5) | range(num(tgt, ln, labels), 0, IMEM_DEPTH - 1, "jmp target", ln)];
    }
    if (mn === "wait") {
      if (a.length !== 3) throw new AsmError(`line ${ln}: wait <pol> <pin|gpio|flag> <n>`);
      const pol = range(num(a[0], ln), 0, 1, "wait polarity", ln);
      const src = lookup(WAIT_SRC, a[1], "wait source", ln);
      const idx = range(num(a[2], ln), 0, src === 2 ? 7 : 31, "wait index", ln);
      return [1, (pol << 7) | (src << 5) | idx];
    }
    if (mn === "in" || mn === "out") {
      if (a.length !== 2) throw new AsmError(`line ${ln}: ${mn} <operand>, <count>`);
      const s = lookup(mn === "in" ? IN_SRC : OUT_DST, a[0], `${mn} operand`, ln);
      let n = range(num(a[1], ln), 1, 16, "bit count", ln) & 0x1F;
      if (n === 16) n = 0;
      return [mn === "in" ? 2 : 3, (s << 5) | n];
    }
    if (mn === "push" || mn === "pull") {
      const kw = mn === "push" ? "iffull" : "ifempty";
      for (const t of a) if (![kw, "block", "noblock"].includes(t)) throw new AsmError(`line ${ln}: bad ${mn} option '${t}'`);
      return [4, ((mn === "pull" ? 1 : 0) << 7) | ((a.includes(kw) ? 1 : 0) << 6) | ((a.includes("noblock") ? 0 : 1) << 5)];
    }
    if (mn === "mov") {
      if (a.length !== 2) throw new AsmError(`line ${ln}: mov <dst>, [~|::]<src>`);
      const dst = lookup(MOV_DST, a[0], "mov destination", ln);
      let s = a[1], op = 0;
      if (s.startsWith("::")) { op = 2; s = s.slice(2); } else if (s[0] === "~" || s[0] === "!") { op = 1; s = s.slice(1); }
      return [5, (dst << 5) | (op << 3) | lookup(MOV_SRC, s, "mov source", ln)];
    }
    if (mn === "set") {
      if (a.length !== 2) throw new AsmError(`line ${ln}: set <dst>, <0..31>`);
      return [6, (lookup(SET_DST, a[0], "set destination", ln) << 5) | range(num(a[1], ln), 0, 31, "set value", ln)];
    }
    if (["flag", "crc", "irq", "lc"].includes(mn)) {
      const key = mn === "irq" ? "irq" : toks.slice(0, 2).join(" ");
      if (!has(SYS_SUB, key)) throw new AsmError(`line ${ln}: bad system instruction '${text}'`);
      let idx = 0;
      if (mn === "flag") {
        if (toks.length !== 3) throw new AsmError(`line ${ln}: flag set|clr <0..7>`);
        idx = range(num(toks[2], ln), 0, 7, "flag index", ln);
      }
      if (mn === "lc") {
        if (toks.length > 3) throw new AsmError(`line ${ln}: lc reset [0|1]`);
        idx = toks.length === 3 ? range(num(toks[2], ln), 0, 1, "line level", ln) : 0;
      }
      return [7, (SYS_SUB[key] << 5) | idx];
    }
    throw new AsmError(`line ${ln}: unknown instruction '${mn}'`);
  }
  function assemble(src) {
    let sideCount = 0, sideOpt = 0, sidePindir = 0, wrapBottom = null, wrapTop = null;
    const labels = {}, insts = [];
    src.split(/\r?\n/).forEach((raw, i) => {
      const ln = i + 1;
      let line = raw.split(";")[0].trim().toLowerCase();
      for (;;) {
        const m = line.match(/^([a-z_]\w*):\s*(.*)$/);
        if (!m) break;
        if (has(labels, m[1])) throw new AsmError(`line ${ln}: duplicate label '${m[1]}'`);
        labels[m[1]] = insts.length;
        line = m[2].trim();
      }
      if (!line) return;
      if (line.startsWith(".side_set")) {
        const p = line.split(/\s+/);
        sideCount = range(num(p[1], ln), 0, 2, "side_set count", ln);
        sideOpt = p.slice(2).includes("opt") ? 1 : 0;
        sidePindir = p.slice(2).includes("pindirs") ? 1 : 0;
        return;
      }
      if (line === ".wrap_target") { wrapBottom = insts.length; return; }
      if (line === ".wrap") { wrapTop = insts.length - 1; return; }
      if (line.startsWith(".")) throw new AsmError(`line ${ln}: unknown directive '${line}'`);
      insts.push([ln, line]);
    });
    if (!insts.length) throw new AsmError("empty program");
    if (insts.length > IMEM_DEPTH) throw new AsmError(`program has ${insts.length} instructions, max ${IMEM_DEPTH}`);
    const words = insts.map(([ln, text]) => {
      let delay = 0, side = null, m = text.match(/\[\s*(\w+)\s*\]\s*$/);
      if (m) { delay = num(m[1], ln); text = text.slice(0, m.index).trim(); }
      m = text.match(/\bside\s+(\w+)\s*$/);
      if (m) { side = num(m[1], ln); text = text.slice(0, m.index).trim(); }
      const sd = encodeSd(delay, side, sideCount, sideOpt, ln);
      const [op, args] = encodeBody(text, labels, ln);
      return (op << 13) | (sd << 8) | args;
    });
    return { words, wrap_bottom: wrapBottom !== null ? wrapBottom : 0,
             wrap_top: wrapTop !== null ? wrapTop : words.length - 1,
             side_count: sideCount, side_opt: sideOpt, side_pindir: sidePindir, labels };
  }

  // ------------------------------------------------------------------ model
  const CFG_FIELDS = {
    clkdiv_int: [0, 0, 16], clkdiv_frac: [1, 0, 8],
    out_base: [2, 0, 5], out_count: [2, 5, 5], in_base: [2, 10, 5],
    set_base: [3, 0, 5], set_count: [3, 5, 3], side_base: [3, 8, 5], side_count: [3, 13, 2], side_opt: [3, 15, 1],
    jmp_pin: [4, 0, 5], out_shr: [4, 5, 1], in_shr: [4, 6, 1], autopull: [4, 7, 1], autopush: [4, 8, 1], side_pindir: [4, 9, 1],
    pull_thresh: [5, 0, 5], push_thresh: [5, 5, 5], wrap_bottom: [6, 0, 5], wrap_top: [6, 5, 5],
    crc_poly: [7, 0, 16], crc_init: [8, 0, 16], crc_width: [9, 0, 5], crc_reflect: [9, 5, 1], crc_snoop_in: [9, 6, 1],
    linecode: [10, 0, 2], stuff_n: [10, 2, 4], stuff_any: [10, 6, 1], lc_diff: [10, 7, 1],
    allow: [11, 0, 15],
  };
  const N_CFG_REGS = 12, ALLOW_RESET = 0x7FFF, PIN_LO = 5;
  // Host commands and global registers (docs/isa.md section 9), same as model/sim.py
  const WR_IMEM = 1, WR_CFG = 2, WR_TXF = 3, RD_RXF = 4, RD_STATUS = 5, CTRL = 6, EXEC = 7,
        STEP = 8, RD_DBG = 9, WR_GLB = 10, RD_GLB = 11;
  const ENGINE_CMDS = [WR_IMEM, WR_CFG, WR_TXF, RD_RXF, EXEC, STEP, RD_DBG];
  const PRE_CMDS = [RD_RXF, RD_STATUS, RD_DBG, RD_GLB, EXEC, STEP];
  const G_TS = 0, G_FLAGS_SET = 2, G_FLAGS_CLR = 3, G_ERR = 4, G_PIN_CONFLICT = 5,
        G_TX_LEVEL = 8, G_RX_LEVEL = 9;
  const G_READ_ONLY = [G_TS, G_TX_LEVEL, G_RX_LEVEL];
  const ERR_TXF_OVF = 0, ERR_SPI_ABORT = 3, ERR_RXF_UDF = 4, ERR_BAD_CMD = 7, ERR_PUSH_DROP = 8,
        ERR_CONFLICT_ANY = 11, ERR_PIN_DENIED = 12;
  const ERR_W1C_MASK = 0x77FF, ERR_ENGINES = 3;
  const bitrev16 = v => { let r = 0; for (let i = 0; i < 16; i++) r |= ((v >> i) & 1) << (15 - i); return r; };

  class Engine {
    constructor(idx, chip) {
      this.idx = idx; this.chip = chip;
      this.imem = new Array(32).fill(0);
      this.regs = new Array(N_CFG_REGS).fill(0); this.regs[0] = 1; this.regs[11] = ALLOW_RESET;
      this.enabled = false; this.pending = null; this.txf = []; this.rxf = [];
      this.restart();
    }
    restart() {
      this.pc = 0; this.x = 0; this.y = 0; this.osr = 0; this.osr_cnt = 16; this.isr = 0; this.isr_cnt = 0;
      this.delay = 0; this.acc = 0; this.crc = 0; this.crc_on = false; this.crc_pend = null; this.crc_read = 0;
      this.irq = false; this.lcReset(0); this.txf.length = 0; this.rxf.length = 0;
    }
    f(name) { const [r, lsb, w] = CFG_FIELDS[name]; return (this.regs[r] >> lsb) & ((1 << w) - 1); }
    get clkdiv() { return (this.f("clkdiv_int") || 65536) * 256 + this.f("clkdiv_frac"); }
    get pullThresh() { return Math.min(this.f("pull_thresh") || 16, 16); }
    get pushThresh() { return Math.min(this.f("push_thresh") || 16, 16); }
    get crcWidth() { return Math.min(this.f("crc_width") || 16, 16); }
    get crcMask() { return (1 << this.crcWidth) - 1; }
    // line coder
    lcReset(level) { this.lc_lvl = level & 1; this.lc_run = 0; this.lc_last = 0; this.lc_stuff = 0; this.lc_half = 0; this.lc_h1 = 0; }
    lcEmit(raw, level) {
      const mode = this.f("linecode");
      if (mode === 1) this.lc_lvl = raw;
      else if (mode === 2) { if (raw === 0) this.lc_lvl ^= 1; }
      else this.lc_lvl = level;
      const diff = this.f("lc_diff");
      this.chip.drive(this.idx, this.f("out_base"), diff ? 2 : 1, this.lc_lvl | ((this.lc_lvl ^ 1) << 1));
    }
    lcCount(bit) {
      if (this.f("stuff_any")) this.lc_run = bit === this.lc_last ? Math.min(15, this.lc_run + 1) : 1;
      else this.lc_run = bit ? Math.min(15, this.lc_run + 1) : 0;
      this.lc_last = bit;
      const n = this.f("stuff_n");
      if (n && this.lc_run >= n) this.lc_stuff = 1;
    }
    jmpPinCond() { const p = this.chip.pinIn(this.f("jmp_pin")); return this.f("linecode") ? p === this.lc_lvl : p === 1; }
    lcStuffBit() { return this.f("stuff_any") ? this.lc_last ^ 1 : 0; }
    lcAfterStuff(bit) { this.lc_stuff = 0; this.lc_last = bit; this.lc_run = this.f("stuff_any") ? 1 : 0; }
    readPins(base, n) { let v = 0; for (let i = 0; i < n; i++) v |= this.chip.pinIn((base + i) % NPINS) << i; return v; }
    crcAlign(v) { return ((v & this.crcMask) << (16 - this.crcWidth)) & MASK16; }
    crcValue(raw) { return (raw === undefined ? this.crc : raw) >> (16 - this.crcWidth); }
    crcFeed(bit) {
      const top = (this.crc >> 15) & 1;
      this.crc = (this.crc << 1) & MASK16;
      if (top ^ bit) this.crc ^= this.crcAlign(this.f("crc_poly"));
    }
    shiftOut(n) {
      const mask = (1 << n) - 1; let data, wire = [];
      if (this.f("out_shr")) { data = this.osr & mask; this.osr >>>= n; for (let i = 0; i < n; i++) wire.push((data >> i) & 1); }
      else { data = (this.osr >> (16 - n)) & mask; this.osr = (this.osr << n) & MASK16; for (let i = 0; i < n; i++) wire.push((data >> (n - 1 - i)) & 1); }
      this.osr_cnt = Math.min(16, this.osr_cnt + n);
      if (this.crc_on && !this.f("crc_snoop_in")) this.crc_pend = wire;
      return data;
    }
    shiftIn(v, n) {
      v &= (1 << n) - 1;
      if (this.f("in_shr")) this.isr = ((this.isr >>> n) | (v << (16 - n))) & MASK16;
      else this.isr = ((this.isr << n) | v) & MASK16;
      this.isr_cnt = Math.min(16, this.isr_cnt + n);
      if (this.crc_on && this.f("crc_snoop_in")) { const w = []; for (let i = 0; i < n; i++) w.push((v >> i) & 1); this.crc_pend = w; }
    }
    clock() {
      this.crc_read = this.crc;
      const pend = this.crc_pend; this.crc_pend = null;
      if (pend && pend.length) for (const b of pend) this.crcFeed(b);
      if (this.pending !== null) {
        const [kind, instr] = this.pending; this.pending = null;
        if (kind === "exec") this.tick(instr); else { this.delay = 0; this.tick(); }
        if (this.enabled) {                 // illegal while enabled (BAD_CMD): divider still advances
          this.acc += 256;
          if (this.acc >= this.clkdiv) this.acc -= this.clkdiv;
        }
        return;
      }
      if (!this.enabled) return;
      this.acc += 256;
      if (this.acc < this.clkdiv) return;
      this.acc -= this.clkdiv;
      this.tick();
    }
    tick(forced) {
      const isForced = forced !== undefined;
      if (!isForced && this.delay > 0) { this.delay -= 1; return; }
      const instr = isForced ? forced : this.imem[this.pc];
      const op = instr >> 13, sd = (instr >> 8) & 0x1F, args = instr & 0xFF;
      const sc = this.f("side_count"), sopt = this.f("side_opt"), dbits = 5 - sc - sopt;
      const delay = sd & ((1 << dbits) - 1);
      if (sc && (!sopt || (sd >> 4) & 1)) {
        const sv = (sd >> dbits) & ((1 << sc) - 1);
        this.chip.drive(this.idx, this.f("side_base"), sc, sv, this.f("side_pindir"));
      }
      const [stalled, nextPc] = this.execute(op, args);
      if (stalled) return;
      if (isForced) { if (nextPc !== null) this.pc = nextPc; return; }
      this.delay = delay;
      if (nextPc !== null) this.pc = nextPc;
      else if (this.pc === this.f("wrap_top")) this.pc = this.f("wrap_bottom");
      else this.pc = (this.pc + 1) & 31;
    }
    execute(op, args) {
      const chip = this.chip;
      if (op === 0) {
        const cond = args >> 5, addr = args & 31;
        const take = [true, this.x === 0, this.x !== 0, this.y === 0, this.y !== 0, this.x !== this.y,
                      this.jmpPinCond(), this.osr_cnt < this.pullThresh || (this.lc_stuff && [1, 2].includes(this.f("linecode")))][cond];
        if (cond === 2) this.x = (this.x - 1) & MASK16;
        if (cond === 4) this.y = (this.y - 1) & MASK16;
        return [false, take ? addr : null];
      }
      if (op === 1) {
        const pol = args >> 7, src = (args >> 5) & 3, idx = args & 31;
        let val;
        if (src === 0) val = chip.pinIn((this.f("in_base") + idx) % NPINS);
        else if (src === 1) val = chip.pinIn(idx % NPINS);
        else if (src === 2) val = (chip.flags_q >> (idx & 7)) & 1;
        else return [false, null];
        if (val !== pol) return [true, null];
        if (src === 2 && pol === 1) chip.flagWrite(idx & 7, 0);
        return [false, null];
      }
      if (op === 2) {
        const src = args >> 5, n = Math.min((args & 31) || 16, 16);
        if (this.f("linecode") && src === 0 && n === 1) return this.lcIn();
        const willPush = this.f("autopush") && Math.min(16, this.isr_cnt + n) >= this.pushThresh;
        if (willPush && this.rxf.length >= FIFO_DEPTH) return [true, null];
        const v = [this.readPins(this.f("in_base"), n), this.x, this.y, 0, this.isr, this.osr, this.crcValue(this.crc_read), 0][src];
        this.shiftIn(v, n);
        if (willPush) { this.rxf.push(this.isr); this.isr = 0; this.isr_cnt = 0; }
        return [false, null];
      }
      if (op === 3) {
        const dst = args >> 5, n = Math.min((args & 31) || 16, 16);
        if (this.f("linecode") && dst === 0 && n === 1) return this.lcOut();
        if (this.f("autopull") && this.osr_cnt >= this.pullThresh) {
          if (!this.txf.length) return [true, null];
          this.osr = this.txf.shift(); this.osr_cnt = 0;
        }
        const data = this.shiftOut(n);
        if (dst === 0) chip.drive(this.idx, this.f("out_base"), this.f("out_count"), data);
        else if (dst === 1) this.x = data;
        else if (dst === 2) this.y = data;
        else if (dst === 4) chip.drive(this.idx, this.f("out_base"), this.f("out_count"), data, true);
        else if (dst === 5) return [false, data & 31];
        else if (dst === 6) { this.isr = data; this.isr_cnt = n; }
        return [false, null];
      }
      if (op === 4) {
        const pull = args >> 7, iff = (args >> 6) & 1, blk = (args >> 5) & 1;
        if (pull) {
          if (iff && this.osr_cnt < this.pullThresh) return [false, null];
          if (this.txf.length) this.osr = this.txf.shift();
          else if (blk) return [true, null];
          else this.osr = this.x;
          this.osr_cnt = 0;
        } else {
          if (iff && this.isr_cnt < this.pushThresh) return [false, null];
          if (this.rxf.length < FIFO_DEPTH) this.rxf.push(this.isr);
          else if (blk) return [true, null];
          else this.chip.errEvent(ERR_PUSH_DROP, this.idx);       // noblock + full: dropped
          this.isr = 0; this.isr_cnt = 0;
        }
        return [false, null];
      }
      if (op === 5) {
        const dst = args >> 5, mop = (args >> 3) & 3, src = args & 7;
        let v = [this.readPins(this.f("in_base"), 16), this.x, this.y, 0, this.txf.length ? 0 : MASK16,
                 this.isr, this.osr, this.crcValue(this.crc_read)][src];
        if (mop === 1) v = ~v & MASK16; else if (mop === 2) v = bitrev16(v);
        if (dst === 0) chip.drive(this.idx, this.f("out_base"), this.f("out_count"), v);
        else if (dst === 1) this.x = v;
        else if (dst === 2) this.y = v;
        else if (dst === 3) chip.drive(this.idx, this.f("out_base"), this.f("out_count"), v, true);
        else if (dst === 4) this.crc = this.crcAlign(v);
        else if (dst === 5) return [false, v & 31];
        else if (dst === 6) { this.isr = v; this.isr_cnt = 0; }
        else if (dst === 7) { this.osr = v; this.osr_cnt = 0; }
        return [false, null];
      }
      if (op === 6) {
        const dst = args >> 5, d = args & 31;
        if (dst === 0) chip.drive(this.idx, this.f("set_base"), this.f("set_count"), d);
        else if (dst === 1) this.x = d;
        else if (dst === 2) this.y = d;
        else if (dst === 4) chip.drive(this.idx, this.f("set_base"), this.f("set_count"), d, true);
        return [false, null];
      }
      const sub = args >> 5, idx = args & 7;
      if (sub === 0) chip.flagWrite(idx, 1);
      else if (sub === 1) chip.flagWrite(idx, 0);
      else if (sub === 2) this.crc = this.crcAlign(this.f("crc_init"));
      else if (sub === 3) this.crc_on = true;
      else if (sub === 4) this.crc_on = false;
      else if (sub === 5) this.irq = true;
      else if (sub === 6) this.lcReset(args & 1);
      return [false, null];
    }
    lcOut() {
      const mode = this.f("linecode");
      if (mode !== 3 && this.lc_stuff) { const raw = this.lcStuffBit(); this.lcEmit(raw); this.lcAfterStuff(raw); return [false, null]; }
      if (this.f("autopull") && this.osr_cnt >= this.pullThresh) {
        if (!this.txf.length) return [true, null];
        this.osr = this.txf.shift(); this.osr_cnt = 0;
      }
      const b = this.f("out_shr") ? this.osr & 1 : (this.osr >> 15) & 1;
      if (mode === 3 && !this.lc_half) { this.lcEmit(undefined, b ^ 1); this.lc_half = 1; return [false, null]; }
      this.shiftOut(1);
      if (mode === 3) { this.lcEmit(undefined, b); this.lc_half = 0; }
      else { this.lcEmit(b); this.lcCount(b); }
      return [false, null];
    }
    lcError() { this.irq = true; this.isr = 0; this.isr_cnt = 0; return [false, this.f("wrap_bottom")]; }
    lcIn() {
      const mode = this.f("linecode"), s = this.chip.pinIn(this.f("in_base") % NPINS);
      if (mode === 3 && !this.lc_half) { this.lc_h1 = s; this.lc_half = 1; this.lc_lvl = s; return [false, null]; }
      const bit = mode !== 2 ? s : (s === this.lc_lvl ? 1 : 0);
      if (mode !== 3 && this.lc_stuff) {
        this.lc_lvl = s;
        const err = bit !== this.lcStuffBit();
        this.lcAfterStuff(bit);
        return err ? this.lcError() : [false, null];
      }
      const willPush = this.f("autopush") && Math.min(16, this.isr_cnt + 1) >= this.pushThresh;
      if (willPush && this.rxf.length >= FIFO_DEPTH) return [true, null];
      if (mode === 3) { this.lc_half = 0; this.lc_lvl = s; if (this.lc_h1 === s) return this.lcError(); }
      else { this.lc_lvl = s; this.lcCount(bit); }
      this.shiftIn(bit, 1);
      if (willPush) { this.rxf.push(this.isr); this.isr = 0; this.isr_cnt = 0; }
      return [false, null];
    }
  }

  class Chip {
    constructor(n = 3) {
      this.n = n; this.eng = []; for (let i = 0; i < n; i++) this.eng.push(new Engine(i, this));
      this.flags_q = 0; this.flags_d = 0;
      this.sync1 = new Array(NPINS).fill(0); this.sync2 = new Array(NPINS).fill(0);
      const mk = v => Array.from({ length: n }, () => new Array(NPINS).fill(v));
      this.out_val = mk(0); this.out_own = mk(false); this.oe_val = mk(0); this.oe_own = mk(false);
      this.ncycle = 0;
      this.err = 0; this.err_pending = 0; this.host_flag_op = null; this.in_cycle = false;
      this.pin_conflict = 0; this.conf_pending = 0;      // PIN_CONFLICT, bit k = pin 5 + k
    }
    errEvent(base, eng) {
      if (eng === undefined) this.err_pending |= 1 << base;
      else if (eng < ERR_ENGINES) this.err_pending |= 1 << (base + eng);
    }
    errCommit() {
      this.err |= this.err_pending; this.err_pending = 0;
      this.pin_conflict |= this.conf_pending; this.conf_pending = 0;
    }
    errValue() { return this.err | ((this.pin_conflict ? 1 : 0) << ERR_CONFLICT_ANY); }
    errAny() { return (this.errValue() & 0x7FFF) ? 1 : 0; }
    // pin ownership (docs/isa.md 9.4): effective = raw ownership AND ALLOW (pins 5..19)
    allowed(e, p) { return p >= PIN_LO && !!((this.eng[e].regs[11] >> (p - PIN_LO)) & 1); }
    effOwn(e, p, oe) { return (oe ? this.oe_own : this.out_own)[e][p] && this.allowed(e, p); }
    conflicts() {
      let c = 0;
      for (let p = PIN_LO; p < NPINS; p++) {
        let nv = 0, no = 0;
        for (let e = 0; e < this.n; e++) { nv += this.effOwn(e, p, false) ? 1 : 0; if (p >= 12) no += this.effOwn(e, p, true) ? 1 : 0; }
        if (nv >= 2 || no >= 2) c |= 1 << (p - PIN_LO);
      }
      return c;
    }
    rawOwn(e, oe) {
      let v = 0;
      if (oe) for (let k = 0; k < 8; k++) v |= (this.oe_own[e][12 + k] ? 1 : 0) << k;
      else for (let k = 0; k < 15; k++) v |= (this.out_own[e][PIN_LO + k] ? 1 : 0) << k;
      return v;
    }
    release(e) {
      for (let p = 0; p < NPINS; p++) {
        this.out_val[e][p] = 0; this.oe_val[e][p] = 0; this.out_own[e][p] = false; this.oe_own[e][p] = false;
      }
    }
    levels(which) {
      let v = 0;
      this.eng.slice(0, 4).forEach((e, i) => { v |= Math.min((which === "tx" ? e.txf : e.rxf).length, 7) << (4 * i); });
      return v;
    }
    pinIn(i) { return this.sync2[i % NPINS]; }
    drive(e, base, count, value, dirs) {
      for (let k = 0; k < Math.min(count, 16); k++) {
        const p = (base + k) % NPINS;
        if (p >= PIN_LO && !this.allowed(e, p)) this.errEvent(ERR_PIN_DENIED, e);   // raw still updated
        if (dirs) { this.oe_val[e][p] = (value >> k) & 1; this.oe_own[e][p] = true; }
        else { this.out_val[e][p] = (value >> k) & 1; this.out_own[e][p] = true; }
      }
    }
    resolved() {
      const val = new Array(NPINS).fill(0), oe = new Array(NPINS).fill(0);
      for (let p = 0; p < NPINS; p++) {
        for (let e = this.n - 1; e >= 0; e--) if (this.effOwn(e, p, false)) { val[p] = this.out_val[e][p]; break; }
        for (let e = this.n - 1; e >= 0; e--) if (this.effOwn(e, p, true)) { oe[p] = this.oe_val[e][p]; break; }
      }
      return [val, oe];
    }
    outputs() {
      const [val, oe] = this.resolved();
      let uo = 0, uio = 0, uoe = 0;
      for (let k = 0; k < 7; k++) uo |= val[5 + k] << k;
      for (let k = 0; k < 8; k++) { uio |= val[12 + k] << k; uoe |= oe[12 + k] << k; }
      return [uo, uio, uoe];
    }
    flagWrite(idx, v) { if (v) this.flags_d |= 1 << idx; else this.flags_d &= ~(1 << idx); }
    step(ui_in = 0, uio_in = 0, commit = true) {
      const [val] = this.resolved(), raw = new Array(NPINS).fill(0);
      this.conf_pending = this.conflicts();            // pre-edge ownership and ALLOW
      for (let k = 0; k < 5; k++) raw[k] = (ui_in >> (3 + k)) & 1;
      for (let k = 0; k < 7; k++) raw[5 + k] = val[5 + k];
      for (let k = 0; k < 8; k++) raw[12 + k] = (uio_in >> k) & 1;
      this.flags_d = this.flags_q;
      if (this.host_flag_op !== null) {              // host first, then engines 0..N-1
        const [a, v] = this.host_flag_op;
        this.flags_d = (a === G_FLAGS_SET ? (this.flags_d | v) : (this.flags_d & ~v)) & 0xFF;
        this.host_flag_op = null;
      }
      for (const e of this.eng) e.clock();
      this.flags_q = this.flags_d;
      this.sync2 = this.sync1; this.sync1 = raw;
      this.ncycle += 1;
      if (commit) this.errCommit();
      return this.outputs();
    }
    // one clock with an optional host op [cmd, eng, addr, data] (Chip.cycle in model/sim.py)
    cycle(ui_in = 0, uio_in = 0, op = null, spiAbort = false) {
      let rdata = null;
      this.in_cycle = true;
      if (op && op[0] === WR_GLB && [G_FLAGS_SET, G_FLAGS_CLR].includes(op[2] & 15))
        this.host_flag_op = [op[2] & 15, op[3] & 0xFF];
      if (op && PRE_CMDS.includes(op[0])) rdata = this.host(...op);
      this.step(ui_in, uio_in, false);
      if (op && !PRE_CMDS.includes(op[0])) this.host(...op);
      if (spiAbort) this.errEvent(ERR_SPI_ABORT);
      this.errCommit();
      this.in_cycle = false;
      return [this.outputs(), rdata];
    }
    // one host transaction (Chip.host in model/sim.py); outside cycle() errors apply at once
    host(cmd, eng = 0, addr = 0, data = 0) {
      const r = this._host(cmd, eng, addr, data);
      if (!this.in_cycle) this.errCommit();
      return r;
    }
    _host(cmd, eng, addr, data) {
      const e = eng < this.n ? this.eng[eng] : null;
      const bad = () => this.errEvent(ERR_BAD_CMD);
      if (cmd >= 12 || (ENGINE_CMDS.includes(cmd) && e === null)) { bad(); return 0; }
      if (e === null && ![RD_STATUS, CTRL, WR_GLB, RD_GLB].includes(cmd)) return 0;
      const a = addr & 15;
      if (cmd === WR_IMEM) e.imem[addr & 31] = data & MASK16;
      else if (cmd === WR_CFG) {
        if (a < N_CFG_REGS) e.regs[a] = data & (a === 11 ? 0x7FFF : MASK16);
        else bad();
      } else if (cmd === WR_TXF) {
        if (e.txf.length < FIFO_DEPTH) e.txf.push(data & MASK16);
        else this.errEvent(ERR_TXF_OVF, eng);
      } else if (cmd === RD_RXF) {
        if (!e.rxf.length) { this.errEvent(ERR_RXF_UDF, eng); return 0; }
        return e.rxf.shift();
      } else if (cmd === RD_STATUS) {
        let st = 0;
        this.eng.forEach((en, i) => {
          st |= (en.txf.length >= FIFO_DEPTH ? 1 : 0) << i;
          st |= (en.rxf.length ? 1 : 0) << (4 + i);
          st |= (en.irq ? 1 : 0) << (8 + i);
        });
        return st | (this.errAny() << 12);
      } else if (cmd === CTRL) {
        this.eng.forEach((en, i) => {
          if ((data >> (4 + i)) & 1) {
            en.restart();
            if (i < ERR_ENGINES) this.err_pending &= ~(1 << (ERR_PUSH_DROP + i));
          }
          if (i < ERR_ENGINES && ((data >> (8 + i)) & 1)) this.release(i);   // release wins
          en.enabled = !!((data >> i) & 1);
        });
      } else if (cmd === EXEC) {
        if (e.enabled) bad();
        e.pending = ["exec", data & MASK16];
      } else if (cmd === STEP) {
        if (e.enabled) bad();
        e.pending = ["step", 0];
      } else if (cmd === RD_DBG) {
        if (a >= 9) { bad(); return 0; }
        if (a === 7 || a === 8) return this.rawOwn(eng, a === 8);      // raw, not ALLOW-masked
        return [e.pc, e.x, e.y, e.osr, e.isr, e.crcValue(), this.flags_q][a];
      } else if (cmd === RD_GLB) {
        if (a >= 10) { bad(); return 0; }
        if (a === G_FLAGS_SET || a === G_FLAGS_CLR) return this.flags_q;
        if (a === G_ERR) return this.errValue();
        if (a === G_PIN_CONFLICT) return this.pin_conflict;
        if (a === G_TX_LEVEL) return this.levels("tx");
        if (a === G_RX_LEVEL) return this.levels("rx");
        return 0;
      } else if (cmd === WR_GLB) {
        if (a >= 10 || G_READ_ONLY.includes(a)) bad();
        else if (a === G_FLAGS_SET || a === G_FLAGS_CLR) {
          if (!this.in_cycle) {
            const v = data & 0xFF;
            this.flags_q = a === G_FLAGS_SET ? (this.flags_q | v) : (this.flags_q & ~v);
          }
        } else if (a === G_ERR) this.err &= ~(data & ERR_W1C_MASK);
        else if (a === G_PIN_CONFLICT) this.pin_conflict &= ~(data & 0x7FFF);
      }
      return 0;
    }
    // host helpers (transaction level, like Chip.host in model/sim.py)
    configure(eng, fields) {
      const regs = this.eng[eng].regs;
      for (const [name, v] of Object.entries(fields)) {
        if (!has(CFG_FIELDS, name)) throw new Error(`unknown config field ${name}`);
        const [r, lsb, w] = CFG_FIELDS[name], m = ((1 << w) - 1) << lsb;
        regs[r] = ((regs[r] & ~m) | ((v << lsb) & m)) & MASK16;
      }
    }
    load(eng, prog, fields = {}) {
      prog.words.forEach((w, i) => { this.eng[eng].imem[i] = w & MASK16; });
      this.configure(eng, Object.assign({ wrap_bottom: prog.wrap_bottom, wrap_top: prog.wrap_top,
        side_count: prog.side_count, side_opt: prog.side_opt, side_pindir: prog.side_pindir }, fields));
    }
    enable(mask, restart = 0) { this.host(CTRL, 0, 0, (restart << 4) | mask); }
    // page helpers: check first, so polling a full/empty FIFO raises no error
    txPush(eng, w) { if (this.eng[eng].txf.length >= FIFO_DEPTH) return false; this.host(WR_TXF, eng, 0, w); return true; }
    rxPop(eng) { return this.eng[eng].rxf.length ? this.host(RD_RXF, eng) : null; }
  }

  const api = { assemble, AsmError, Chip, CFG_FIELDS, NPINS, WR_IMEM, WR_CFG, WR_TXF, RD_RXF,
                RD_STATUS, CTRL, EXEC, STEP, RD_DBG, WR_GLB, RD_GLB };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.ProtoEmu = api;
})(typeof window !== "undefined" ? window : this);
