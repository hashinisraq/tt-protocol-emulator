# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Three protocols at the same time, one per engine:
  engine 0: UART TX 1 Mbaud on uo[0]
  engine 1: I2C controller 400 kHz on uio[0]/uio[1]
  engine 2: SPI controller 2 MHz, mode 0 (SCK uo[1], MOSI uo[2], CS uo[3], MISO ui[3])
Run: python3 examples/03_three_protocols.py"""
from _sim_bench import Board, F_CLK, uart_decode
from protoemu import ProtoEmu, SimTransport
from drivers import UartTx, I2CController, SpiController
from protocols import I2CTarget

eeprom = I2CTarget(addr=0x50)
board = Board(i2c=eeprom)
emu = ProtoEmu(SimTransport(device=board))
uart = UartTx(emu, 0, tx="uo0", baud=1000000, f_clk=F_CLK)
i2c = I2CController(emu, 1, freq=400000, f_clk=F_CLK)
spi = SpiController(emu, 2, sck="uo1", mosi="uo2", miso="ui3", cs="uo3", freq=2000000,
                    f_clk=F_CLK)

uart.write(b"3 engines")
i2c.write(0x50, [0x00, 0xCA, 0xFE])
rx = spi.transfer([0x9F, 0x00, 0x00])      # MISO idles high on this board: reads 0xFF
emu.wait(4000)

print("UART  :", uart_decode(board.pin(0), F_CLK // 1000000))
print("I2C   : device memory 0x00..0x01 =", bytes(eeprom.mem[0:2]).hex())
print("SPI   : sent 9f 00 00, read", rx.hex())
