"""Cycle-accurate golden model of the protocol emulator (spec v0.1, docs/isa.md).

One call to Chip.step() == one rising edge of clk. The RTL must match this model
cycle for cycle (pins, PC, X, Y, OSR, ISR, FIFOs, CRC, FLAGS).

Timing rules modelled here (RTL must follow):
  * Inputs pass a 2-flop synchronizer: engines see pad values from 2 cycles earlier.
  * Each engine advances only on its divider tick: tick when acc+256 >= div.
  * Side-set is applied when an instruction issues, even if it then stalls.
  * Delay ticks start after the instruction completes (not while stalled).
  * FLAGS written in cycle c are visible to all engines in cycle c+1;
    if engines write the same flag in one cycle, the higher engine index wins.
  * Pin ownership (docs/isa.md section 9.4): an engine owns a pin (value and OE separately)
    once it drives it; restart keeps ownership, release (CTRL[10:8]) clears it. Effective
    ownership = raw ownership AND the engine's ALLOW mask (cfg 11, pins 5..19); the highest
    engine index that effectively owns a pin wins, value and OE resolved independently.
    PIN_CONFLICT latches pins with 2+ effective owners; a drive outside ALLOW sets PIN_DENIED.
  * Pin-write counts (OUT_COUNT, SET_COUNT, SIDE_COUNT) and CRC_WIDTH clamp to 16.
  * CRC is pipelined: bits fed by an instruction are absorbed on the NEXT clock;
    an instruction reading CRC sees the value before that clock's update.
  * Host transactions (one per cycle, see Chip.cycle):
      - reads (RD_RXF, RD_STATUS, RD_DBG) sample state BEFORE the clock edge,
        and an RD_RXF pop frees FIFO space for an engine push in the same cycle;
      - writes take effect AT the edge, after the engines' own update
        (a TX FIFO push can use the slot freed by an engine PULL in the same cycle);
      - EXEC/STEP run inside that clock cycle, with pre-edge pins and flags
        (only legal while the engine is disabled).
  * Global register block (WR_GLB / RD_GLB, docs/isa.md section 9):
      - host flag writes (FLAGS W1S / W1C) apply BEFORE the engines' flag writes of the
        same cycle, so an engine write to the same flag wins;
      - ERR is sticky, write-one-to-clear; an error event in the same cycle as the clear wins;
      - a noblock PUSH drop is not reported when the engine is restarted in that cycle;
      - PIN_CONFLICT is sticky, W1C; a conflict present before the edge wins over the clear.
"""
from collections import deque

MASK16 = 0xFFFF
NPINS = 20
FIFO_DEPTH = 4

# Host commands (spec section 9)
WR_IMEM, WR_CFG, WR_TXF, RD_RXF, RD_STATUS, CTRL, EXEC, STEP, RD_DBG = range(1, 10)
WR_GLB, RD_GLB = 10, 11                       # global register block; 12..15 are invalid
ENGINE_CMDS = (WR_IMEM, WR_CFG, WR_TXF, RD_RXF, EXEC, STEP, RD_DBG)

# Global register addresses (WR_GLB / RD_GLB, addr[3:0])
G_TS, G_TS_DIV, G_FLAGS_SET, G_FLAGS_CLR, G_ERR, G_PIN_CONFLICT, G_IRQ, G_IRQ_CFG, \
    G_TX_LEVEL, G_RX_LEVEL = range(10)
G_READ_ONLY = (G_TS, G_TX_LEVEL, G_RX_LEVEL)              # writes are BAD_CMD
# ERR bits (engines 0..2 only)
ERR_TXF_OVF, ERR_SPI_ABORT, ERR_RXF_UDF, ERR_BAD_CMD, ERR_PUSH_DROP = 0, 3, 4, 7, 8
ERR_CONFLICT_ANY, ERR_PIN_DENIED = 11, 12
ERR_W1C_MASK = 0x77FF                                     # bits 14:12, 10:0 (11 is read-only)
ERR_ENGINES = 3

# Config fields: name -> (register, lsb, width)   (spec section 7)
CFG_FIELDS = {
    "clkdiv_int":  (0, 0, 16), "clkdiv_frac": (1, 0, 8),
    "out_base":    (2, 0, 5),  "out_count":   (2, 5, 5),  "in_base":    (2, 10, 5),
    "set_base":    (3, 0, 5),  "set_count":   (3, 5, 3),  "side_base":  (3, 8, 5),
    "side_count":  (3, 13, 2), "side_opt":    (3, 15, 1),
    "jmp_pin":     (4, 0, 5),  "out_shr":     (4, 5, 1),  "in_shr":     (4, 6, 1),
    "autopull":    (4, 7, 1),  "autopush":    (4, 8, 1),  "side_pindir": (4, 9, 1),
    "pull_thresh": (5, 0, 5),  "push_thresh": (5, 5, 5),
    "wrap_bottom": (6, 0, 5),  "wrap_top":    (6, 5, 5),
    "crc_poly":    (7, 0, 16), "crc_init":    (8, 0, 16),
    "crc_width":   (9, 0, 5),  "crc_reflect": (9, 5, 1),  "crc_snoop_in": (9, 6, 1),
    "linecode":    (10, 0, 2), "stuff_n":     (10, 2, 4),  "stuff_any":  (10, 6, 1),
    "lc_diff":     (10, 7, 1),
    "allow":       (11, 0, 15),
}
N_CFG_REGS = 12
ALLOW_RESET = 0x7FFF                  # cfg 11: bit k = engine may drive pin 5 + k
PIN_LO = 5                            # pins 0..4 are inputs only: never owned effectively


def bitrev16(v):
    return int(f"{v & MASK16:016b}"[::-1], 2)


class Engine:
    def __init__(self, idx, chip):
        self.idx, self.chip = idx, chip
        self.imem = [0] * 32
        self.regs = [0] * N_CFG_REGS
        self.regs[0] = 1                      # CLKDIV_INT = 1 -> tick every clock
        self.regs[11] = ALLOW_RESET           # ALLOW: every pin 5..19
        self.enabled = False
        self.pending = None                   # host EXEC/STEP, executed on next clock
        self.txf, self.rxf = deque(), deque()
        self.restart()

    # ---------- state ----------
    def restart(self):
        self.pc = 0
        self.x = self.y = 0
        self.osr, self.osr_cnt = 0, 16        # empty
        self.isr, self.isr_cnt = 0, 0
        self.delay = 0
        self.acc = 0
        self.crc, self.crc_on = 0, False
        self.crc_pend = None                  # bits fed by the previous clock's instruction
        self.crc_read = 0                     # CRC value instructions see this clock
        self.irq = False
        self.lc_reset(0)
        self.txf.clear()
        self.rxf.clear()

    def f(self, name):
        r, lsb, w = CFG_FIELDS[name]
        return (self.regs[r] >> lsb) & ((1 << w) - 1)

    @property
    def clkdiv(self):
        return (self.f("clkdiv_int") or 65536) * 256 + self.f("clkdiv_frac")

    @property
    def pull_thresh(self):
        return min(self.f("pull_thresh") or 16, 16)

    @property
    def push_thresh(self):
        return min(self.f("push_thresh") or 16, 16)

    @property
    def crc_width(self):
        return min(self.f("crc_width") or 16, 16)

    @property
    def crc_mask(self):
        return (1 << self.crc_width) - 1

    # ---------- line coder (LINECODE register, docs/isa.md §8.1) ----------
    def lc_reset(self, level):
        self.lc_lvl, self.lc_run, self.lc_last = level & 1, 0, 0
        self.lc_stuff, self.lc_half, self.lc_h1 = 0, 0, 0

    def lc_emit(self, raw=None, level=None):
        """Drive the line: NRZ level = raw bit, NRZI toggles on 0, Manchester gives level."""
        mode = self.f("linecode")
        if mode == 1:
            self.lc_lvl = raw
        elif mode == 2:
            if raw == 0:
                self.lc_lvl ^= 1
        else:
            self.lc_lvl = level
        diff = self.f("lc_diff")
        self.chip.drive(self.idx, self.f("out_base"), 2 if diff else 1,
                        self.lc_lvl | ((self.lc_lvl ^ 1) << 1))

    def lc_count(self, bit):
        """Run-length bookkeeping after a data bit; arms a stuff bit after STUFF_N."""
        if self.f("stuff_any"):
            self.lc_run = min(15, self.lc_run + 1) if bit == self.lc_last else 1
        else:
            self.lc_run = min(15, self.lc_run + 1) if bit else 0
        self.lc_last = bit
        n = self.f("stuff_n")
        if n and self.lc_run >= n:
            self.lc_stuff = 1

    def jmp_pin_cond(self):
        """JMP PIN: pin high; with the line coder on, pin equal to the line level
        (TX: the bus matches what we drive; RX: no edge since the last sample)."""
        p = self.chip.pin_in(self.f("jmp_pin"))
        return p == self.lc_lvl if self.f("linecode") else p == 1

    def lc_stuff_bit(self):
        return (self.lc_last ^ 1) if self.f("stuff_any") else 0

    def lc_after_stuff(self, bit):
        self.lc_stuff, self.lc_last = 0, bit
        self.lc_run = 1 if self.f("stuff_any") else 0

    # ---------- helpers ----------
    def read_pins(self, base, n):
        v = 0
        for i in range(n):
            v |= self.chip.pin_in((base + i) % NPINS) << i
        return v

    # CRC is stored LEFT-aligned (MSB at bit 15) so the hardware update is a
    # plain shift/XOR per bit. crc_value() is the right-aligned value software sees.
    def crc_align(self, v):
        return ((v & self.crc_mask) << (16 - self.crc_width)) & MASK16

    def crc_value(self, raw=None):
        return (self.crc if raw is None else raw) >> (16 - self.crc_width)

    def crc_feed(self, bit):
        top = (self.crc >> 15) & 1
        self.crc = (self.crc << 1) & MASK16
        if top ^ bit:
            self.crc ^= self.crc_align(self.f("crc_poly"))

    def shift_out(self, n):
        mask = (1 << n) - 1
        if self.f("out_shr"):
            data = self.osr & mask
            self.osr >>= n
            wire = [(data >> i) & 1 for i in range(n)]
        else:
            data = (self.osr >> (16 - n)) & mask
            self.osr = (self.osr << n) & MASK16
            wire = [(data >> (n - 1 - i)) & 1 for i in range(n)]
        self.osr_cnt = min(16, self.osr_cnt + n)
        if self.crc_on and not self.f("crc_snoop_in"):
            self.crc_pend = wire
        return data

    def shift_in(self, v, n):
        v &= (1 << n) - 1
        if self.f("in_shr"):
            self.isr = ((self.isr >> n) | (v << (16 - n))) & MASK16
        else:
            self.isr = ((self.isr << n) | v) & MASK16
        self.isr_cnt = min(16, self.isr_cnt + n)
        if self.crc_on and self.f("crc_snoop_in"):
            self.crc_pend = [(v >> i) & 1 for i in range(n)]

    # ---------- clocking ----------
    def clock(self):
        # CRC pipeline: instructions this clock read the pre-update value; bits fed
        # by the previous clock's instruction are absorbed now; reset/MOV override.
        self.crc_read = self.crc
        pend, self.crc_pend = self.crc_pend, None
        if pend:
            for b in pend:
                self.crc_feed(b)
        if self.pending is not None:          # host EXEC/STEP (engine must be disabled)
            kind, instr = self.pending
            self.pending = None
            if kind == "exec":
                self.tick(forced=instr)
            else:
                self.delay = 0
                self.tick()
            if self.enabled:                  # illegal while enabled (BAD_CMD): the divider
                self.acc += 256               # still advances; a tick due this cycle is
                if self.acc >= self.clkdiv:   # consumed by the host instruction
                    self.acc -= self.clkdiv
            return
        if not self.enabled:
            return
        self.acc += 256
        if self.acc < self.clkdiv:
            return
        self.acc -= self.clkdiv
        self.tick()

    def tick(self, forced=None):
        if forced is None and self.delay > 0:
            self.delay -= 1
            return
        instr = forced if forced is not None else self.imem[self.pc]
        op, sd, args = instr >> 13, (instr >> 8) & 0x1F, instr & 0xFF

        sc, sopt = self.f("side_count"), self.f("side_opt")
        dbits = 5 - sc - sopt
        delay = sd & ((1 << dbits) - 1)
        if sc and (not sopt or (sd >> 4) & 1):
            sv = (sd >> dbits) & ((1 << sc) - 1)
            self.chip.drive(self.idx, self.f("side_base"), sc, sv, dirs=self.f("side_pindir"))

        stalled, next_pc = self.execute(op, args)
        if stalled:
            return
        if forced is not None:
            if next_pc is not None:
                self.pc = next_pc
            return
        self.delay = delay
        if next_pc is not None:
            self.pc = next_pc
        elif self.pc == self.f("wrap_top"):
            self.pc = self.f("wrap_bottom")
        else:
            self.pc = (self.pc + 1) & 31

    # ---------- instructions ----------
    def execute(self, op, args):
        """Returns (stalled, next_pc or None)."""
        chip = self.chip

        if op == 0:                                            # JMP
            cond, addr = args >> 5, args & 31
            take = [True, self.x == 0, self.x != 0, self.y == 0, self.y != 0,
                    self.x != self.y, self.jmp_pin_cond(),
                    self.osr_cnt < self.pull_thresh
                    or (self.lc_stuff and self.f("linecode") in (1, 2))][cond]
            if cond == 2:
                self.x = (self.x - 1) & MASK16
            if cond == 4:
                self.y = (self.y - 1) & MASK16
            return False, addr if take else None

        if op == 1:                                            # WAIT
            pol, src, idx = args >> 7, (args >> 5) & 3, args & 31
            if src == 0:
                val = chip.pin_in((self.f("in_base") + idx) % NPINS)
            elif src == 1:
                val = chip.pin_in(idx % NPINS)
            elif src == 2:
                val = (chip.flags_q >> (idx & 7)) & 1
            else:
                return False, None
            if val != pol:
                return True, None
            if src == 2 and pol == 1:
                chip.flag_write(idx & 7, 0)
            return False, None

        if op == 2:                                            # IN
            src, n = args >> 5, min((args & 31) or 16, 16)
            mode = self.f("linecode")
            if mode and src == 0 and n == 1:
                return self.lc_in()
            will_push = self.f("autopush") and min(16, self.isr_cnt + n) >= self.push_thresh
            if will_push and len(self.rxf) >= FIFO_DEPTH:
                return True, None
            v = [self.read_pins(self.f("in_base"), n), self.x, self.y, 0,
                 self.isr, self.osr, self.crc_value(self.crc_read), 0][src]
            self.shift_in(v, n)
            if will_push:
                self.rxf.append(self.isr)
                self.isr, self.isr_cnt = 0, 0
            return False, None

        if op == 3:                                            # OUT
            dst, n = args >> 5, min((args & 31) or 16, 16)
            mode = self.f("linecode")
            if mode and dst == 0 and n == 1:
                return self.lc_out()
            if self.f("autopull") and self.osr_cnt >= self.pull_thresh:
                if not self.txf:
                    return True, None
                self.osr, self.osr_cnt = self.txf.popleft(), 0
            data = self.shift_out(n)
            if dst == 0:
                chip.drive(self.idx, self.f("out_base"), self.f("out_count"), data)
            elif dst == 1:
                self.x = data
            elif dst == 2:
                self.y = data
            elif dst == 4:
                chip.drive(self.idx, self.f("out_base"), self.f("out_count"), data, dirs=True)
            elif dst == 5:
                return False, data & 31
            elif dst == 6:
                self.isr, self.isr_cnt = data, n
            return False, None

        if op == 4:                                            # PUSH / PULL
            pull, iff, blk = args >> 7, (args >> 6) & 1, (args >> 5) & 1
            if pull:
                if iff and self.osr_cnt < self.pull_thresh:
                    return False, None
                if self.txf:
                    self.osr = self.txf.popleft()
                elif blk:
                    return True, None
                else:
                    self.osr = self.x
                self.osr_cnt = 0
            else:
                if iff and self.isr_cnt < self.push_thresh:
                    return False, None
                if len(self.rxf) < FIFO_DEPTH:
                    self.rxf.append(self.isr)
                elif blk:
                    return True, None
                else:
                    chip.err_event(ERR_PUSH_DROP, self.idx)       # noblock + full: dropped
                self.isr, self.isr_cnt = 0, 0
            return False, None

        if op == 5:                                            # MOV
            dst, mop, src = args >> 5, (args >> 3) & 3, args & 7
            v = [self.read_pins(self.f("in_base"), 16), self.x, self.y, 0,
                 0 if self.txf else MASK16, self.isr, self.osr, self.crc_value(self.crc_read)][src]
            if mop == 1:
                v = ~v & MASK16
            elif mop == 2:
                v = bitrev16(v)
            if dst == 0:
                chip.drive(self.idx, self.f("out_base"), self.f("out_count"), v)
            elif dst == 1:
                self.x = v
            elif dst == 2:
                self.y = v
            elif dst == 3:
                chip.drive(self.idx, self.f("out_base"), self.f("out_count"), v, dirs=True)
            elif dst == 4:
                self.crc = self.crc_align(v)
            elif dst == 5:
                return False, v & 31
            elif dst == 6:
                self.isr, self.isr_cnt = v, 0
            elif dst == 7:
                self.osr, self.osr_cnt = v, 0
            return False, None

        if op == 6:                                            # SET
            dst, d = args >> 5, args & 31
            if dst == 0:
                chip.drive(self.idx, self.f("set_base"), self.f("set_count"), d)
            elif dst == 1:
                self.x = d
            elif dst == 2:
                self.y = d
            elif dst == 4:
                chip.drive(self.idx, self.f("set_base"), self.f("set_count"), d, dirs=True)
            return False, None

        # op == 7: SYS
        sub, idx = args >> 5, args & 7
        if sub == 0:
            chip.flag_write(idx, 1)
        elif sub == 1:
            chip.flag_write(idx, 0)
        elif sub == 2:
            self.crc = self.crc_align(self.f("crc_init"))
        elif sub == 3:
            self.crc_on = True
        elif sub == 4:
            self.crc_on = False
        elif sub == 5:
            self.irq = True
        elif sub == 6:
            self.lc_reset(args & 1)
        return False, None

    # ---------- line-coded OUT pins, 1 / IN pins, 1 ----------
    # A "slip" (stuff bit, Manchester first half) executes normally (pins, delay, PC)
    # but consumes no data: OSR / ISR and their counters are unchanged, no CRC feed.
    def lc_out(self):
        mode = self.f("linecode")
        if mode != 3 and self.lc_stuff:                        # insert a stuff bit
            raw = self.lc_stuff_bit()
            self.lc_emit(raw=raw)
            self.lc_after_stuff(raw)
            return False, None
        if self.f("autopull") and self.osr_cnt >= self.pull_thresh:
            if not self.txf:
                return True, None
            self.osr, self.osr_cnt = self.txf.popleft(), 0
        b = (self.osr & 1) if self.f("out_shr") else (self.osr >> 15) & 1
        if mode == 3 and not self.lc_half:                     # Manchester first half
            self.lc_emit(level=b ^ 1)
            self.lc_half = 1
            return False, None
        self.shift_out(1)
        if mode == 3:
            self.lc_emit(level=b)
            self.lc_half = 0
        else:
            self.lc_emit(raw=b)
            self.lc_count(b)
        return False, None

    def lc_error(self):
        """RX line error: IRQ, drop the partial ISR, continue at WRAP_BOTTOM."""
        self.irq = True
        self.isr, self.isr_cnt = 0, 0
        return False, self.f("wrap_bottom")

    def lc_in(self):
        mode = self.f("linecode")
        s = self.chip.pin_in(self.f("in_base") % NPINS)
        if mode == 3 and not self.lc_half:                     # Manchester first half
            self.lc_h1, self.lc_half, self.lc_lvl = s, 1, s
            return False, None
        bit = s if mode != 2 else int(s == self.lc_lvl)
        if mode != 3 and self.lc_stuff:                        # drop the stuff bit
            self.lc_lvl = s
            err = bit != self.lc_stuff_bit()
            self.lc_after_stuff(bit)
            if err:                                            # stuff error (flag, EOF, idle)
                return self.lc_error()
            return False, None
        will_push = self.f("autopush") and min(16, self.isr_cnt + 1) >= self.push_thresh
        if will_push and len(self.rxf) >= FIFO_DEPTH:
            return True, None
        if mode == 3:
            self.lc_half, self.lc_lvl = 0, s
            if self.lc_h1 == s:                                # code violation
                return self.lc_error()
        else:
            self.lc_lvl = s
            self.lc_count(bit)
        self.shift_in(bit, 1)
        if will_push:
            self.rxf.append(self.isr)
            self.isr, self.isr_cnt = 0, 0
        return False, None


class Chip:
    """Top level: N engines, pin mux, synchronizers, flags, host command interface."""

    def __init__(self, n_engines=4):
        self.n = n_engines
        self.eng = [Engine(i, self) for i in range(n_engines)]
        self.flags_q = self.flags_d = 0
        self.sync1 = [0] * NPINS
        self.sync2 = [0] * NPINS
        self.out_val = [[0] * NPINS for _ in range(n_engines)]
        self.out_own = [[False] * NPINS for _ in range(n_engines)]
        self.oe_val = [[0] * NPINS for _ in range(n_engines)]
        self.oe_own = [[False] * NPINS for _ in range(n_engines)]
        self.ncycle = 0
        self.last_read = 0
        self.err = 0                 # ERR register (sticky, W1C); bit 11 is not stored
        self.pin_conflict = 0        # PIN_CONFLICT (sticky, W1C), bit k = pin 5 + k
        self.conf_pending = 0        # conflicts present before this cycle's edge
        self.err_pending = 0         # error events of the current cycle, applied at the edge
        self.host_flag_op = None     # (addr, data) of a host FLAGS write in the current cycle
        self.in_cycle = False

    # ---------- pins ----------
    def pin_in(self, i):
        return self.sync2[i % NPINS]

    def allowed(self, e, p):
        """Effective-ownership mask bit: pins 5..19 per the engine's ALLOW register."""
        return p >= PIN_LO and bool((self.eng[e].regs[11] >> (p - PIN_LO)) & 1)

    def drive(self, e, base, count, value, dirs=False):
        for k in range(min(count, 16)):
            p = (base + k) % NPINS
            if p >= PIN_LO and not self.allowed(e, p):
                self.err_event(ERR_PIN_DENIED, e)       # raw state is still updated
            if dirs:
                self.oe_val[e][p], self.oe_own[e][p] = (value >> k) & 1, True
            else:
                self.out_val[e][p], self.out_own[e][p] = (value >> k) & 1, True

    def eff_own(self, e, p, oe=False):
        return (self.oe_own if oe else self.out_own)[e][p] and self.allowed(e, p)

    def resolved(self):
        val, oe = [0] * NPINS, [0] * NPINS
        for p in range(NPINS):
            for e in reversed(range(self.n)):
                if self.eff_own(e, p):
                    val[p] = self.out_val[e][p]
                    break
            for e in reversed(range(self.n)):
                if self.eff_own(e, p, oe=True):
                    oe[p] = self.oe_val[e][p]
                    break
        return val, oe

    def conflicts(self):
        """Pins (bit k = pin 5 + k) with 2+ effective value owners (pins 5..19) or 2+
        effective OE owners (pins 12..19; OE has no effect on the output-only pins 5..11)."""
        c = 0
        for p in range(PIN_LO, NPINS):
            nv = sum(self.eff_own(e, p) for e in range(self.n))
            no = sum(self.eff_own(e, p, oe=True) for e in range(self.n)) if p >= 12 else 0
            if nv >= 2 or no >= 2:
                c |= 1 << (p - PIN_LO)
        return c

    def raw_own(self, e, oe=False):
        """RD_DBG 7 (value, pins 5..19 in bits 14:0) / 8 (OE, pins 12..19 in bits 7:0)."""
        if oe:
            return sum(int(self.oe_own[e][12 + k]) << k for k in range(8))
        return sum(int(self.out_own[e][PIN_LO + k]) << k for k in range(15))

    def release(self, e):
        for p in range(NPINS):
            self.out_val[e][p] = self.oe_val[e][p] = 0
            self.out_own[e][p] = self.oe_own[e][p] = False

    def outputs(self):
        """Returns (uo_out, uio_out, uio_oe) as seen on the chip pins."""
        val, oe = self.resolved()
        uo = sum(val[5 + k] << k for k in range(7))          # uo[7] = host MISO (0 here)
        uio_out = sum(val[12 + k] << k for k in range(8))
        uio_oe = sum(oe[12 + k] << k for k in range(8))
        return uo, uio_out, uio_oe

    def err_event(self, base, eng=None):
        """Record an error event of this cycle (engine events only for engines 0..2)."""
        if eng is None:
            self.err_pending |= 1 << base
        elif eng < ERR_ENGINES:
            self.err_pending |= 1 << (base + eng)

    def err_commit(self):
        self.err |= self.err_pending
        self.err_pending = 0
        self.pin_conflict |= self.conf_pending
        self.conf_pending = 0

    def err_value(self):
        """ERR as read by the host: bit 11 CONFLICT_ANY mirrors |PIN_CONFLICT."""
        return self.err | (int(bool(self.pin_conflict)) << ERR_CONFLICT_ANY)

    def err_any(self):
        return int(bool(self.err_value() & 0x7FFF))

    def levels(self, which):
        v = 0
        for i, e in enumerate(self.eng[:4]):
            v |= min(len(e.txf if which == "tx" else e.rxf), 7) << (4 * i)
        return v

    def flag_write(self, idx, v):
        if v:
            self.flags_d |= 1 << idx
        else:
            self.flags_d &= ~(1 << idx)

    # ---------- clock ----------
    def step(self, ui_in=0, uio_in=0, commit=True):
        val, _ = self.resolved()
        self.conf_pending = self.conflicts()          # pre-edge ownership and ALLOW
        raw = [0] * NPINS
        for k in range(5):
            raw[k] = (ui_in >> (3 + k)) & 1
        for k in range(7):
            raw[5 + k] = val[5 + k]
        for k in range(8):
            raw[12 + k] = (uio_in >> k) & 1
        self.flags_d = self.flags_q
        if self.host_flag_op is not None:             # host first, then engines 0..N-1
            a, v = self.host_flag_op
            self.flags_d = (self.flags_d | v) if a == G_FLAGS_SET else (self.flags_d & ~v)
            self.flags_d &= 0xFF
            self.host_flag_op = None
        for e in self.eng:
            e.clock()
        self.flags_q = self.flags_d
        self.sync2, self.sync1 = self.sync1, raw
        self.ncycle += 1
        if commit:
            self.err_commit()
        return self.outputs()

    # ---------- canonical cycle: one host transaction + one clock edge ----------
    READ_CMDS = (RD_RXF, RD_STATUS, RD_DBG, RD_GLB)
    PRE_CMDS = (RD_RXF, RD_STATUS, RD_DBG, RD_GLB, EXEC, STEP)   # applied before the edge

    def cycle(self, ui_in=0, uio_in=0, op=None, spi_abort=False):
        """One clock cycle with an optional host op (cmd, eng, addr, data) and an optional
        SPI abort pulse from the host port. Returns (outputs, read_data).
        This ordering is what the RTL implements."""
        rdata = None
        self.in_cycle = True
        if op is not None and op[0] == WR_GLB and op[2] & 15 in (G_FLAGS_SET, G_FLAGS_CLR):
            self.host_flag_op = (op[2] & 15, op[3] & 0xFF)       # applied before the engines
        if op is not None and op[0] in self.PRE_CMDS:
            rdata = self.host(*op)
        self.step(ui_in, uio_in, commit=False)
        if op is not None and op[0] not in self.PRE_CMDS:
            self.host(*op)                       # W1C of ERR happens here, before the events
        if spi_abort:
            self.err_event(ERR_SPI_ABORT)
        self.err_commit()
        self.in_cycle = False
        return self.outputs(), rdata

    # ---------- host interface (transaction level) ----------
    def host(self, cmd, eng=0, addr=0, data=0):
        """Transaction-level model of one 32-bit SPI frame. Returns read data directly.
        Outside cycle() its error events are applied at once."""
        r = self._host(cmd, eng, addr, data)
        if not self.in_cycle:
            self.err_commit()
        return r

    def _host(self, cmd, eng, addr, data):
        e = self.eng[eng] if eng < self.n else None
        bad = lambda: self.err_event(ERR_BAD_CMD)            # noqa: E731
        if cmd >= 12 or (cmd in ENGINE_CMDS and e is None):
            bad()                                      # invalid command / no such engine
            return 0
        if e is None and cmd not in (RD_STATUS, CTRL, WR_GLB, RD_GLB):
            return 0                                   # NOP
        if cmd == WR_IMEM:
            e.imem[addr & 31] = data & MASK16
        elif cmd == WR_CFG:
            a = addr & 15
            if a < N_CFG_REGS:
                e.regs[a] = data & (0x7FFF if a == 11 else MASK16)
            else:
                bad()                                  # 12..15
        elif cmd == WR_TXF:
            if len(e.txf) < FIFO_DEPTH:
                e.txf.append(data & MASK16)
            else:
                self.err_event(ERR_TXF_OVF, eng)
        elif cmd == RD_RXF:
            if not e.rxf:
                self.err_event(ERR_RXF_UDF, eng)
                return 0
            return e.rxf.popleft()
        elif cmd == RD_STATUS:
            # [3:0] TX FIFO full, [7:4] RX FIFO not empty, [11:8] IRQ, per engine; [12] ERR_ANY
            s = 0
            for i, en in enumerate(self.eng):
                s |= (len(en.txf) >= FIFO_DEPTH) << i
                s |= bool(en.rxf) << (4 + i)
                s |= en.irq << (8 + i)
            s |= self.err_any() << 12
            return s
        elif cmd == CTRL:
            for i, en in enumerate(self.eng):
                if (data >> (4 + i)) & 1:
                    en.restart()
                    if i < ERR_ENGINES:                # restart overrides the engine's drop
                        self.err_pending &= ~(1 << (ERR_PUSH_DROP + i))
                if i < ERR_ENGINES and (data >> (8 + i)) & 1:
                    self.release(i)                    # after the engines' drives: release wins
                en.enabled = bool((data >> i) & 1)
        elif cmd == EXEC:
            if e.enabled:
                bad()                                  # illegal while enabled (still executes)
            e.pending = ("exec", data & MASK16)      # runs in the next clock cycle
        elif cmd == STEP:
            if e.enabled:
                bad()
            e.pending = ("step", 0)
        elif cmd == RD_DBG:
            a = addr & 15
            if a >= 9:
                bad()
                return 0
            if a in (7, 8):                            # raw ownership (not ALLOW-masked)
                return self.raw_own(eng, oe=(a == 8))
            return [e.pc, e.x, e.y, e.osr, e.isr, e.crc_value(), self.flags_q][a]
        elif cmd == RD_GLB:
            a = addr & 15
            if a >= 10:
                bad()
                return 0
            return {G_FLAGS_SET: self.flags_q, G_FLAGS_CLR: self.flags_q, G_ERR: self.err_value(),
                    G_PIN_CONFLICT: self.pin_conflict,
                    G_TX_LEVEL: self.levels("tx"), G_RX_LEVEL: self.levels("rx")}.get(a, 0)
        elif cmd == WR_GLB:
            a = addr & 15
            if a >= 10 or a in G_READ_ONLY:
                bad()
            elif a in (G_FLAGS_SET, G_FLAGS_CLR):
                if not self.in_cycle:                  # inside cycle() it was applied pre-step
                    v = data & 0xFF
                    self.flags_q = (self.flags_q | v) if a == G_FLAGS_SET else (self.flags_q & ~v)
            elif a == G_ERR:
                self.err &= ~(data & ERR_W1C_MASK)     # events of this cycle are added after
            elif a == G_PIN_CONFLICT:
                self.pin_conflict &= ~(data & 0x7FFF)  # pre-edge conflicts are added after
            # TS_DIV, IRQ, IRQ_CFG: not implemented yet, writes ignored
        return 0

    # ---------- convenience (built on host commands only) ----------
    def configure(self, eng, **fields):
        regs = list(self.eng[eng].regs)
        for name, v in fields.items():
            r, lsb, w = CFG_FIELDS[name]
            regs[r] = (regs[r] & ~(((1 << w) - 1) << lsb)) | ((v & ((1 << w) - 1)) << lsb)
        for r, v in enumerate(regs):
            if v != self.eng[eng].regs[r]:
                self.host(WR_CFG, eng, r, v)

    def load(self, eng, prog, **fields):
        for i, w in enumerate(prog.words):
            self.host(WR_IMEM, eng, i, w)
        self.configure(eng, wrap_bottom=prog.wrap_bottom, wrap_top=prog.wrap_top,
                       side_count=prog.side_count, side_opt=prog.side_opt,
                       side_pindir=prog.side_pindir, **fields)

    def enable(self, mask, restart=0):
        self.host(CTRL, data=(restart << 4) | mask)
