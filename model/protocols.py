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
