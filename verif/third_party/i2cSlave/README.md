# i2cSlave (third-party, OpenCores)

Unmodified copy of the OpenCores `i2cSlave` core by Steve Fielding (2008, LGPL-2.1,
see file headers). Used **only as a test device** in `verif/i2c_rtl/` to check the
I2C controller program against an independent RTL implementation. Not part of the chip.

Device address 0x3C (i2cSlave_define.v). Registers 0..3 writable, 4..7 read-only inputs.
I2C write: devAddr, regAddr, data... ; read returns data[regAddr], data[regAddr+1], ...
