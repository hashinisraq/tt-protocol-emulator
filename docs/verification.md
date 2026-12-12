# Verification

How the chip was checked, layer by layer. Each layer catches a kind of mistake the layer
before it cannot. Every number here comes from a script in this repository; the command to
reproduce it is given in each section and collected in §10.

## 1. Summary

| Layer | Question it answers | Result |
|---|---|---|
| Golden model | Does a program do what the spec says, against an independent device model? | 46 protocol and feature tests |
| RTL lockstep | Does the RTL do exactly what the model does, every clock? | 31 directed tests, 0 mismatches |
| Constrained random | ... also on random programs, configs, pins and host traffic? | 100 seeds x 4,000 cycles, plus global-register and pin-ownership random runs (8 seeds x 3,000 cycles each), 0 mismatches |
| Full chip over SPI | Does it work through the real host port, also as a gate netlist? | 6 tests, RTL and gate level |
| Host driver | Does the host library drive the chip correctly? | 8 tests on the model behind the SPI frame protocol |
| Third-party RTL | Does the I2C program talk to RTL nobody on the project wrote? | OpenCores `i2cSlave`, passes (local check) |
| Formal proofs | Do key properties hold for every input, not only tested ones? | 3 block proofs plus the illegal-EXEC variants, unbounded (k-induction); unbounded equivalence with the approved Step 1 core (spec 6.1); structural host-bus check |
| Code coverage | How much of the RTL do the tests reach? | line 99-100 %, branch 97-100 %, toggle 90-95 % (§6) |
| Mutation testing | If a bug is inserted on purpose, does a test notice? | baseline: 180 of 194 valid mutants killed (92.8 %); the 14 survivors have no visible effect. Not yet re-run on Step 1 / 3a logic |
| Independent decoding | Does an outside decoder agree with the waveforms? | sigrok: 23 of 25 cases, 2 decoder limits |
| Physical sign-off | Does the layout meet timing and the shuttle rules? | Step 1: gds, precheck, DRC, LVS, antenna pass, gate-level 5/5 (README, ppa_plan.md) |

## 2. Golden model and reference devices

`model/sim.py` is a cycle-accurate model of the chip written from `docs/isa.md`, not from the
RTL. `model/protocols.py` holds reference devices written from the protocol standards: UART
decoder and generator, I2C target with clock stretching, SPI target (modes 0-3), JTAG TAP,
SW-DP, MDIO PHY, PS/2 keyboard, 1-Wire device, NEC receiver, USB low-speed receiver, CAN
node with arbitration, HDLC decoder, Manchester decoder, WS2812 decoder.
`model/test_model.py` runs each protocol program on the model against its device.

## 3. RTL lockstep and constrained random

`verif/test_core.py` (cocotb, Icarus) runs the RTL of `pe_core` and the model side by side
and compares, every clock: all output pins and enables, the shared flags, every host read,
and each engine's PC, X, Y, OSR, ISR, shift counters, delay, FIFO levels and CRC.

- 26 directed tests: every protocol program, multi-engine concurrency, the line coder,
  FIFO edge cases (blocking and non-blocking PUSH / PULL at full and empty FIFOs).
- Every clock the lockstep also compares PIN_CONFLICT and each engine's raw pin state (value
  and OE ownership, stored values), so raw ownership is checked independently of what the
  ALLOW mask lets through to the pins.
- Pin ownership (Step 3a): `test_pin_scenarios` replays every scenario of
  `model/test_pin_ownership.py` (where the spec is asserted on the model) op for op against
  the RTL; `test_random_pins` adds random ALLOW writes, releases, PIN_CONFLICT / ERR W1C and
  raw ownership reads on top of random programs.
- `test_random_lockstep`: random 16-bit instruction words, random config registers, random
  pin levels and random host traffic (including commands to engines that do not exist).
  Odd seeds generate mostly line-coder instructions. 100 seeds x 4,000 cycles: 0 mismatches.

## 4. Full chip, gate level, host driver, third-party RTL

- `test/test.py`: the whole chip through the SPI host port (readback, UART, SPI loopback,
  three protocols on three engines at once). The Tiny Tapeout `gl_test` job runs the same
  tests on the post-layout netlist.
- `verif/gl_sdf/`: the same tests on the routed netlist with post-route SDF delays at the
  three sign-off corners (fast, typ, slow) and a glitch monitor on all 24 output bits (no
  pulse narrower than one clock; self-tested with an injected 1 ns pulse). Pin-handover tests
  pass at all corners with 0 glitches. Provenance, method and the Icarus-related input
  transformations: [g4_sdf_glitch.md](g4_sdf_glitch.md).
- `test/test_spi_timing.py`: SPI host-port timing at the derived bounds (SCK high 3T, low 4T,
  CS setup 6T, hold 3T, high 4T), random clock phase and jitter, plus below-bound
  sensitivity. The on-die share of T_IO from post-route data is 0.71 / 1.11 / 1.75 ns (fast /
  typ / slow). Physical T_IO is not measured yet: [g5_spi_timing.md](g5_spi_timing.md).
- `host/test_host.py`: the host library (`host/protoemu.py`, `host/drivers.py`) against the
  model behind the same 32-bit frame protocol as the silicon.
- `verif/i2c_rtl/`: the I2C program, loaded over SPI, against the OpenCores `i2cSlave`
  (Steve Fielding, LGPL-2.1). The third-party source is not redistributed; the harness and
  the instructions to rerun are in the repository.

## 5. Formal proofs

`verif/formal/run_formal.sh` (Yosys + yosys-smtbmc + Z3). Each proof is a bounded model check
from reset followed by k-induction, so it holds for all time, for every input sequence. The
properties are embedded in the RTL modules behind `ifdef FORMAL` (`verif/formal/*_props.vh`);
synthesis and simulation never see them.

| Block | Properties | Result |
|---|---|---|
| `pe_host_spi` | A shadow decoder written from the frame spec runs on the same samples: a command is issued exactly when the 32nd bit of a frame arrives, carries exactly the 32 bits shifted in, once per frame; an aborted frame issues nothing; MISO bit k of a frame is bit 31-k of {previous read data, status}. Any SPI waveform, any timing. | proved |
| `pe_engine` | FIFO counts never exceed 4; full / not-empty flags match the counts; the engine never pops an empty TX FIFO or overflows the RX FIFO; one arbitrary word tracked through each FIFO comes out in order and unchanged; shift counters stay within 0..16; line coder: with stuffing on and the config unchanged, at most STUFF_N data bits of a run pass before a stuff bit, and a stuff bit is pending exactly at STUFF_N. Pin ownership (Step 3a): ALLOW changes only on a WR_CFG to 11; release clears raw ownership and stored values on every pin and wins over a same-cycle drive; without release, raw ownership never shrinks and does not change when no instruction issues (so restart and ALLOW writes leave it alone); PIN_DENIED needs an issue cycle (an instruction presented on a tick, completing or stalling; an ALLOW change alone never sets it); every side-set outside ALLOW sets it, also when the instruction stalls, and every completed pin write outside ALLOW sets it, with restart and release left free (so neither suppresses it), and nothing else sets it; a denied drive leaves a disallowed pin raw-owned, and a pin 5..19 that becomes owned outside ALLOW was reported as denied. Any program, any config, any pins. | proved |
| `pe_core` (3 engines) | A pin shows the value of the highest-numbered engine that effectively owns it (raw ownership AND ALLOW, re-derived from the spec), and is low / undriven when nobody does, values and output enables independently; PIN_CONFLICT next state (so a conflict created by a drive or by an ALLOW grant over existing raw ownership is latched exactly one clock later) (2+ effective value owners on pins 5..19 or 2+ effective OE owners on pins 12..19, a present conflict wins over W1C); release decode (CTRL[10:8], engines 0..2); ERR next state including PIN_DENIED, and a denied drive always reaches ERR also in a restart, release or ERR-clear cycle; ERR bit 11 not stored, read as OR of PIN_CONFLICT, and part of ERR_ANY; RD_DBG 7 / 8 return the raw (unmasked) ownership of the addressed engine; a shared flag takes the value of the highest engine writing it and is otherwise unchanged; the input synchronizer delays exactly two clocks; engine enables change only on CTRL frames. | proved |

| `pe_host_spi` host bus (G3) | F_HV_PULSE (P3); F_H_STABLE (proposed form): the host-bus fields change only with `h_valid`; F_FRAME_ONE: at most one command per CS-low frame. F_HOST_ONE (one transaction per clock) holds by construction and is backed by the structural check below. | proved |
| `pe_core` host exclusivity (G3) | F_HOST_EXCL: per engine, a CTRL strobe (restart, release) never coincides with WR_TXF, WR_CFG, WR_IMEM, RD_RXF, EXEC or STEP to that engine, and implies a CTRL command. | proved |
| Compatibility (G3, spec 6.1) | Step 3a core == approved Step 1 core under the 6.1 host constraints, on `uo_out[6:0]`, `uio_out`, `uio_oe`, `status[11:0]` and the read data of common reads: Yosys sequential equivalence, every net matched by name, `equiv_induct -seq 4`, 7993 / 7993 proven (unbounded). Dropping one constraint makes it fail. Details and open clarifications: [g3_formal.md](g3_formal.md). | proved |
| Host bus structure (G3) | Not a proof, a netlist check (`verif/formal/structural/host_bus_check.py`): the core's 34 host-bus bits are driven only by `pe_host_spi` flip-flops, and the raw SPI pins reach only their synchronizer flops, in the elaborated RTL, a flattened synthesis and the routed netlist. | pass |

Assumptions: reset at the start; EXEC / STEP only while the engine is disabled (host rule,
isa.md §9). For the stuffing property, STUFF_ANY with STUFF_N = 1 is excluded (the stuff bit
starts the next run).

Sensitivity check: with one injected bug in each block (`txf_full` at 3 words, the command
issued after 31 bits) the proofs fail, so they are not vacuous. Step 3a: release ignored,
pin 5 never denied, conflict detection ignoring OE, stalled side-set not counted as a drive,
and PIN_DENIED suppressed by restart / release each make a proof fail.

## 6. Code coverage

`verif/coverage/run_coverage.sh`: the whole lockstep suite (40 random seeds) records its
stimulus; a Verilator build of `pe_core` with line, branch and toggle coverage replays it.

| Module | Line | Branch | Toggle |
|---|---|---|---|
| `pe_core` | 21 / 21 (100 %) | 18 / 18 (100 %) | 664 / 687 (96.7 %) |
| `pe_engine` (3 instances merged) | 107 / 108 (99.1 %) | 86 / 86 (100 %) | 1558 / 1641 (94.9 %) |
| `pe_engine` debug port | | | 123 / 128 (96.1 %) |

The host port `pe_host_spi` is not in this replay (the lockstep suite drives `pe_core`
directly); it is covered by the full-chip tests and fully proved formally (§5).

Notes on the gaps:

- The one line Verilator reports as not reached (`pe_engine.v`, Manchester first half on
  OUT) is reached: its branch is counted as taken (branch coverage 100 %), the Manchester
  tests pass against an independent decoder, and a Verilator waveform of the same replay shows
  the half-bit state toggling. The line counter is attributed elsewhere by Verilator's
  optimisation of that combinational block.
- Untoggled bits are the high bits of the clock divider and its accumulator (the random test
  keeps dividers at 1-3 so that engines stay busy; large dividers are covered by the protocol
  tests only up to their values), the status bits of a 4th engine (constant 0 with 3 engines,
  by design), and the high bits of the host address byte.

## 7. Mutation testing

`verif/mutation/mutate.py`: 196 mutants, each one change to one line of the RTL (operator
swap such as `==` / `!=`, `&&` / `||`, `+` / `-`, `<` / `<=`; a constant changed by one; a
`1'b0` / `1'b1` swap; an inversion removed). Sites are sampled with a fixed seed from all
sites in `pe_engine.v` (150), `pe_core.v` (25) and `pe_host_spi.v` (25). Engine and core
mutants run the lockstep suite with 6 random seeds; host-port mutants run the full-chip
suite. Survivors are run again with 40 random seeds, then checked by hand and against the
formal proofs.

| File | Mutants | Killed | Survived | Invalid |
|---|---|---|---|---|
| `pe_engine.v` | 150 | 139 | 11 | 0 |
| `pe_core.v` | 25 | 21 | 2 | 2 |
| `pe_host_spi.v` | 21 (all its sites) | 20 | 1 | 0 |
| **total** | 196 | 180 | 14 | 2 |

Kill rate over the 194 valid mutants: **92.8 %**. 171 were killed by the first simulation
pass, 4 more by the whole suite with 40 random seeds, and 5 host-port mutants passed every
simulation and were caught only by the formal proofs.

All 14 survivors were checked by hand (`verif/mutation/survivors.md`): none changes
anything visible outside its module. Examples: a clamp `> 16` changed to `>= 16` (16 maps to
16 either way), a default value that is always overwritten before it is read, the RX FIFO
read pointer reset to 1 instead of 0 (a circular FIFO; order is proved formally), a run
counter saturating at 14 instead of 15 (the formal stuffing proof shows it never gets there
while stuffing is on). The 2 invalid mutants change the `generate` loop that creates the
engines and do not elaborate.

What the 5 formal-only kills show: the full-chip tests send well-formed SPI frames, so host
port mutants that only misbehave on unusual waveforms (more than 32 clock edges in a frame,
MISO after the 32nd bit or before the first frame, the CS-fall detector) pass every
simulation. The formal proof covers every waveform and catches them. One of the 5 (the bit
counter's reset value) does not change any pin, because every frame starts by clearing the
counter; it is caught by an internal invariant of the proof, so counted strictly the kill
rate is 179 of 193 (92.7 %).

## 8. Independent decoding (sigrok)

`verif/sigrok/run_sigrok.py` re-runs protocol tests, records every pin every clock, writes a
VCD and decodes it with sigrok-cli (libsigrokdecode shares no code with this project). The
recorded waveforms come from the model, which equals the RTL cycle for cycle (§3).

| Case | Decoder | Checked |
|---|---|---|
| UART TX, RX | `uart` | bytes |
| UART 8E1 / 8O1 | `uart` (parity even / odd) | bytes, no parity warning |
| SPI modes 0-3 with CS | `spi` (CPOL / CPHA per mode) | MOSI and MISO bytes |
| I2C write, repeated START, read | `i2c` | full transaction incl. ACK / NACK |
| JTAG IDCODE | `jtag` | IDCODE 0x1BA01477 |
| SWD | `swd` | ACK OK, DPIDR 0x2BA01477 |
| MDIO | `mdio` | register values |
| 1-Wire | `onewire_link` | presence, ROM bytes |
| NEC infrared | `ir_nec` | address 0x04, command 0x08 (time-scaled carrier) |
| USB low speed (software stuffing) | `usb_signalling` + `usb_packet` | DATA0 and ACK packets |
| USB low speed (line coder) | `usb_signalling` + `usb_packet` | DATA0 and ACK packets |
| CAN 2.0 | `can` | ID, data, CRC, ACK |
| WS2812 | `rgb_led_ws281x` | both LED colours |
| PS/2 | `ps2` | first frame only: decoder limit, below |
| DMX512 | `dmx512` | first packet only: decoder limit, below |
| LIN master | `uart` + `lin` | break, sync, ID parity, data, checksum |
| MIDI | `uart` + `midi` | note on, note off |
| Modbus RTU | `uart` + `modbus` | both frames: CRC correct (CRC appended by the engine) |
| Wiegand 26 | `wiegand` | all 26 bits |
| DALI | `dali` | both forward frames |
| I2S | `i2s` | left and right samples |
| PWM | `pwm` | duty cycles |
| Microwire 93C46 | `microwire` + `eeprom93xx` | READ, address, data (address size + 1 skips the 93C46 dummy bit) |
| RC-5 | `ir_rc5` | address 5, command 53 |

PS/2 decoder limit: sigrok's `ps2` decoder completes a frame on the 12th falling clock edge,
which is the next frame's start bit, so every frame after the first is shifted by one bit
(`ps2/pd.py`, `handle_bits`). The first frame decodes exactly; the model test checks all
frames against the PS/2 reference device.

DMX512 decoder limit: sigrok's `dmx512` decoder looks for the next BREAK only after slot 512
or after an invalid stop bit, so after a short packet it reads the next BREAK as slots. The
first packet decodes exactly; the model test checks both packets with its own decoder.

HDLC, Manchester, DShot and quadrature have no sigrok decoder; they are
checked by the independent decoders in `model/protocols.py`.

## 9. Bugs and findings

- Model: a host command to an engine that does not exist crashed the model; the RTL ignores
  it. Found when the random test started sending such commands; the model now ignores them
  too (reads return 0), and the random test keeps sending them.
- Coverage found that blocking / non-blocking PUSH on a full RX FIFO was not reliably
  reached by random tests; `test_fifo_edge_cases` now covers PUSH / PULL at the FIFO limits.
- Earlier findings (before this phase): CRC timing (28.5 to 10.3 ns), EXEC / STEP timing
  in the model, SPI target power-up CS edge, SWD ACK formula, 1-Wire presence loop.

## 10. How to run

```bash
cd model && python3 test_model.py                         # golden model
cd verif && make N=3                                       # RTL lockstep (directed)
cd verif && make N=3 TESTCASE=test_random_lockstep SEEDS=100 CYCLES=4000
cd test && make                                            # full chip over SPI
python3 host/test_host.py                                  # host driver
verif/formal/run_formal.sh                                 # formal proofs (yosys, z3)
verif/coverage/run_coverage.sh                             # code coverage (verilator)
python3 verif/mutation/mutate.py -j 2                      # mutation testing (long)
python3 verif/sigrok/run_sigrok.py                         # sigrok decoding (sigrok-cli)
cd verif/i2c_rtl && make                                   # needs the OpenCores i2cSlave
```
