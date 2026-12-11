# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Host driver for the protocol emulator chip (tt_um_hashinisraq_protoemu).

Talks to the chip through its host SPI port (mode 0, 32-bit frames, see docs/isa.md §9).
The same API runs on:
  - SimTransport: the cycle-accurate Python model (model/sim.py), no hardware needed
  - SpiTransport: real silicon, given any function that exchanges 4 bytes over SPI
    (MicroPython machine.SPI on the demo board's RP2350, spidev on Linux, ...)

Kept MicroPython-compatible: no dataclasses, no typing, standard library only.
"""

NOP, WR_IMEM, WR_CFG, WR_TXF, RD_RXF, RD_STATUS, CTRL, EXEC, STEP, RD_DBG = range(10)

# Config register fields: name -> (register, lsb, width). Mirrors docs/isa.md §7.
CFG_FIELDS = {
    "clkdiv_int": (0, 0, 16), "clkdiv_frac": (1, 0, 8),
    "out_base": (2, 0, 5), "out_count": (2, 5, 5), "in_base": (2, 10, 5),
    "set_base": (3, 0, 5), "set_count": (3, 5, 3), "side_base": (3, 8, 5),
    "side_count": (3, 13, 2), "side_opt": (3, 15, 1),
    "jmp_pin": (4, 0, 5), "out_shr": (4, 5, 1), "in_shr": (4, 6, 1),
    "autopull": (4, 7, 1), "autopush": (4, 8, 1), "side_pindir": (4, 9, 1),
    "pull_thresh": (5, 0, 5), "push_thresh": (5, 5, 5),
    "wrap_bottom": (6, 0, 5), "wrap_top": (6, 5, 5),
    "crc_poly": (7, 0, 16), "crc_init": (8, 0, 16),
    "crc_width": (9, 0, 5), "crc_reflect": (9, 5, 1), "crc_snoop_in": (9, 6, 1),
    "linecode": (10, 0, 2), "stuff_n": (10, 2, 4), "stuff_any": (10, 6, 1), "lc_diff": (10, 7, 1),
    "allow": (11, 0, 15),
}
N_CFG_REGS = 12
ALLOW_ALL = 0x7FFF                         # cfg 11 reset value: may drive every pin 5..19
IMEM_WORDS = 32
FIFO_DEPTH = 4

# Engine pin numbers (what OUT_BASE, IN_BASE, ... take) for each chip pin.
PIN = {}
for _i in range(5):
    PIN["ui%d" % (_i + 3)] = _i            # ui[3..7]   -> engine pins 0..4 (inputs)
for _i in range(7):
    PIN["uo%d" % _i] = _i + 5              # uo[0..6]   -> engine pins 5..11 (outputs)
for _i in range(8):
    PIN["uio%d" % _i] = _i + 12            # uio[0..7]  -> engine pins 12..19 (bidirectional)

DBG = {"pc": 0, "x": 1, "y": 2, "osr": 3, "isr": 4, "crc": 5, "flags": 6,
       "own": 7, "own_oe": 8}               # raw pin ownership (pins 5..19 / OE of 12..19)


def default_regs():
    r = [0] * N_CFG_REGS
    r[11] = ALLOW_ALL
    return r


def pin(p):
    """Engine pin number from a chip pin name ('uo0', 'uio3', ...) or a number."""
    return PIN[p] if isinstance(p, str) else int(p)


def clock_divider(f_clk, tick_hz):
    """(clkdiv_int, clkdiv_frac) for a tick rate: divider = f_clk / tick_hz, 8-bit fraction."""
    div = int(round(f_clk * 256.0 / tick_hz))
    if div < 256:
        raise ValueError("tick rate %.0f Hz is above f_clk" % tick_hz)
    if div >= 65536 * 256:
        raise ValueError("tick rate %.0f Hz is too slow" % tick_hz)
    return div >> 8, div & 0xFF


def frame(cmd, eng=0, addr=0, data=0):
    return ((cmd & 0xF) << 28) | ((eng & 0xF) << 24) | ((addr & 0xFF) << 16) | (data & 0xFFFF)


class ProtoEmuError(Exception):
    pass


class ProtoEmu:
    """High-level host API. All engine numbers are 0..n_engines-1."""

    def __init__(self, transport, n_engines=3):
        self.t = transport
        self.n = n_engines
        self.status_word = 0
        self.regs = [default_regs() for _ in range(n_engines)]
        self.enabled = 0

    # ---------------- raw frames ----------------
    def xfer(self, cmd, eng=0, addr=0, data=0):
        """Send one frame. Returns the response: [31:16] read data of the previous frame,
        [15:0] status snapshot."""
        resp = self.t.xfer32(frame(cmd, eng, addr, data))
        self.status_word = resp & 0xFFFF
        return resp

    def _read(self, cmd, eng=0, addr=0):
        self.xfer(cmd, eng, addr)
        return self.xfer(NOP) >> 16

    def status(self):
        """Status: [3:0] TX FIFO full, [7:4] RX FIFO not empty, [11:8] IRQ (per engine)."""
        self.xfer(NOP)
        return self.status_word

    def tx_full(self, eng):
        return bool(self.status_word >> eng & 1)

    def rx_ready(self, eng, refresh=True):
        if refresh:
            self.status()
        return bool(self.status_word >> (4 + eng) & 1)

    def irq(self, eng, refresh=True):
        if refresh:
            self.status()
        return bool(self.status_word >> (8 + eng) & 1)

    # ---------------- program and config ----------------
    def configure(self, eng, **fields):
        """Set config fields (names from CFG_FIELDS) and write all registers."""
        regs = self.regs[eng]
        for name, v in fields.items():
            if name not in CFG_FIELDS:
                raise ProtoEmuError("unknown config field %r" % name)
            r, lsb, w = CFG_FIELDS[name]
            m = ((1 << w) - 1) << lsb
            regs[r] = (regs[r] & ~m) | ((int(v) << lsb) & m)
        for r in range(N_CFG_REGS):
            self.xfer(WR_CFG, eng, r, regs[r])

    def load(self, eng, program, **fields):
        """Load an assembled program and its config into an engine (engine stopped first).
        program: object or dict with words, wrap_bottom, wrap_top, side_count, side_opt,
        side_pindir (what model/asm.py assemble() returns). Unset fields reset to 0,
        clkdiv_int defaults to 1, allow to every pin (0x7FFF)."""
        g = program.get if isinstance(program, dict) else (lambda k, d=0: getattr(program, k, d))
        words = list(g("words"))
        if len(words) > IMEM_WORDS:
            raise ProtoEmuError("program has %d instructions (max %d)" % (len(words), IMEM_WORDS))
        self.stop(eng)
        for i, w in enumerate(words):
            self.xfer(WR_IMEM, eng, i, w)
        self.regs[eng] = default_regs()
        cfg = {"clkdiv_int": 1, "wrap_bottom": g("wrap_bottom", 0),
               "wrap_top": g("wrap_top", len(words) - 1), "side_count": g("side_count", 0),
               "side_opt": int(g("side_opt", 0)), "side_pindir": int(g("side_pindir", 0))}
        cfg.update(fields)
        self.configure(eng, **cfg)

    def set_enabled(self, mask, restart=0, release=0):
        """One CTRL write: enable mask, restart mask, release mask (engines 0..2: clears the
        engine's pin ownership and stored pin values; wins over its drives that cycle)."""
        self.enabled = mask & ((1 << self.n) - 1)
        self.xfer(CTRL, 0, 0, ((release & 0x7) << 8) | ((restart & 0xF) << 4) | self.enabled)

    def release(self, eng):
        """Give up every pin engine eng owns (its pins fall back to lower engines / 0 / high-Z)."""
        self.set_enabled(self.enabled, release=1 << eng)

    def start(self, eng, restart=True):
        """Enable an engine (restart: PC to wrap_bottom, FIFOs and registers cleared)."""
        self.set_enabled(self.enabled | (1 << eng), (1 << eng) if restart else 0)

    def stop(self, eng):
        self.set_enabled(self.enabled & ~(1 << eng))

    # ---------------- FIFOs ----------------
    def write(self, eng, word, timeout=100000):
        """Push one word into the TX FIFO, waiting while it is full."""
        self.status()
        n = 0
        while self.tx_full(eng):
            n += 1
            if n > timeout:
                raise ProtoEmuError("engine %d TX FIFO stays full" % eng)
            self.t.idle(64)
            self.status()
        self.xfer(WR_TXF, eng, 0, word)

    def write_all(self, eng, words):
        for w in words:
            self.write(eng, w)

    def read(self, eng):
        """Pop one RX word, or None if the RX FIFO is empty."""
        if not self.rx_ready(eng):
            return None
        return self._read(RD_RXF, eng)

    def read_all(self, eng):
        out = []
        while True:
            w = self.read(eng)
            if w is None:
                return out
            out.append(w)

    def read_n(self, eng, n, timeout=100000):
        """Wait for exactly n RX words."""
        out, idle = [], 0
        while len(out) < n:
            w = self.read(eng)
            if w is None:
                idle += 1
                if idle > timeout:
                    raise ProtoEmuError("engine %d: got %d of %d RX words" % (eng, len(out), n))
                self.t.idle(64)
            else:
                out.append(w)
        return out

    # ---------------- debug ----------------
    def exec_instr(self, eng, instr):
        """Execute one 16-bit instruction on an engine (debug / bring-up)."""
        self.xfer(EXEC, eng, 0, instr)

    def step(self, eng):
        self.xfer(STEP, eng)

    def debug(self, eng, what):
        """Read pc, x, y, osr, isr, crc (CRC value), flags, own or own_oe."""
        return self._read(RD_DBG, eng, DBG[what])

    def crc(self, eng):
        return self.debug(eng, "crc")

    def wait(self, clocks):
        """Let the chip run for a number of clock cycles (sleeps on hardware)."""
        self.t.idle(clocks)


# ------------------------------------------------------------------ transports
class SpiTransport:
    """Real chip. spi_xfer(bytes4) -> bytes4 does one CS-framed, mode-0, MSB-first
    exchange (SCK timing in docs/isa.md section 9: 2.5 MHz at a 30 MHz chip clock, CS_N
    setup >= 6 and hold >= 3 chip clocks). Example (MicroPython on the RP2350):

        spi = machine.SPI(0, baudrate=1_000_000, polarity=0, phase=0)
        cs = machine.Pin(CS_PIN, machine.Pin.OUT, value=1)
        def xfer(b):
            r = bytearray(4); cs(0); spi.write_readinto(b, r); cs(1); return r
        emu = ProtoEmu(SpiTransport(xfer, f_clk=30_000_000))
    """

    def __init__(self, spi_xfer, f_clk=30000000, sleep_us=None):
        self.spi_xfer, self.f_clk = spi_xfer, f_clk
        if sleep_us is None:
            try:
                import time
                sleep_us = getattr(time, "sleep_us", None) or (lambda us: time.sleep(us / 1e6))
            except ImportError:
                sleep_us = lambda us: None  # noqa: E731
        self.sleep_us = sleep_us

    def xfer32(self, word):
        r = self.spi_xfer(bytes([(word >> 24) & 0xFF, (word >> 16) & 0xFF,
                                 (word >> 8) & 0xFF, word & 0xFF]))
        return (r[0] << 24) | (r[1] << 16) | (r[2] << 8) | r[3]

    def idle(self, clocks):
        us = clocks * 1000000 // self.f_clk
        if us:
            self.sleep_us(us)


class SimTransport:
    """The cycle-accurate model (model/sim.py) behind the host SPI interface.

    clocks_per_frame: chip clocks that pass per SPI frame (default 340: 32 bits at SCK =
    3 MHz on a 30 MHz clock plus CS gaps; at the recommended 2.5 MHz SCK it is about 400).
    device(chip) is called every clock and returns
    (pins_lo, uio_in): pins_lo = engine input pins 0..4 (ui[3..7]), uio_in = uio[7:0].
    It can read the chip outputs with chip.outputs() -> (uo, uio_out, uio_oe).
    """

    def __init__(self, n_engines=3, clocks_per_frame=340, device=None, model_dir=None):
        import os
        import sys
        here = os.path.dirname(os.path.abspath(__file__))
        sys.path.insert(0, model_dir or os.path.join(here, "..", "model"))
        import sim
        self.sim = sim
        self.chip = sim.Chip(n_engines)
        self.cpf = clocks_per_frame
        self.device = device
        self.pending = 0
        self.clock = 0

    def idle(self, clocks):
        for _ in range(clocks):
            pins_lo, uio_in = self.device(self.chip) if self.device else (0, 0)
            self.chip.step(ui_in=(pins_lo & 0x1F) << 3, uio_in=uio_in)
            self.clock += 1

    def xfer32(self, word):
        cmd, eng = (word >> 28) & 0xF, (word >> 24) & 0xF
        addr, data = (word >> 16) & 0xFF, word & 0xFFFF
        self.idle(self.cpf)                      # the frame shifting in
        resp = (self.pending << 16) | self.chip.host(self.sim.RD_STATUS)
        rd = 0
        if cmd != NOP and (eng < self.chip.n or cmd == CTRL):
            rd = self.chip.host(cmd, eng, addr, data) or 0
        self.pending = rd & 0xFFFF if cmd in (RD_RXF, RD_STATUS, RD_DBG) else 0
        return resp


def assemble_file(path, model_dir=None):
    """Assemble a .asm file with model/asm.py (PC only)."""
    import os
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, model_dir or os.path.join(here, "..", "model"))
    from asm import assemble
    with open(path) as fh:
        return assemble(fh.read())
