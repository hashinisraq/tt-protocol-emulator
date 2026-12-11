# Programmable Protocol Emulator: write-up

Entry for the Jane Street protocol emulator ASIC competition. Tiny Tapeout, IHP SG13CMOS5L,
8x4 tiles. Author: Hashin Israq. Repository: this one. License: Apache-2.0.

## 1. The idea

A protocol emulator has to speak protocols that are not known when the chip is made. Fixed
UART, SPI and I2C blocks cannot do that, so this chip has none. It has **3 small programmable
pin engines**. A protocol is a program of 1 to 32 instructions plus a few config fields,
loaded over a 4-wire SPI host port. Each engine runs its own protocol at the same time as
the others, with cycle-exact timing: one instruction per tick, a tick set by a 16.8-bit
fractional divider.

The design question was where to put the line between hardware and software. The rule used:
hardware does what must happen on an exact clock edge, or what would cost a program many
instructions per bit; everything else is software (engine program or host).

## 2. Architecture

| Block | What it does | Why it is there |
|---|---|---|
| Engine core | 16-bit ISA, 8 opcodes (`JMP WAIT IN OUT PUSH/PULL MOV SET SYS`), X/Y scratch, 16-bit shift registers, side-set and delay fields | bit timing and framing for any protocol |
| FIFOs | 4-deep TX and RX per engine, autopull / autopush | the host is slow and not real time |
| CRC unit | per engine, polynomial and width 1-16 set by config, snoops the shift path | CRC-8/15/16, parity (width 1), Modbus and SMBus PEC done on the wire |
| Line coder | per engine: NRZ / NRZI / Manchester, bit stuffing and destuffing after N ones or N equal bits, differential output, line-error resync | USB, HDLC, CAN, DALI need these on every bit; in software they cost 10 extra instructions |
| Flags | 8 shared flags, set / clear / wait | engines cooperate (for example a clock engine and a data engine) |
| Pins | 20 engine pins: 5 inputs, 7 outputs, 8 bidirectional with open drain; outputs fed back to the inputs | open-drain buses, and one engine can watch another |
| Host port | SPI target, 32-bit frames, every frame also returns the status | one simple protocol for program load, config, FIFOs and debug |
| Debug | force-execute an instruction, single-step, read PC/X/Y/OSR/ISR/CRC/flags | bring-up and teaching |

The ISA borrows the good ideas of RP2040 PIO (side-set, delay, autopull) and adds what PIO
does not have: the CRC unit, the line coder, a `pin equals line level` jump for coded lines,
and a debug port. Full specification: [isa.md](isa.md).

## 3. Protocols

40 entries in the README table, from UART, SPI (4 modes, controller and target), I2C
(controller, target, SMBus with PEC), SWD, MDIO, JTAG and 1-Wire to USB low speed (TX and RX),
CAN 2.0, HDLC, DMX512, LIN, Modbus RTU, DALI, I2S, DShot, Wiegand, Microwire, infrared (NEC,
RC-5), quadrature, PWM and a logic analyzer. Several share one program: SWD and MDIO run the
same 14-instruction program; MIDI is the UART program at another baud rate; RC-5 runs on the
NEC programs. That is the point: the hardware is generic, the protocol knowledge lives in the
program and the host.

Three things the chip can do that are worth a look:

- **CRC on the wire.** Modbus RTU: the engine sends the frame and appends the CRC itself
  (`mov osr, ::crc`), no host arithmetic.
- **USB in 14 instructions.** NRZI, bit stuffing and the SE0 end of packet come from the line
  coder, so the program only moves bits.
- **The chip as its own logic analyzer.** Engine 1 samples the pin that engine 0 drives,
  without a wire, and the host decodes the capture (`examples/05_logic_analyzer.py`).

## 4. Verification

The approach: one golden model, everything else checked against it, and the golden model
itself checked against references that share no code with it.

| Layer | Result |
|---|---|
| Golden model vs independent reference devices | 46 tests |
| RTL vs model in lockstep, every register and pin compared every clock | 31 directed tests, 0 mismatches |
| Constrained random lockstep (random programs, configs, pins, host traffic) | 100 seeds x 4,000 clocks, 0 mismatches |
| Full chip over the SPI host port, RTL and gate level | 6 tests |
| Formal proofs (k-induction, unbounded): host frame decode, FIFOs, line-coder stuffing, pin ownership, flags | 3 of 3 proved |
| Code coverage | line 99-100 %, branch 97-100 %, toggle 90-95 % |
| Mutation testing | 180 of 194 valid mutants killed; the 14 survivors checked by hand, none has a visible effect |
| Independent decoders (sigrok) | 23 of 25 cases; 2 are decoder limits, documented |
| Browser model vs Python model | 421 scenarios (300 random, 100 random host-command, 21 directed), 334,097 clocks, 0 mismatches |

Details: [verification.md](verification.md).

## 5. Silicon results

Last signed-off LibreLane run (Step 1, `d176db7`, CI run 48365034930): `gds`, precheck,
DRC, LVS, antenna and gate-level tests pass; 48.43 % utilisation; 30 MHz sign-off in all
corners with setup slack +21.887 / +19.340 / +14.392 ns (fast / typ / slow) and hold slack
+0.096 ns at the fast corner (Fmax estimate 129.8 / 84.1 / 52.8 MHz). Per-step results:
[ppa_plan.md](ppa_plan.md).

## 6. Flexibility, tested honestly

A list of protocols picked by the author shows what the author expected to work. The
[flexibility trial](flexibility_trial.md) removes that choice: 3 protocols are drawn from a
list of 20, published before the draw, with a public random beacon after the design freeze.
Hardware frozen, 4 hours per protocol, the check written before the program, every result
published, failures included.

## 7. Using it

- No hardware: `python3 examples/01_uart_hello.py`, or open the browser playground
  (`playground/dist/playground.html`) and write a program.
- With the chip: any SPI host. The [user guide](user_guide.md) covers an RP2350 board with
  MicroPython, the Python host API and ready-made drivers (UART, SPI, I2C).

## 8. Limits

- 32 instructions per engine and 4-deep FIFOs: long frames need the host to keep up (the
  limits are measured and listed in isa.md §10.10-10.13).
- 30 MHz clock: protocols faster than about 15 Mbit/s per pin are out of reach.
- 3 engines, not 4: 4 did not fit 8x4 tiles with flop-based instruction memory. An SRAM
  macro would make room for a 4th.
- Analog-level protocols (true differential receivers, current loops) need external parts.

## 9. Use of AI

This project was built with the help of an AI assistant (Claude, by Anthropic). Split of work:

- **Author**: the choice of entry and architecture direction, all decisions on scope and
  trade-offs (engine count, line coder, which protocols, what goes in hardware), running every
  flow (simulation, formal, coverage, mutation, sigrok, LibreLane / GDS, precheck), reading
  the reports, debugging the physical design runs, review of all code and documents, and
  everything to do with the board and the submission.
- **AI assistant**: drafts of RTL, golden model, assembler, test benches, protocol programs,
  reference models, scripts and documentation, under the author's direction and review, plus
  analysis of logs and reports supplied by the author.

The safeguard against an AI (or a human) writing a wrong design and a wrong test that agree:
the reference devices in `model/protocols.py` are written from the protocol specifications
and share no code with the engine model; sigrok decoders are a fully independent third
party; the formal proofs and the mutation testing check the tests themselves.
