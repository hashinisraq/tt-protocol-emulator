# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Send "Hello" on a UART at 115200 baud from engine 0 (TX on uo[0]).
Run: python3 examples/01_uart_hello.py"""
from _sim_bench import Board, F_CLK, uart_decode
from protoemu import ProtoEmu, SimTransport
from drivers import UartTx

board = Board()
emu = ProtoEmu(SimTransport(device=board))          # real chip: SpiTransport(...)
uart = UartTx(emu, eng=0, tx="uo0", baud=115200, f_clk=F_CLK)
uart.write(b"Hello")
emu.wait(30000)

print("uo[0] decoded as 115200 8N1:", uart_decode(board.pin(0), F_CLK // 115200))
