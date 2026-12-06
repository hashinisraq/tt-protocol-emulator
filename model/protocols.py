"""Reference devices for protocol tests (independent of the engine model).

Used by model/test_model.py (golden model) and verif/test_core.py (RTL lockstep).
"""


# ------------------------------------------------------------------ UART
def uart_wave(data, period, idle=64, gap=None, bad_stop=()):
    """Per-clock line levels for 8N1 frames, LSB first.
    bad_stop: indices of frames whose stop bit is driven low (framing error)."""
    gap = period * 2 if gap is None else gap
    w = [1] * idle
    for i, b in enumerate(data):
        bits = [0] + [(b >> k) & 1 for k in range(8)] + [0 if i in bad_stop else 1]
        for bit in bits:
            w += [bit] * period
        w += [1] * gap
    return w + [1] * (period * 4)


# ------------------------------------------------------------------ I2C
def i2c_word(byte, start=False, stop=False, ack_bit=1):
    """TX FIFO word for programs/i2c_controller.asm."""
    return (int(start) << 15) | (int(stop) << 14) | ((byte & 0xFF) << 6) | ((ack_bit & 1) << 5)


def i2c_wired_and(uio_out, uio_oe, target):
    """Open-drain bus (pull-ups) on uio[0]=SDA, uio[1]=SCL. Returns (sda, scl, uio_in)."""
    ctrl_sda = (uio_oe & 1) and not (uio_out & 1)
    ctrl_scl = (uio_oe & 2) and not (uio_out & 2)
    sda = 0 if (ctrl_sda or target.sda_low) else 1
    scl = 0 if (ctrl_scl or target.scl_low) else 1
    other = uio_out & uio_oe & 0xFC              # push-pull pins read back their value
    return sda, scl, other | sda | (scl << 1)


class I2CTarget:
    """Behavioral I2C target: 7-bit address, 256-byte register file with auto-increment.
    First written byte after the address sets the register pointer.
    stretch: clocks to hold SCL low after each ACK the target drives."""

    def __init__(self, addr=0x50, stretch=0):
        self.addr, self.stretch = addr, stretch
        self.mem = bytearray(256)
        self.ptr = 0
        self.sda_low = False
        self.scl_hold = 0
        self.state = "idle"
        self.bitcnt = self.byte = 0
        self.first = True
        self.tx = 0
        self.prev_sda = self.prev_scl = 1
        self.log = []                            # ("start"|"stop"|"byte", value)

    @property
    def scl_low(self):
        return self.scl_hold > 0

    def step(self, sda, scl):
        """Call once per clock with the current bus levels."""
        if self.scl_hold:
            self.scl_hold -= 1
        rise = scl and not self.prev_scl
        fall = self.prev_scl and not scl
        if self.prev_scl and scl and self.prev_sda != sda:
            if not sda:                          # START / repeated START
                self.log.append(("start", None))
                self.state, self.bitcnt, self.byte, self.sda_low = "addr", 0, 0, False
            else:                                # STOP
                self.log.append(("stop", None))
                self.state, self.sda_low = "idle", False
        elif rise:
            if self.state in ("addr", "wdata"):
                if self.bitcnt < 8:
                    self.byte = (self.byte << 1) | sda
                self.bitcnt += 1
            elif self.state == "rdata":
                if self.bitcnt == 8:
                    self.nack = sda
                self.bitcnt += 1
        elif fall:
            self._on_fall()
        self.prev_sda, self.prev_scl = sda, scl

    def _on_fall(self):
        if self.state in ("addr", "wdata"):
            if self.bitcnt == 8:                     # ACK phase
                if self.state == "addr" and (self.byte >> 1) != self.addr:
                    self.state = "ignore"
                    return
                self.sda_low = True
                self.scl_hold = self.stretch
            elif self.bitcnt == 9:                   # ACK done: act on the byte
                self.sda_low = False
                b = self.byte
                self.log.append(("byte", b))
                if self.state == "addr":
                    if b & 1:
                        self.state, self.tx = "rdata", self.mem[self.ptr]
                        self.bitcnt = 0
                        self.sda_low = not (self.tx >> 7) & 1
                        return
                    self.state, self.first = "wdata", True
                elif self.first:
                    self.ptr, self.first = b, False
                else:
                    self.mem[self.ptr] = b
                    self.ptr = (self.ptr + 1) & 0xFF
                self.bitcnt, self.byte = 0, 0
        elif self.state == "rdata":
            if self.bitcnt < 8:                      # next data bit
                self.sda_low = not (self.tx >> (7 - self.bitcnt)) & 1
            elif self.bitcnt == 8:                   # release for controller ACK
                self.sda_low = False
            else:                                    # after ACK/NACK
                if self.nack:
                    self.state, self.sda_low = "ignore", False
                else:
                    self.ptr = (self.ptr + 1) & 0xFF
                    self.tx, self.bitcnt = self.mem[self.ptr], 0
                    self.sda_low = not (self.tx >> 7) & 1


# ------------------------------------------------------------------ SPI (any mode)
def spi_word(byte, last=False):
    """TX word for programs/spi_modeN_cs.asm."""
    return ((byte & 0xFF) << 8) | int(last)


class SPITarget:
    """Behavioral SPI target, modes 0-3, MSB first. Replies with `replies` bytes in order;
    records received bytes per CS-low transaction."""

    def __init__(self, mode, replies):
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.replies = list(replies)
        self.miso = 0
        self.transactions = []          # list of lists of received bytes
        # The CS pin is low from chip reset until the program's first `set pins, 1`;
        # a real device sees that as its power-up state, not a falling edge.
        self.prev_cs, self.prev_sck = 0, self.cpol
        self.bits = self.rx = self.tx = 0
        self.ready = False              # next reply byte already loaded

    def _next_tx(self):
        self.tx = self.replies.pop(0) if self.replies else 0
        self.ready = True

    def step(self, cs, sck, mosi):
        if self.prev_cs and not cs:                 # CS falls: new transaction
            self.transactions.append([])
            self.bits, self.rx = 0, 0
            if not self.ready:
                self._next_tx()
            if self.cpha == 0:
                self.miso = (self.tx >> 7) & 1
        elif not cs and sck != self.prev_sck:
            leading = (sck != self.cpol)
            if leading == (self.cpha == 0):         # sample edge
                self.ready = False                  # current reply byte is in use
                self.rx = ((self.rx << 1) | mosi) & 0xFF
                self.bits += 1
                if self.bits == 8:
                    self.transactions[-1].append(self.rx)
                    self.bits, self.rx = 0, 0
                    self._next_tx()
            else:                                   # launch edge
                if self.cpha == 0:                  # trailing edge: next bit
                    self.miso = (self.tx >> (7 - self.bits)) & 1
                else:                               # leading edge: current bit
                    self.miso = (self.tx >> (7 - self.bits)) & 1
        self.prev_cs, self.prev_sck = cs, sck


# ------------------------------------------------------------------ JTAG
TAP_NEXT = {  # state: (next if TMS=0, next if TMS=1)
    "TLR": ("RTI", "TLR"), "RTI": ("RTI", "SELDR"),
    "SELDR": ("CAPDR", "SELIR"), "CAPDR": ("SHDR", "EX1DR"), "SHDR": ("SHDR", "EX1DR"),
    "EX1DR": ("PAUSEDR", "UPDR"), "PAUSEDR": ("PAUSEDR", "EX2DR"), "EX2DR": ("SHDR", "UPDR"),
    "UPDR": ("RTI", "SELDR"),
    "SELIR": ("CAPIR", "TLR"), "CAPIR": ("SHIR", "EX1IR"), "SHIR": ("SHIR", "EX1IR"),
    "EX1IR": ("PAUSEIR", "UPIR"), "PAUSEIR": ("PAUSEIR", "EX2IR"), "EX2IR": ("SHIR", "UPIR"),
    "UPIR": ("RTI", "SELDR"),
}


class JTAGTap:
    """IEEE 1149.1 TAP with a 4-bit IR: IDCODE (0b1110, selected at reset) and BYPASS (0b1111)."""

    def __init__(self, idcode=0x1BA01477):
        self.idcode = idcode
        self.state = "TLR"
        self.ir, self.ir_sr, self.dr_sr, self.dr_len = 0b1110, 0, 0, 32
        self.tdo = 1
        self.prev_tck = 0
        self.states_seen = []

    def step(self, tck, tms, tdi):
        if tck and not self.prev_tck:                       # rising edge: sample
            s = self.state
            if s == "CAPDR":
                if self.ir == 0b1110:
                    self.dr_sr, self.dr_len = self.idcode, 32
                else:
                    self.dr_sr, self.dr_len = 0, 1
            elif s == "SHDR":
                self.dr_sr = (self.dr_sr >> 1) | (tdi << (self.dr_len - 1))
            elif s == "CAPIR":
                self.ir_sr = 0b0001
            elif s == "SHIR":
                self.ir_sr = (self.ir_sr >> 1) | (tdi << 3)
            elif s == "UPIR":
                pass
            self.state = TAP_NEXT[s][tms]
            if self.state == "TLR":
                self.ir = 0b1110
            if s == "EX1IR" and self.state == "UPIR" or s == "EX2IR" and self.state == "UPIR":
                self.ir = self.ir_sr
            self.states_seen.append(self.state)
        elif not tck and self.prev_tck:                     # falling edge: drive TDO
            if self.state == "SHDR":
                self.tdo = self.dr_sr & 1
            elif self.state == "SHIR":
                self.tdo = self.ir_sr & 1
            else:
                self.tdo = 1
        self.prev_tck = tck


def jtag_words(tms_tdi):
    """Pack [(tms, tdi), ...] into TX words for programs/jtag.asm (8 TCK cycles per word)."""
    seq = list(tms_tdi)
    while len(seq) % 16:                                   # pad to whole RX words (RTI idle)
        seq.append((0, 0))
    words = []
    for i in range(0, len(seq), 8):
        w = 0
        for k, (tms, tdi) in enumerate(seq[i:i + 8]):
            w |= (tdi & 1) << (2 * k) | (tms & 1) << (2 * k + 1)
        words.append(w)
    return words, len(seq)


def jtag_read_idcode_seq():
    """TLR -> RTI -> Shift-DR, shift 32 bits, -> RTI. Returns (seq, first TDO index)."""
    seq = [(1, 0)] * 5 + [(0, 0), (1, 0), (0, 0), (0, 0)]   # TLR, RTI, SELDR, CAPDR, SHDR
    first = len(seq)
    seq += [(0, 0)] * 31 + [(1, 0)]                          # 32 shifts, last -> EX1DR
    seq += [(1, 0), (0, 0)]                                  # UPDR, RTI
    return seq, first


# ------------------------------------------------------------------ WS2812
def ws2812_decode(samples, tick):
    """Decode a WS2812 data line sampled once per clock; tick = clocks per 1/8 MHz tick.
    '1' = 7 ticks high, '0' = 2 ticks high. Returns bytes (MSB first)."""
    bits, i, n = [], 0, len(samples)
    while i < n:
        if samples[i] == 1:
            j = i
            while j < n and samples[j] == 1:
                j += 1
            high = (j - i) / tick
            assert 1.5 <= high <= 2.5 or 6.5 <= high <= 7.5, f"bad high pulse {high} ticks"
            bits.append(1 if high > 4.5 else 0)
            i = j
        else:
            i += 1
    return [sum(b << (7 - k) for k, b in enumerate(bits[p:p + 8])) for p in range(0, len(bits) - 7, 8)]
