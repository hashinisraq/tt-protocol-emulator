"""Self-tests for the assembler and golden model.

Run:  cd model && python3 -m pytest -q test_model.py     (or: python3 test_model.py)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import assemble, AsmError          # noqa: E402
from sim import Chip, WR_TXF, RD_RXF, RD_DBG, RD_STATUS  # noqa: E402
from protocols import (uart_wave, i2c_word, i2c_wired_and, I2CTarget,  # noqa: E402
                       spi_word, SPITarget, JTAGTap, jtag_words, jtag_read_idcode_seq,
                       ws2812_decode)

PROG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "programs")


def prog(name):
    with open(os.path.join(PROG_DIR, name)) as fh:
        return assemble(fh.read())


# ---------------- reference decoders (independent of the model) ----------------
def uart_decode(samples, period):
    out, i, n = [], 0, len(samples)
    while i < n and samples[i] == 0:          # wait for idle high
        i += 1
    while True:
        while i < n and samples[i] == 1:
            i += 1
        if i >= n:
            break
        mid = i + period // 2
        if mid + period * 9 >= n:
            break
        assert samples[mid] == 0, "glitch: start bit not low at mid-bit"
        b = 0
        for k in range(8):
            b |= samples[mid + period * (k + 1)] << k
        assert samples[mid + period * 9] == 1, "framing error: stop bit low"
        out.append(b)
        i = mid + period * 9
    return out


# ---------------- assembler ----------------
def test_encoding():
    p = assemble(".side_set 1\nout pins, 1 side 0 [1]\nin pins, 1 side 1 [1]")
    assert p.words == [0x6101, 0x5101]
    p = assemble("loop: jmp x--, loop [6]")
    assert p.words == [0x0640]
    p = assemble("out null, 16\nset pindirs, 3\nflag set 2\ncrc reset\nnop")
    assert p.words == [0x6060, 0xC083, 0xE002, 0xE040, 0xA042]


def test_asm_errors():
    for bad in ["set x, 40", "jmp nowhere", "out pins, 0", ".side_set 1\nset x, 1",
                ".side_set 1 opt\nset x, 1 [8]", "frobnicate"]:
        try:
            assemble(bad)
        except AsmError:
            continue
        raise AssertionError(f"expected AsmError for: {bad!r}")


# ---------------- protocols ----------------
def test_uart_tx():
    chip = Chip()
    TX = 5                                     # engine pin 5 = uo[0]
    DIV = 4                                    # tick every 4 clocks -> 32 clocks per bit
    chip.load(0, prog("uart_tx.asm"), clkdiv_int=DIV, out_base=TX, out_count=1,
              side_base=TX, out_shr=1)
    chip.enable(0b0001, restart=0b0001)
    data = [0x55, 0xA3, 0x00, 0xFF, 0x0F]
    pending, samples = list(data), []
    for _ in range(2500):
        if pending and len(chip.eng[0].txf) < 4:
            chip.host(WR_TXF, 0, 0, pending.pop(0))
        uo, _, _ = chip.step()
        samples.append(uo & 1)
    assert uart_decode(samples, DIV * 8) == data


def test_spi_mode0_loopback():
    chip = Chip()
    SCK, MOSI, MISO = 6, 7, 0                  # uo[1], uo[2], ui[3]
    chip.load(0, prog("spi_mode0.asm"), clkdiv_int=4, side_base=SCK, out_base=MOSI,
              out_count=1, in_base=MISO, autopull=1, autopush=1, pull_thresh=8,
              push_thresh=8, out_shr=0, in_shr=0)
    chip.enable(0b0001, restart=0b0001)
    data = [0xA5, 0x3C, 0xFF, 0x01, 0x80]
    pending, rx, uo, rising, last_sck = list(data), [], 0, 0, 0
    for _ in range(1500):
        if pending and len(chip.eng[0].txf) < 4:
            chip.host(WR_TXF, 0, 0, pending.pop(0) << 8)
        miso = (uo >> 2) & 1                   # loopback MOSI -> MISO
        uo, _, _ = chip.step(ui_in=miso << 3)
        sck = (uo >> 1) & 1
        rising += sck and not last_sck
        last_sck = sck
        while chip.eng[0].rxf:
            rx.append(chip.host(RD_RXF, 0) & 0xFF)
    assert rx == data
    assert rising == 8 * len(data)
    assert (uo >> 1) & 1 == 0                  # SCK idles low (mode 0)


def test_crc8_smbus():
    chip = Chip()
    chip.load(0, prog("crc_stream.asm"), out_shr=0, crc_poly=0x07, crc_init=0x00,
              crc_width=8, crc_snoop_in=0)
    chip.enable(0b0001, restart=0b0001)
    pending = list(b"123456789")
    for _ in range(200):
        if pending and len(chip.eng[0].txf) < 4:
            chip.host(WR_TXF, 0, 0, pending.pop(0) << 8)
        chip.step()
    assert not pending
    assert chip.host(RD_DBG, 0, 5) == 0xF4     # CRC-8/SMBUS check value


def test_flags_between_engines():
    chip = Chip()
    chip.load(1, assemble("wait 1 flag 3\nset x, 21\nidle: jmp idle"))
    chip.load(0, assemble("set y, 0\nwait 1 gpio 31 [3]\nflag set 3\nidle: jmp idle"))
    # engine 0 must not reach 'flag set' yet: gpio 31 -> pin 11 (uo[6]) is low
    chip.enable(0b0011, restart=0b0011)
    for _ in range(20):
        chip.step()
    assert chip.host(RD_DBG, 1, 1) == 0        # engine 1 still waiting
    chip.load(0, assemble("flag set 3\nidle: jmp idle"))
    chip.enable(0b0011, restart=0b0001)
    for _ in range(10):
        chip.step()
    assert chip.host(RD_DBG, 1, 1) == 21       # engine 1 released
    assert chip.host(RD_DBG, 0, 6) & 0x08 == 0  # WAIT 1 auto-cleared the flag


def test_clock_divider_fractional():
    chip = Chip()
    chip.load(0, assemble("loop: jmp x--, loop"), clkdiv_int=2, clkdiv_frac=128)  # 2.5
    chip.enable(0b0001, restart=0b0001)
    for _ in range(1000):
        chip.step()
    assert (0 - chip.host(RD_DBG, 0, 1)) & 0xFFFF == 400   # 1000 / 2.5 ticks


def test_uart_rx():
    chip = Chip()
    DIV = 4
    chip.load(0, prog("uart_rx.asm"), clkdiv_int=DIV, in_base=0, jmp_pin=0, in_shr=1)
    chip.enable(0b0001, restart=0b0001)
    data = [0x55, 0xA3, 0x00, 0xFF, 0x81]
    rx = []
    for lvl in uart_wave(data, DIV * 8):
        chip.step(ui_in=lvl << 3)                  # RX = engine pin 0 = ui[3]
        while chip.eng[0].rxf:
            rx.append(chip.host(RD_RXF, 0) & 0xFF)
    assert rx == data, rx
    assert chip.host(RD_STATUS) & 0x100 == 0       # no framing error


def test_uart_rx_framing_error():
    chip = Chip()
    DIV = 4
    chip.load(0, prog("uart_rx.asm"), clkdiv_int=DIV, in_base=0, jmp_pin=0, in_shr=1)
    chip.enable(0b0001, restart=0b0001)
    rx = []
    for lvl in uart_wave([0x11, 0x22, 0x33], DIV * 8, gap=DIV * 8 * 3, bad_stop={1}):
        chip.step(ui_in=lvl << 3)
        while chip.eng[0].rxf:
            rx.append(chip.host(RD_RXF, 0) & 0xFF)
    assert rx == [0x11, 0x33], rx                  # bad frame dropped, next one recovered
    assert chip.host(RD_STATUS) & 0x100            # IRQ flags the framing error


I2C_CFG = dict(clkdiv_int=2, set_base=12, set_count=2, out_base=12, out_count=1,
               in_base=12, side_base=13, out_shr=0, in_shr=0)


def i2c_run(chip, tgt, words, max_cycles=20000):
    """Run the I2C controller on engine 0 against tgt; returns RX words."""
    pending, rx, settle = list(words), [], None
    for _ in range(max_cycles):
        _, uio_out, uio_oe = chip.outputs()
        sda, scl, uio_in = i2c_wired_and(uio_out, uio_oe, tgt)
        tgt.step(sda, scl)
        if pending and len(chip.eng[0].txf) < 4:
            chip.host(WR_TXF, 0, 0, pending.pop(0))
        chip.step(uio_in=uio_in)
        while chip.eng[0].rxf:
            rx.append(chip.host(RD_RXF, 0) & 0x1FF)
        if settle is None and not pending and len(rx) == len(words):
            settle = 300                           # let STOP finish on the bus
        if settle is not None:
            settle -= 1
            if settle == 0:
                break
    return rx


def test_i2c_write_then_read():
    for stretch in (0, 25):
        chip = Chip()
        chip.load(0, prog("i2c_controller.asm"), **I2C_CFG)
        chip.enable(0b0001, restart=0b0001)
        tgt = I2CTarget(addr=0x50, stretch=stretch)
        A = 0x50 << 1
        # write 0xAB, 0xCD to registers 0x10, 0x11
        rx = i2c_run(chip, tgt, [i2c_word(A, start=True), i2c_word(0x10), i2c_word(0xAB),
                                 i2c_word(0xCD, stop=True)])
        assert [w & 1 for w in rx] == [0, 0, 0, 0], f"missing ACK: {rx}"
        assert tgt.mem[0x10:0x12] == bytes([0xAB, 0xCD])
        # set pointer, repeated START, read two bytes (ACK then NACK + STOP)
        rx = i2c_run(chip, tgt, [i2c_word(A, start=True), i2c_word(0x10),
                                 i2c_word(A | 1, start=True), i2c_word(0xFF, ack_bit=0),
                                 i2c_word(0xFF, ack_bit=1, stop=True)])
        assert [w & 1 for w in rx[:3]] == [0, 0, 0]
        assert [(w >> 1) & 0xFF for w in rx[3:]] == [0xAB, 0xCD], [hex(w) for w in rx]
        assert tgt.log.count(("start", None)) == 3 and tgt.log.count(("stop", None)) == 2


def test_i2c_wrong_address_nack():
    chip = Chip()
    chip.load(0, prog("i2c_controller.asm"), **I2C_CFG)
    chip.enable(0b0001, restart=0b0001)
    tgt = I2CTarget(addr=0x50)
    rx = i2c_run(chip, tgt, [i2c_word(0x42 << 1, start=True, stop=True)])
    assert rx[0] & 1 == 1                          # NACK: nobody pulled SDA in the 9th bit


SPI_CFG = dict(clkdiv_int=4, side_base=6, out_base=7, out_count=1, in_base=0,
               set_base=8, set_count=1, out_shr=0, in_shr=0)


def test_spi_modes_with_cs():
    for mode in range(4):
        chip = Chip()
        chip.load(0, prog(f"spi_mode{mode}_cs.asm"), **SPI_CFG)
        chip.enable(0b0001, restart=0b0001)
        replies = [0xAA, 0xC2, 0x28, 0x55, 0x66]
        tgt = SPITarget(mode, replies)
        words = [spi_word(0x9F), spi_word(0x00), spi_word(0x00, last=True),
                 spi_word(0x03), spi_word(0x10, last=True)]
        pending, rx = list(words), []
        for _ in range(3000):
            uo, _, _ = chip.outputs()
            tgt.step((uo >> 3) & 1, (uo >> 1) & 1, (uo >> 2) & 1)   # CS, SCK, MOSI
            if pending and len(chip.eng[0].txf) < 4:
                chip.host(WR_TXF, 0, 0, pending.pop(0))
            chip.step(ui_in=tgt.miso << 3)
            while chip.eng[0].rxf:
                rx.append(chip.host(RD_RXF, 0) & 0xFF)
        sck_idle = (chip.outputs()[0] >> 1) & 1
        assert sck_idle == mode >> 1, f"mode {mode}: SCK idles at {sck_idle}"
        assert (chip.outputs()[0] >> 3) & 1 == 1, f"mode {mode}: CS not released"
        txs = [t for t in tgt.transactions if t]
        assert txs == [[0x9F, 0x00, 0x00], [0x03, 0x10]], f"mode {mode}: target got {txs}"
        assert rx == [0xAA, 0xC2, 0x28, 0x55, 0x66], f"mode {mode}: rx {[hex(v) for v in rx]}"


JTAG_CFG = dict(clkdiv_int=2, side_base=6, out_base=7, out_count=2, in_base=0,
                out_shr=1, in_shr=1, autopull=1, autopush=1, pull_thresh=16, push_thresh=16)


def test_jtag_idcode():
    chip = Chip()
    chip.load(0, prog("jtag.asm"), **JTAG_CFG)
    chip.enable(0b0001, restart=0b0001)
    tap = JTAGTap(idcode=0x1BA01477)
    seq, first = jtag_read_idcode_seq()
    words, nclk = jtag_words(seq)
    pending, rx = list(words), []
    for _ in range(nclk * 10 + 200):
        uo, _, _ = chip.outputs()
        tap.step((uo >> 1) & 1, (uo >> 3) & 1, (uo >> 2) & 1)        # TCK, TMS, TDI
        if pending and len(chip.eng[0].txf) < 4:
            chip.host(WR_TXF, 0, 0, pending.pop(0))
        chip.step(ui_in=tap.tdo << 3)
        while chip.eng[0].rxf:
            rx.append(chip.host(RD_RXF, 0))
    tdo = [(w >> k) & 1 for w in rx for k in range(16)]
    idcode = sum(b << k for k, b in enumerate(tdo[first:first + 32]))
    assert idcode == 0x1BA01477, f"IDCODE {idcode:#010x}"
    assert tap.state == "RTI"


def test_ws2812():
    chip = Chip()
    chip.load(0, prog("ws2812.asm"), clkdiv_int=7, clkdiv_frac=128, side_base=6,
              out_shr=0, autopull=1, pull_thresh=8)               # 60 MHz / 7.5 = 8 MHz ticks
    chip.enable(0b0001, restart=0b0001)
    grb = [0xFF, 0x00, 0x80, 0x01, 0x7E, 0xA5]                     # two LEDs
    pending, samples = list(grb), []
    for _ in range(len(grb) * 8 * 75 + 400):
        if pending and len(chip.eng[0].txf) < 4:
            chip.host(WR_TXF, 0, 0, pending.pop(0) << 8)
        uo, _, _ = chip.step()
        samples.append((uo >> 1) & 1)
    assert ws2812_decode(samples, 7.5) == grb
    assert samples[-300:] == [0] * 300                             # line low = latch


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except Exception as ex:                       # noqa: BLE001
                failed += 1
                print(f"FAIL  {name}: {ex!r}")
    sys.exit(1 if failed else 0)
