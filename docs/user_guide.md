# User guide

How to use the protocol emulator chip from a host: in the simulator today, on the Tiny
Tapeout demo board once the chip is back. The ISA and every register are specified in
[isa.md](isa.md); this guide is the practical path.

## 1. The idea in one paragraph

The chip has 3 identical engines. Each engine runs a small program (up to 32 instructions)
that toggles and samples pins with cycle-exact timing. A protocol is a program plus a few
config values (clock divider, which pins). The host loads programs over SPI, then streams
data words through each engine's TX FIFO and reads results from its RX FIFO. Engines run
independently, so up to 3 protocols run at the same time, and any engine can be reloaded
with a different protocol at any time.

## 2. Pins

| Chip pin | Use |
|---|---|
| `ui[0]`, `ui[1]`, `ui[2]` | host SPI SCK, CS_N, MOSI |
| `uo[7]` | host SPI MISO |
| `ui[3..7]` | engine pins 0..4, inputs (`"ui3"` .. `"ui7"` in the driver) |
| `uo[0..6]` | engine pins 5..11, outputs (`"uo0"` .. `"uo6"`) |
| `uio[0..7]` | engine pins 12..19, bidirectional and open-drain capable (`"uio0"` .. `"uio7"`) |

Open-drain buses (I2C, 1-Wire, SWD, MDIO) must use `uio` pins and need external pull-ups.
Give each running engine its own pins: if two engines drive the same pin, the higher
engine number wins.

## 3. Quick start in the simulator (no hardware)

```bash
python3 examples/01_uart_hello.py       # UART TX at 115200
python3 examples/02_i2c_registers.py    # I2C register write/read, clock stretching device
python3 examples/03_three_protocols.py  # UART + I2C + SPI at the same time
python3 examples/04_new_protocol.py     # a protocol written from scratch in 7 instructions
python3 host/test_host.py               # driver self-tests
```

The examples use `SimTransport`, which puts the cycle-accurate model (`model/sim.py`)
behind the same 32-bit SPI frame protocol as the silicon, with virtual devices on the pins.

## 4. On the demo board (RP2350, MicroPython)

1. On a PC, assemble all programs into one module:
   `python3 host/export_programs.py > programs_bin.py`
2. Copy `host/protoemu.py`, `host/drivers.py` and `programs_bin.py` to the RP2350.
3. Select the project, set the clock (30 MHz is signed off in every corner), reset it.
4. Open a SPI link on the RP2350 GPIOs wired to `ui[0..2]` / `uo[7]` (mode 0, MSB first,
   SCK 2.5 MHz at a 30 MHz chip clock, CS_N low at least 6 chip clocks before the first SCK
   edge and held at least 3 clocks after the last one; full table in
   [isa.md section 9](isa.md); `machine.SoftSPI` works on any GPIOs):

```python
import machine
from protoemu import ProtoEmu, SpiTransport
from drivers import UartTx, I2CController
from programs_bin import PROGRAMS

spi = machine.SoftSPI(baudrate=1_000_000, polarity=0, phase=0,
                      sck=machine.Pin(SCK_GPIO), mosi=machine.Pin(MOSI_GPIO),
                      miso=machine.Pin(MISO_GPIO))
cs = machine.Pin(CS_GPIO, machine.Pin.OUT, value=1)

def xfer(b):
    r = bytearray(4)
    cs(0); spi.write_readinto(b, r); cs(1)
    return r

emu = ProtoEmu(SpiTransport(xfer, f_clk=30_000_000))
uart = UartTx(emu, 0, tx="uo0", baud=115200, programs=PROGRAMS)
uart.write(b"hello from silicon\n")
```

`SCK_GPIO` and the others are the RP2350 GPIO numbers that the demo board routes to the
project's `ui[0]`, `ui[2]`, `uo[7]` and `ui[1]`; take them from the Tiny Tapeout demo
board documentation. The design loses its state when it is deselected, so load the
programs again after switching projects.

## 5. Host API (`host/protoemu.py`)

| Call | What it does |
|---|---|
| `ProtoEmu(transport, n_engines=3)` | open the chip (`SimTransport()` or `SpiTransport(xfer)`) |
| `load(eng, program, **cfg)` | stop the engine, write the program and all config registers |
| `configure(eng, **cfg)` | change config fields of a loaded engine |
| `start(eng)` / `stop(eng)` | enable (with restart) / disable one engine |
| `write(eng, word)`, `write_all(eng, words)` | push TX words, waiting while the FIFO is full |
| `read(eng)`, `read_all(eng)`, `read_n(eng, n)` | pop RX words |
| `status()`, `rx_ready(eng)`, `irq(eng)` | FIFO and IRQ status |
| `debug(eng, "pc" / "x" / "y" / "osr" / "isr" / "crc" / "flags")` | read engine state |
| `debug(eng, "own" / "own_oe")` | raw pin ownership: value of pins 5..19 / OE of pins 12..19 (isa.md §9.4) |
| `configure(eng, allow=mask)` | pins 5..19 the engine may own (bit k = pin 5+k, default all) |
| `release(eng)` | the engine gives up all its pins (they fall back to lower engines, 0 or high-Z) |
| `exec_instr(eng, instr)`, `step(eng)` | run one instruction / single-step (bring-up) |
| `wait(clocks)` | let the chip run (sleeps on hardware) |
| `PIN["uo0"]`, `pin("uio3")` | engine pin number of a chip pin |
| `clock_divider(f_clk, tick_hz)` | `(clkdiv_int, clkdiv_frac)` for a tick rate |

Config field names are the keys of `CFG_FIELDS` (`out_base`, `in_base`, `set_base`,
`side_base`, `jmp_pin`, `out_shr`, `autopull`, `crc_poly`, `linecode`, `stuff_n`, ...),
described in isa.md §7. The line coder (NRZ / NRZI / Manchester, bit stuffing) is described
in isa.md §8.1; `usb_ls_tx_lc.asm`, `hdlc_tx.asm` and `can_rx_lc.asm` show how to use it.

## 6. Ready-made drivers (`host/drivers.py`)

| Driver | Program | Typical call |
|---|---|---|
| `UartTx(emu, eng, tx, baud)` | uart_tx | `.write(b"...")` |
| `UartRx(emu, eng, rx, baud)` | uart_rx | `.read()`; framing errors set `irq(eng)` |
| `SpiController(emu, eng, sck, mosi, miso, cs, mode, freq)` | spi_mode{0..3}_cs | `.transfer([..])` |
| `I2CController(emu, eng, sda, scl, freq)` | i2c_controller | `.write(addr, data)`, `.read(addr, n)`, `.write_read(addr, reg, n)` |

Every other protocol in `programs/` is used through `load()` plus its TX/RX word format,
which is documented in the header comment of each `.asm` file (for example `can_tx.asm`,
`i2c_target.asm`, `onewire.asm`). The tests in `model/test_model.py` show a working
configuration for each one.

## 7. Adding a protocol that does not exist yet

1. Draw the waveform and decide the tick rate (the shortest time step you need).
2. Write the program with the instructions in isa.md §4: `set` / `out` / side-set drive
   pins, `in` / `wait` / `jmp pin` sample them, `[n]` delays add exact ticks.
3. Decide the FIFO word format (what the host sends and gets back).
4. Assemble and load it: `emu.load(eng, assemble(src), clkdiv_int=..., out_base=..., ...)`.
5. Check it in the simulator first: a virtual device on the pins, as in
   `examples/04_new_protocol.py` (a PWM generator nobody planned for: 7 instructions).

Count ticks per path through the program: every instruction is 1 tick plus its delay, so
bit timing is exact and can be checked by hand.

## 8. Limits

- 32 instructions per engine, 4-word TX and RX FIFOs, 16-bit data path.
- Signed-off clock: 30 MHz (all corners). Engine tick = f_clk / divider.
- Host SPI link: SCK 2.5 MHz at 30 MHz (timing table in [isa.md section 9](isa.md)). Fast
  protocols on several engines share it.
- No direct engine-to-engine data path; engines coordinate through 8 shared flags, and
  bridging (for example UART to SPI) goes through the host.
- Protocol-specific limits (CAN, USB, 10 Mbit Ethernet) are listed in isa.md §10.10.
