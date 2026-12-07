# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""The chip as its own logic analyzer: engine 0 sends a UART string on uo[0], engine 1
samples uo[0] (internally, no wire) after a falling-edge trigger, and the host decodes the
captured samples back into text.
Run: python3 examples/05_logic_analyzer.py"""
import os

from _sim_bench import Board, F_CLK, HERE
from protoemu import ProtoEmu, SimTransport, assemble_file, pin, NOP, WR_TXF, RD_RXF
from drivers import UartTx

SAMPLE_DIV = 64                      # one sample every 64 clocks (469 kS/s at 30 MHz)
BAUD = F_CLK // (SAMPLE_DIV * 8)     # 58593 baud: 8 samples per bit

board = Board()
emu = ProtoEmu(SimTransport(device=board))
la = assemble_file(os.path.join(HERE, "..", "programs", "logic_analyzer.asm"))
emu.load(1, la, in_base=pin("uo0"), autopush=1, push_thresh=16, in_shr=1, clkdiv_int=SAMPLE_DIV)
emu.start(1)

uart = UartTx(emu, 0, tx="uo0", baud=BAUD, f_clk=F_CLK)
msg = b"chip sees itself"
# One host loop serves both engines with raw frames. Every frame returns the status (and
# the data of a read issued in the frame before), so a read costs 2 frames, not 3. A status
# word shows the chip before the command of the same frame, so after any command one NOP
# frame follows to get a fresh status. A blocking uart.write() is not used: it would stop
# the analyzer reads while the UART TX FIFO is full and the capture would get gaps.
words, todo, tail = [], list(msg), 5 * 5 + 4      # after the last write: 4 queued bytes + 1
last = NOP
while todo or tail:
    resp = emu.xfer(NOP)
    if last == RD_RXF:
        words.append(resp >> 16)
        tail -= 0 if todo else 1
    st = resp & 0xFFFF
    if todo and not st & 1:                       # bit 0: engine 0 TX FIFO full
        last = WR_TXF
        emu.xfer(WR_TXF, 0, 0, todo.pop(0))
    elif st >> 5 & 1:                             # bit 5: engine 1 RX FIFO not empty
        last = RD_RXF
        emu.xfer(RD_RXF, 1)
    else:
        last = NOP
samples = [(w >> k) & 1 for w in words for k in range(16)]
emu.stop(1)

# decode: samples start at the start bit of the first byte (trigger = falling edge)
out, i = [], 0
while i + 8 * 10 <= len(samples):
    while i < len(samples) and samples[i] == 1:      # find the next start bit
        i += 1
    if i + 8 * 10 > len(samples):
        break
    out.append(sum(samples[i + 4 + 8 * (k + 1)] << k for k in range(8)))
    i += 8 * 10 - 2
print("captured %d samples in %d RX words" % (len(samples), len(words)))
print("decoded from the capture:", bytes(out))
print("trace start:", "".join("_‾"[s] for s in samples[:96]))
