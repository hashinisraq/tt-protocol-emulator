"""Self-tests for the assembler and golden model.

Run:  cd model && python3 -m pytest -q test_model.py     (or: python3 test_model.py)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import assemble, AsmError          # noqa: E402
from sim import Chip, WR_TXF, RD_RXF, RD_DBG  # noqa: E402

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
