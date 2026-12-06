# Lockstep verification (RTL vs golden model)

`test_core.py` drives `src/pe_core.v` and `model/sim.py` with identical stimulus and
compares, every clock cycle: pins, FLAGS, host read data, and per engine
PC/X/Y/OSR/ISR/shift counts/delay/CRC/FIFO levels.

    make                                        # all tests (Icarus + cocotb)
    make TESTCASE=test_random_lockstep SEEDS=100 CYCLES=4000

Tests: UART TX (decoded), SPI mode 0 loopback, CRC-8/SMBUS, flags + host STEP/EXEC,
constrained-random (random programs, config, pins and host traffic on all 4 engines).
