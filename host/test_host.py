# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Host driver tests: protoemu.py + drivers.py on the cycle-accurate model, through the
same SPI frame protocol the real chip uses.  Run: python3 host/test_host.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "model"))

from protoemu import ProtoEmu, SimTransport, PIN, assemble_file  # noqa: E402
from drivers import UartTx, UartRx, SpiController, I2CController  # noqa: E402
from protocols import uart_wave, I2CTarget, i2c_wired_and, SPITarget  # noqa: E402
from asm import assemble  # noqa: E402

F_CLK = 30000000


def uart_decode(samples, period):
    out, i, n = [], 0, len(samples)
    while i < n and samples[i] == 0:          # line undriven before the program starts
        i += 1
    while True:
        while i < n and samples[i] == 1:
            i += 1
        mid = i + period // 2
        if i >= n or mid + period * 9 >= n:
            return out
        out.append(sum(samples[mid + period * (k + 1)] << k for k in range(8)))
        assert samples[mid + period * 9] == 1, "framing error"
        i = mid + period * 9


class Bench:
    """External world for SimTransport: UART sink on uo0, UART source on ui3,
    I2C target on uio0/uio1, SPI target on uo1/uo2/uo3 + ui4."""

    def __init__(self, uart_in=None, i2c=None, spi=None):
        self.tx_samples = []
        self.rx_wave = list(uart_in or [])
        self.i2c, self.spi = i2c, spi

    def __call__(self, chip):
        uo, uio_out, uio_oe = chip.outputs()
        self.tx_samples.append(uo & 1)
        pins_lo = 1 if not self.rx_wave else self.rx_wave.pop(0)      # ui3 (engine pin 0)
        uio_in = 0
        if self.i2c is not None:
            sda, scl, uio_in = i2c_wired_and(uio_out, uio_oe, self.i2c)
            self.i2c.step(sda, scl)
        if self.spi is not None:
            self.spi.step((uo >> 3) & 1, (uo >> 1) & 1, (uo >> 2) & 1)   # CS uo3, SCK uo1, MOSI uo2
            pins_lo |= self.spi.miso << 1                                # MISO ui4 (engine pin 1)
        return pins_lo, uio_in


def test_pin_names_and_divider():
    from protoemu import clock_divider
    assert PIN["ui3"] == 0 and PIN["uo0"] == 5 and PIN["uio7"] == 19
    assert clock_divider(30e6, 8 * 115200) == (32, 141)          # 32.55 -> 0.04 % error


def test_debug_exec_and_readback():
    emu = ProtoEmu(SimTransport())
    emu.exec_instr(0, assemble("set x, 21").words[0])
    emu.exec_instr(2, assemble("set y, 9").words[0])
    assert emu.debug(0, "x") == 21 and emu.debug(2, "y") == 9
    assert emu.status() == 0


def test_uart_tx_and_rx():
    baud = 1000000                                               # 30 clocks per bit
    bench = Bench()
    emu = ProtoEmu(SimTransport(device=bench))
    tx = UartTx(emu, 0, tx="uo0", baud=baud)
    rx = UartRx(emu, 1, rx="ui3", baud=baud)
    bench.rx_wave = uart_wave([0x48, 0x69, 0x21], F_CLK // baud)   # "Hi!" arrives on ui3
    tx.write(b"OK!")
    emu.wait(3000)
    assert uart_decode(bench.tx_samples, F_CLK // baud) == list(b"OK!")
    assert rx.read() == b"Hi!"


def test_spi_controller_all_modes():
    for mode in range(4):
        tgt = SPITarget(mode, [0xC2, 0x20, 0x16, 0x5A])
        emu = ProtoEmu(SimTransport(device=Bench(spi=tgt)))
        spi = SpiController(emu, 0, sck="uo1", mosi="uo2", miso="ui4", cs="uo3", mode=mode,
                            freq=2000000)
        assert spi.transfer([0x9F, 0, 0]) == bytes([0xC2, 0x20, 0x16]), mode
        assert spi.transfer([0x05]) == bytes([0x5A]), mode
        assert [t for t in tgt.transactions if t] == [[0x9F, 0, 0], [0x05]], mode


def test_i2c_controller_register_access():
    tgt = I2CTarget(addr=0x50, stretch=5)
    emu = ProtoEmu(SimTransport(device=Bench(i2c=tgt)))
    i2c = I2CController(emu, 0, sda="uio0", scl="uio1", freq=400000)
    assert i2c.write(0x50, [0x10, 0xDE, 0xAD])
    assert i2c.write_read(0x50, [0x10], 2) == bytes([0xDE, 0xAD])
    assert i2c.read(0x50, 1) == bytes([0xAD])      # target pointer stays on the NACKed byte
    assert i2c.write(0x51, [0x00]) is False                         # no device: NACK
    assert tgt.mem[0x10:0x12] == bytes([0xDE, 0xAD])


def test_three_drivers_at_once():
    baud = 1000000
    tgt = I2CTarget(addr=0x3C)
    spi_tgt = SPITarget(0, [0x11, 0x22])
    bench = Bench(i2c=tgt, spi=spi_tgt)
    emu = ProtoEmu(SimTransport(device=bench))
    uart = UartTx(emu, 0, tx="uo0", baud=baud)
    i2c = I2CController(emu, 1, freq=400000)
    spi = SpiController(emu, 2, sck="uo1", mosi="uo2", miso="ui4", cs="uo3", freq=2000000)
    uart.write(b"go")
    assert i2c.write(0x3C, [0x00, 0x42])
    assert spi.transfer([0xAB, 0xCD]) == bytes([0x11, 0x22])
    emu.wait(2000)
    assert uart_decode(bench.tx_samples, F_CLK // baud) == list(b"go")
    assert tgt.mem[0] == 0x42


def test_generic_load_any_program():
    """A protocol without a driver: load it with ProtoEmu.load() and use raw words."""
    bench = Bench()
    emu = ProtoEmu(SimTransport(device=bench))
    prog = assemble_file(os.path.join(HERE, "..", "programs", "uart_tx.asm"))
    emu.load(1, prog, clkdiv_int=4, out_base=PIN["uo0"], out_count=1, side_base=PIN["uo0"],
             out_shr=1)
    emu.start(1)
    emu.write(1, 0xA5)
    emu.wait(400)
    assert uart_decode(bench.tx_samples, 32) == [0xA5]


def test_examples_run():
    """Every example in examples/ runs and its decoded output matches what it sent."""
    import runpy
    import contextlib
    import io
    ex = os.path.join(HERE, "..", "examples")
    sys.path.insert(0, ex)
    expect = {"01_uart_hello.py": "b'Hello'", "05_logic_analyzer.py": "b'chip sees itself'"}
    for name, want in expect.items():
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            runpy.run_path(os.path.join(ex, name), run_name="__main__")
        assert want in buf.getvalue(), (name, buf.getvalue())


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("PASS ", name)
            except Exception as exc:  # noqa: BLE001
                fails += 1
                print("FAIL ", name, repr(exc))
    sys.exit(1 if fails else 0)
