![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Programmable Protocol Emulator ASIC

An open-source, general-purpose **protocol emulator** for the
[Jane Street protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
built on [Tiny Tapeout](https://tinytapeout.com) (IHP 130 nm CMOS5L, 8x4 tiles).

Instead of hardwired UART/SPI/I2C blocks, the chip contains small **programmable pin
engines**. Each protocol is a short program (2–23 instructions) loaded by a host over
SPI - so new protocols can be added **after fabrication**.

- **2 engines** running different protocols at the same time, cycle-exact timing (1 instruction per tick)
- 16-bit custom ISA: 8 opcodes (`JMP WAIT IN OUT PUSH/PULL MOV SET SYS`), side-set + delay
- Per-engine fractional clock divider, 4-deep TX/RX FIFOs, autopull/autopush
- Hardware **CRC unit** (configurable polynomial/width) and cross-engine flags
- Debug port: host can single-step, force-execute instructions and read PC/X/Y/OSR/ISR/CRC
- Host interface: SPI target (mode 0), 32-bit frames; every frame also returns status

Full specification: [docs/isa.md](docs/isa.md)

## Supported protocols

| Protocol | Program | Instr. | Verified against |
|---|---|---|---|
| UART TX 8N1 | [uart_tx.asm](programs/uart_tx.asm) | 4 | independent decoder (model, RTL lockstep, full chip over SPI) |
| UART RX 8N1 | [uart_rx.asm](programs/uart_rx.asm) | 10 | waveform generator, incl. framing-error recovery |
| UART 8E1/8O1 TX + RX | [uart_tx_parity.asm](programs/uart_tx_parity.asm), [uart_rx_parity.asm](programs/uart_rx_parity.asm) | 7 + 15 | decoder and generator incl. parity-error injection (parity from the CRC unit) |
| UART + RS-485 driver enable | [uart_tx_rs485.asm](programs/uart_tx_rs485.asm) | 12 | DE timing checked against the TX waveform |
| SPI controller mode 0, streaming | [spi_mode0.asm](programs/spi_mode0.asm) | 2 | loopback (model, lockstep, full chip) |
| SPI controller modes 0-3 + CS | [spi_mode{0..3}_cs.asm](programs/) | 12 | behavioral SPI target, all four modes |
| SPI target | [spi_target.asm](programs/spi_target.asm) | 14 | mode-0 controller model |
| I2C controller | [i2c_controller.asm](programs/i2c_controller.asm) | 23 | behavioral target with clock stretching **and** third-party RTL target (OpenCores `i2cSlave`) |
| SWD (ARM debug) | [bidir_shift.asm](programs/bidir_shift.asm) | 14 | SW-DP model: line reset, DPIDR read, CTRL/STAT power-up, AP access, parity |
| MDIO (Ethernet PHY) | [bidir_shift.asm](programs/bidir_shift.asm) | 14 | clause-22 PHY model: read/write, turnaround |
| JTAG | [jtag.asm](programs/jtag.asm) | 2 | IEEE 1149.1 TAP model (IDCODE read) |
| 1-Wire | [onewire.asm](programs/onewire.asm) | 27 | DS18B20-style device: reset/presence, READ ROM, Dallas CRC-8 checked by the CRC unit |
| PS/2 (device to host) | [ps2_rx.asm](programs/ps2_rx.asm) | 11 | keyboard waveform incl. parity-error injection (parity from the CRC unit) |
| NEC infrared TX | [ir_tx.asm](programs/ir_tx.asm) | 9 | 38 kHz carrier into an IR-receiver model, decoded by the capture program |
| Pulse capture / NEC RX | [pulse_capture.asm](programs/pulse_capture.asm) | 13 | NEC frame decode from captured mark/space lengths |
| Manchester TX + RX | [manchester_tx.asm](programs/manchester_tx.asm), [manchester_rx.asm](programs/manchester_rx.asm) | 6 + 6 | loopback plus an independent waveform decoder |
| WS2812 / NeoPixel | [ws2812.asm](programs/ws2812.asm) | 4 | pulse-width decoder (800 kHz, fractional divider) |
| CRC-8/16 streaming | [crc_stream.asm](programs/crc_stream.asm) | 4 | CRC-8/SMBUS check value |

Flexibility highlights:

- **One program, two protocols**: SWD and MDIO both run `bidir_shift.asm`; the host builds the frames.
- **Hardware reused for jobs it was not designed for**: the CRC unit in 1-bit mode is a
  running XOR, which checks PS/2 and UART parity and generates UART parity bits.
- JTAG, SWD, MDIO, 1-Wire, PS/2, IR and Manchester all run on hardware with no
  protocol-specific logic.

## Pinout

| Pin | Function |
|---|---|
| `ui[0]` / `ui[1]` / `ui[2]` | host SPI SCK / CS_N / MOSI |
| `uo[7]` | host SPI MISO |
| `ui[7:3]` | engine pins 0–4 (inputs) |
| `uo[6:0]` | engine pins 5–11 (outputs) |
| `uio[7:0]` | engine pins 12–19 (bidirectional, open-drain capable) |

## Repository layout

| Path | Contents |
|---|---|
| `src/` | RTL: `project.v` (top), `pe_host_spi.v`, `pe_core.v`, `pe_engine.v` |
| `programs/` | protocol programs (assembly) |
| `model/` | `asm.py` assembler, `sim.py` cycle-accurate golden model, `protocols.py` reference devices, model tests |
| `verif/` | lockstep RTL-vs-model testbench (cocotb), `i2c_rtl/` third-party RTL target test |
| `test/` | Tiny Tapeout full-chip tests over SPI (also run as gate-level tests) |
| `docs/` | `isa.md` specification, `info.md` datasheet page |

## Verification

The RTL is checked **cycle by cycle** against a Python golden model (`model/sim.py`):
every clock compares pins, flags, host read data and every engine register.

- **Directed lockstep tests**: every protocol above against an independent reference
  device (`model/protocols.py`), plus CRC, flags and host STEP/EXEC
- **Concurrency**: UART TX on engine 0 and I2C on engine 1 running simultaneously
  (lockstep, and full chip over SPI incl. gate level)
- **Constrained-random lockstep**: random programs, configs, pin activity and host
  traffic on all engines (100 seeds × 4,000 cycles, 0 mismatches)
- **Independent reference devices** in `model/protocols.py` (not derived from the model)
- **Third-party RTL**: I2C program vs OpenCores `i2cSlave`, loaded over host SPI
- **Full chip over SPI**, also run on the gate-level netlist in the GDS workflow
- Verilator `-Wall` lint clean; no inferred latches

Spec ambiguities found by lockstep testing (forced-exec timing, output sampling,
bit-count clamping) were fixed in both model and RTL and are documented in the spec.

## How to run

Requires Python 3.9+, Icarus Verilog and cocotb (Linux or WSL).

```bash
# golden model + assembler self-tests
cd model && python3 test_model.py

# RTL vs model lockstep (all tests, or a longer random run)
cd verif && make
make TESTCASE=test_random_lockstep SEEDS=100 CYCLES=4000

# full chip over host SPI
cd test && make

# I2C program vs third-party RTL target
cd verif/i2c_rtl && make

# assemble a program
python3 model/asm.py programs/uart_tx.asm
```

## Implementation results

Final Tiny Tapeout / LibreLane run: `gds`, `precheck` (10/10) and gate-level tests (4/4) pass.

| Item | Value |
|---|---|
| Process / area | IHP SG13CMOS5L, 8x4 tiles (about 1.0 mm²) |
| Engines | 2 (4 exceeded 8x4 placement density, see [docs/isa.md §11](docs/isa.md)) |
| Utilisation | 27.6 % (23,307 cells, 2,127 flip-flops) |
| Clock (sign-off) | 30 MHz, all corners (CLOCK_PERIOD 33.333 ns), hold met in all corners |
| Setup slack at 30 MHz | fast +21.0 ns, typical +17.2 ns, slow +7.7 ns |
| Fmax per corner | fast ~81 MHz, typical ~62 MHz, slow ~39 MHz |

![Layout](docs/layout.jpg)

## Credits

- Built with the [Tiny Tapeout](https://tinytapeout.com) IHP Verilog template and LibreLane flow.
- `verif/third_party/i2cSlave`: OpenCores I2C slave by Steve Fielding (LGPL-2.1), used
  only as a test device.
- Architecture inspired by RP2040 PIO and TI PRU (see the competition brief).

Author: Hashin Israq - Apache-2.0 (except third-party files, see their headers).
