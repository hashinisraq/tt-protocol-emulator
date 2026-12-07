# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
"""Write and read back registers of an I2C device at 400 kHz (SDA uio[0], SCL uio[1]).
The simulated device (model/protocols.py I2CTarget) stretches SCL like slow sensors do.
Run: python3 examples/02_i2c_registers.py"""
from _sim_bench import Board, F_CLK
from protoemu import ProtoEmu, SimTransport
from drivers import I2CController
from protocols import I2CTarget

sensor = I2CTarget(addr=0x48, stretch=20)
emu = ProtoEmu(SimTransport(device=Board(i2c=sensor)))
i2c = I2CController(emu, eng=0, sda="uio0", scl="uio1", freq=400000, f_clk=F_CLK)

print("write regs 0x20..0x22:", "ACK" if i2c.write(0x48, [0x20, 0x11, 0x22, 0x33]) else "NACK")
print("read back            :", i2c.write_read(0x48, [0x20], 3).hex())
print("probe 0x49           :", "ACK" if i2c.write(0x49, []) else "NACK (no device)")
