# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Shared setup for the examples: path setup plus a small virtual board for the simulator.
On real hardware replace SimTransport with SpiTransport (see docs/user_guide.md)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host"))
sys.path.insert(0, os.path.join(HERE, "..", "model"))

from protocols import i2c_wired_and  # noqa: E402,F401

F_CLK = 30000000


def uart_decode(samples, period):
    out, i, n = [], 0, len(samples)
    while i < n and samples[i] == 0:
        i += 1
    while True:
        while i < n and samples[i] == 1:
            i += 1
        mid = i + period // 2
        if i >= n or mid + period * 9 >= n:
            return bytes(out)
        out.append(sum(samples[mid + period * (k + 1)] << k for k in range(8)))
        i = mid + period * 9


class Board:
    """Virtual devices wired to the chip pins: records uo[7:0] every clock, optional I2C
    device on uio0 (SDA) / uio1 (SCL) with pull-ups."""

    def __init__(self, i2c=None):
        self.uo = []
        self.i2c = i2c

    def __call__(self, chip):
        uo, uio_out, uio_oe = chip.outputs()
        self.uo.append(uo)
        uio_in = 0
        if self.i2c is not None:
            sda, scl, uio_in = i2c_wired_and(uio_out, uio_oe, self.i2c)
            self.i2c.step(sda, scl)
        return 0x1F, uio_in              # idle-high inputs on ui[7:3]

    def pin(self, bit):
        return [(v >> bit) & 1 for v in self.uo]
