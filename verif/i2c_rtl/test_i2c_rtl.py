"""I2C controller program (loaded over host SPI) vs third-party RTL I2C target.

The chip is configured exactly as on the demo board: the host bit-bangs SPI frames to
load programs/i2c_controller.asm into engine 0, then streams I2C byte words.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "test"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "model"))
from test import Host, prog, NOP, WR_TXF, RD_RXF, CTRL   # noqa: E402
from protocols import i2c_word                         # noqa: E402

ADDR = 0x3C


async def run_words(h, words):
    """Stream I2C words to engine 0 and collect one RX word per byte (flow-controlled)."""
    pending, rx = list(words), []
    for _ in range(400):
        status = (await h.frame(NOP)) & 0xFFFF
        if status & (1 << 4):                          # engine 0 RX FIFO not empty
            rx.append(await h.read(RD_RXF, 0) & 0x1FF)
        elif pending and not status & 1:               # engine 0 TX FIFO not full
            await h.frame(WR_TXF, 0, 0, pending.pop(0))
        if len(rx) == len(words):
            return rx
    raise AssertionError(f"timeout: got {len(rx)} of {len(words)} bytes")


@cocotb.test()
async def test_i2c_vs_rtl_target(dut):
    h = Host(dut)
    await h.start()
    # SCL low/high = 9 ticks; CLKDIV 8 -> 72 clocks, well above the target's 20-clock
    # debounce + delay (its define file assumes a 48 MHz clock).
    await h.load(0, prog("i2c_controller.asm"), clkdiv_int=8, set_base=12, set_count=2,
                 out_base=12, out_count=1, in_base=12, side_base=13)
    await h.frame(CTRL, 0, 0, 0x0011)
    A = ADDR << 1

    # write reg1..3 = 0xA5, 0x5A, 0xC3 (the target's registers have no reset)
    rx = await run_words(h, [i2c_word(A, start=True), i2c_word(0x01), i2c_word(0xA5),
                             i2c_word(0x5A), i2c_word(0xC3, stop=True)])
    assert [w & 1 for w in rx] == [0] * 5, f"write not ACKed: {[hex(w) for w in rx]}"
    await ClockCycles(dut.clk, 500)
    regs = [int(dut.reg1.value), int(dut.reg2.value), int(dut.reg3.value)]
    assert regs == [0xA5, 0x5A, 0xC3], f"target regs {[hex(r) for r in regs]}"

    # read regs 1..4 (reg4 = 0x12 input) with repeated START
    rx = await run_words(h, [i2c_word(A, start=True), i2c_word(0x01),
                             i2c_word(A | 1, start=True),
                             i2c_word(0xFF, ack_bit=0), i2c_word(0xFF, ack_bit=0),
                             i2c_word(0xFF, ack_bit=0), i2c_word(0xFF, ack_bit=1, stop=True)])
    assert [w & 1 for w in rx[:3]] == [0, 0, 0], f"address/pointer not ACKed: {rx}"
    data = [(w >> 1) & 0xFF for w in rx[3:]]
    assert data == [0xA5, 0x5A, 0xC3, 0x12], f"read {[hex(v) for v in data]}"

    # wrong address: NACK
    rx = await run_words(h, [i2c_word(0x42 << 1, start=True, stop=True)])
    assert rx[0] & 1 == 1, "wrong address must be NACKed"
    dut._log.info("I2C program vs RTL target: write, repeated-START read, NACK all ok")
