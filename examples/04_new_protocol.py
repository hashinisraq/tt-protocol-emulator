# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""A protocol the chip was never designed for, written in 9 lines: a PWM / pulse
generator (servo, LED dimming, IR test signals). Each TX word is one period:
[7:0] high time - 2, [15:8] low time - 5, in ticks (loop overhead). Nothing in the RTL knows about it.
Run: python3 examples/04_new_protocol.py"""
from _sim_bench import Board, F_CLK
from protoemu import ProtoEmu, SimTransport, PIN, clock_divider
from asm import assemble

PWM = assemble("""
.wrap_target
    pull  block
    out   x, 8          ; high ticks - 2
    out   y, 8          ; low ticks - 5
    set   pins, 1
high:
    jmp   x--, high
    set   pins, 0
low:
    jmp   y--, low
.wrap
""")

board = Board()
emu = ProtoEmu(SimTransport(device=board))
div, frac = clock_divider(F_CLK, 10000000)           # 10 MHz tick
emu.load(0, PWM, clkdiv_int=div, clkdiv_frac=frac, set_base=PIN["uo4"], set_count=1,
         out_shr=1)
emu.start(0)
for high, low in ((20, 80), (50, 50), (90, 10)):     # 25 %, 50 %, 90 % duty
    emu.write(0, ((low - 5) << 8) | (high - 2))
emu.wait(3000)

wave = board.pin(4)
runs, cur, n = [], wave[0], 0
for v in wave:
    if v == cur:
        n += 1
    else:
        runs.append((cur, n))
        cur, n = v, 1
highs = [n // 3 for v, n in runs if v == 1]            # 3 clocks per 10 MHz tick
print("PWM program: %d instructions" % len(PWM.words))
print("high times on uo[4] (ticks): %s, requested [20, 50, 90]" % highs[:3])
