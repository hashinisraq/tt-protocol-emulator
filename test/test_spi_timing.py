# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""SPI host-port timing sweep (M2 G5), full chip through the real SPI pins.

    cd test && make COCOTB_TEST_MODULES=test_spi_timing             # RTL
    SPI_GRID=1 make COCOTB_TEST_MODULES=test_spi_timing               # plus the H/L grid table

The host drives SCK / CS_N / MOSI with times in picoseconds, not in chip clocks, starts every
frame at a random phase of the 30 MHz clock and adds a random non-negative extra (0..0.3 T) to
every timed interval, so the edges land anywhere relative to the clock. Each check writes a
random 16-bit word through the TX FIFO, moves it to OSR with EXEC "pull noblock", reads it
back with RD_DBG 3 and the next frame's MISO, and finally reads ERR (must be 0: no SPI abort,
no bad command).

Bounds under test (docs/isa.md section 9, T = chip clock period). In simulation every wire
delay is zero, so T_IO = t_su = t_dcd = 0 and the bounds reduce to their clock terms:
SCK high >= 3T, SCK low >= 4T, CS setup >= 6T, CS hold >= 3T, CS high >= 4T. This checks the
clock terms (synchronizer and MISO-update latency) of the inequalities; it does not measure
T_IO, which is a physical delay (see docs/g5_spi_timing.md).
"""
import os
import random

import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "model"))
from asm import assemble          # noqa: E402

T = 33334                                   # ps, as the other full-chip tests
NOP, WR_TXF, EXEC, RD_DBG, RD_GLB = 0, 3, 7, 9, 11
PULL_NOBLOCK = assemble("pull noblock").words[0]
BOUNDS = dict(high=3.0, low=4.0, setup=6.0, hold=3.0, gap=4.0)   # in T


class TimedHost:
    def __init__(self, dut, rng, jitter=0.3):
        self.dut, self.rng, self.jitter = dut, rng, jitter
        self.sck = self.mosi = 0
        self.cs_n = 1

    def _apply(self):
        self.dut.ui_in.value = (self.mosi << 2) | (self.cs_n << 1) | self.sck

    async def wait(self, t_units):
        ps = int(t_units * T + self.rng.random() * self.jitter * T)
        await Timer(max(ps, 1), "ps")

    async def start(self, clock=True):
        d = self.dut
        if clock:
            cocotb.start_soon(Clock(d.clk, T, "ps").start())
        d.ena.value = 1
        d.uio_in.value = 0
        self._apply()
        d.rst_n.value = 0
        await ClockCycles(d.clk, 10)
        d.rst_n.value = 1
        await ClockCycles(d.clk, 5)

    async def frame(self, b, cmd, eng=0, addr=0, data=0):
        """One 32-bit frame with timing b (dict in units of T). Returns the MISO word."""
        word = (cmd << 28) | (eng << 24) | (addr << 16) | (data & 0xFFFF)
        await Timer(1 + int(self.rng.random() * T), "ps")      # random phase
        self.cs_n = 0
        self._apply()
        await self.wait(b["setup"])
        rx = 0
        for i in range(31, -1, -1):
            self.sck, self.mosi = 0, (word >> i) & 1             # MOSI changes with SCK fall
            self._apply()
            await self.wait(b["low"])
            rx = (rx << 1) | ((int(self.dut.uo_out.value) >> 7) & 1)   # sample just before rise
            self.sck = 1
            self._apply()
            await self.wait(b["high"])
        self.sck = 0
        self._apply()
        await self.wait(max(b["hold"] - b["high"], 0))           # hold counts from the last rise
        self.cs_n = 1
        self._apply()
        await self.wait(b["gap"])
        return rx


async def run_words(h, b, n):
    """n write / read-back checks with timing b. Returns the number of failed checks."""
    bad = 0
    for _ in range(n):
        w = h.rng.getrandbits(16)
        await h.frame(b, WR_TXF, 0, 0, w)
        await h.frame(b, EXEC, 0, 0, PULL_NOBLOCK)
        await h.frame(b, RD_DBG, 0, 3)
        got = (await h.frame(b, NOP)) >> 16
        bad += got != w
    await h.frame(b, RD_GLB, 0, 4)
    err = (await h.frame(b, NOP)) >> 16
    return bad + (err != 0), err


@cocotb.test()
async def test_spi_at_bounds(dut):
    """Every SCK / CS interval at its bound plus a random 0..0.3 T, random clock phase:
    all words read back exactly, ERR stays 0."""
    n = int(os.environ.get("SPI_WORDS", "40"))
    h = TimedHost(dut, random.Random(int(os.environ.get("SPI_SEED", "7"))))
    await h.start()
    bad, err = await run_words(h, BOUNDS, n)
    assert bad == 0, f"{bad} of {n} checks failed at the bounds, ERR={err:#06x}"
    dut._log.info(f"SPI at bounds {BOUNDS} (+0..0.3 T, random phase): {n} words ok, ERR=0")


@cocotb.test()
async def test_spi_below_bounds_detected(dut):
    """Sensitivity: the same check fails when SCK low is 2T (bound 4T) or SCK high is 0.8T
    (bound 3T; shorter than a clock, so the synchronizer can miss the pulse), so the at-bounds
    test is able to see a timing violation. The bounds are sufficient, not tight: the grid
    (SPI_GRID=1) shows the observed edge of failure, below the documented clock terms."""
    n = int(os.environ.get("SPI_WORDS_BELOW", "12"))
    h = TimedHost(dut, random.Random(11))
    await h.start()
    for name, b in (("low 2T", dict(BOUNDS, low=2.0)), ("high 0.8T", dict(BOUNDS, high=0.8))):
        h.jitter = 0.0
        bad, err = await run_words(h, b, n)
        assert bad > 0, f"below-bound timing ({name}) went unnoticed"
        dut._log.info(f"SPI below bounds ({name}): {bad} of {n + 1} checks failed, as expected")
        await h.start(clock=False)                               # reset after the corrupted run


@cocotb.test(skip=os.environ.get("SPI_GRID") != "1")
async def test_spi_grid(dut):
    """Table of failed checks over SCK high x low (other bounds fixed, no extra jitter)."""
    n = int(os.environ.get("SPI_GRID_WORDS", "6"))
    rows, first = [], True
    for hi in (1.5, 2.0, 2.5, 3.0):
        for lo in (2.0, 2.5, 3.0, 3.5, 4.0):
            h = TimedHost(dut, random.Random(int(hi * 100 + lo * 10)), jitter=0.0)
            await h.start(clock=first)
            first = False
            bad, err = await run_words(h, dict(BOUNDS, high=hi, low=lo), n)
            rows.append((hi, lo, bad, n + 1))
            dut._log.info(f"grid high={hi}T low={lo}T: {bad} of {n + 1} checks failed")
    with open(os.environ.get("SPI_GRID_OUT", "spi_grid.txt"), "w") as f:
        for r in rows:
            f.write("high=%.1fT low=%.1fT failed=%d/%d\n" % r)
