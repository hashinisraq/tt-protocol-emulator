# G5: SPI host-port timing sweep and the T_IO evidence

Two kinds of evidence are kept apart here.
- **Simulated / derived.** These show the clock terms of the timing inequalities and the
  on-die share of T_IO.
- **Physically measured.** This would be T_IO on real silicon. It is not available before
  silicon, so the default SPI frequency is not declared physically validated.

The inequalities of docs/isa.md section 9 are unchanged:

| Parameter | Requirement | At 30 MHz |
|---|---|---|
| SCK high | >= 3T + t_dcd | >= 105 ns |
| SCK low | >= 4T + T_IO + t_su | >= 168.3 ns |
| CS setup | >= 6T | >= 200 ns |
| CS hold | >= 3T | >= 100 ns |
| CS high | >= 4T | >= 133 ns |

The budgets are unchanged: T_IO 30 ns, t_su 5 ns, t_dcd 5 ns. 2.5 MHz at 50 % duty
(H = L = 200 ns) meets the low-time bound for any T_IO up to 61.7 ns.

## 1. Simulation sweep at the derived bounds (RTL, full chip)

`test/test_spi_timing.py`, regression step `spi_timing`:

```
cd test && make COCOTB_TEST_MODULES=test_spi_timing FST=
```

Setup:
- The host drives SCK, CS_N and MOSI with times in picoseconds.
- Every frame starts at a random phase of the 30 MHz clock, and every timed interval gets a
  random extra of 0 to 0.3 T, so edges land anywhere relative to the clock.
- Each check writes a random 16-bit word (WR_TXF), moves it to OSR (EXEC `pull noblock`),
  reads it back (RD_DBG 3 and the next frame's MISO), and finally requires ERR = 0 (no SPI
  abort, no bad command).
- In RTL simulation every wire delay is 0, so T_IO = t_su = t_dcd = 0. The bounds therefore
  reduce to their clock terms: high 3T, low 4T, setup 6T, hold 3T, CS high 4T. This tests the
  synchronizer and MISO-update latency that the inequalities assume. It does not test T_IO.

| Test | Timing | Result |
|---|---|---|
| `test_spi_at_bounds` | all five intervals at their bound + 0..0.3 T, random phase, 40 words (160 frames) | PASS: all read back, ERR = 0 |
| `test_spi_below_bounds_detected` | SCK low 2T (bound 4T) | 12 of 13 checks fail, as required |
| `test_spi_below_bounds_detected` | SCK high 0.8T (bound 3T) | 12 of 13 checks fail, as required |

Observed edge of failure (`SPI_GRID=1`, no extra jitter, 7 checks per point; in
[evidence/g5/spi_grid_rtl.txt](evidence/g5/spi_grid_rtl.txt)):

| SCK high \ low | 2.0T | 2.5T | 3.0T | 3.5T | 4.0T |
|---|---|---|---|---|---|
| 1.5T | 6/7 fail | 3/7 fail | 0/7 | 0/7 | 0/7 |
| 2.0T | 6/7 fail | 6/7 fail | 0/7 | 0/7 | 0/7 |
| 2.5T | 6/7 fail | 1/7 fail | 0/7 | 0/7 | 0/7 |
| 3.0T | 6/7 fail | 6/7 fail | 0/7 | 0/7 | 0/7 |

The documented bounds are sufficient with margin (no failure at or above them), not tight: in
these runs SCK low fails below 3T and SCK high still works at 1.5T. The CS intervals are run
at their bounds in every test. No below-bound sensitivity point is included for them.

## 2. On-die share of T_IO (post-route STA data, Step 3a)

`verif/ppa/t_io.py` sums the post-route SDF delays along the actual netlist paths:
- the SCK input path, `ui_in[0]` through a buffer and the reset AND gate to the first
  synchronizer flop;
- the clock insertion delays to that flop and to the MISO flop;
- CLK to Q of the MISO flop;
- the MISO output path to `uo_out[7]`.

Inputs: Step 3a, commit da51205, GDS run 48817588543:
- `final/nl/tt_um_hashinisraq_protoemu.nl.v`, sha256 `add562af...45f1`;
- `55-openroad-stapostpnr/<corner>/*.sdf`: fast `9c4e8233...5816`, typ `3c241fe9...4810`,
  slow `3d7cdd1f...7d09`.

Output in [evidence/g5/t_io_step3a.md](evidence/g5/t_io_step3a.md):

| Corner | SCK in, rise / fall | t_dcd,die | clk to sync flop | clk to MISO flop | CLK to Q | out | T_IO,die (spec form) | with clock insertion |
|---|---|---|---|---|---|---|---|---|
| fast 1.32 V -40 C | 0.200 / 0.182 | 0.018 | 0.662 | 0.620 | 0.238 | 0.275 | 0.713 | 0.671 |
| typ 1.20 V 25 C | 0.312 / 0.274 | 0.038 | 0.896 | 0.846 | 0.370 | 0.423 | 1.105 | 1.055 |
| slow 1.08 V 125 C | 0.498 / 0.446 | 0.052 | 1.296 | 1.238 | 0.585 | 0.665 | 1.748 | 1.690 |

(ns; spec form = SCK in + CLK to Q + out, as defined in isa.md.)

The gate-level SDF run (G4) independently shows a smallest clock-to-output delay of 1.52 ns at
typ. That is consistent with clock insertion + CLK to Q + output path above.

What this is and is not:
- It is the part of T_IO inside the user macro: at most 1.75 ns at the slow corner, against
  the 30 ns budget.
- It is not T_IO. The Tiny Tapeout chip adds its pad ring and its input and output
  multiplexers between the macro and the package pins, and the board adds its traces and the
  RP2350 pin delays. None of these are in this netlist.
- The die share is a lower bound. It leaves at least 59.9 ns of the 61.7 ns that 2.5 MHz
  tolerates for everything outside the macro. That is supporting evidence, not a measurement.
- t_dcd,die is at most 0.052 ns against the 5 ns budget, again without pads and board.

## 3. Physical measurement (not done; needs silicon)

The default 2.5 MHz SCK is **not physically validated**. It stays the recommendation because
its margin (61.7 ns allowed against a 30 ns budget) is large. A measurement on the demo board
would be:
1. Scope or logic analyzer on SCK and MISO at the RP2350 pins.
2. Measure the delay from an SCK falling edge to the MISO change it causes.
3. Subtract the synchronizer and update latency of 2 to 3 chip clocks, plus half a clock of
   phase, using a known clock.
4. What remains is T_IO for that board and part.

This is planned for bring-up and recorded as open.

## Status

| Item | Status |
|---|---|
| Clock terms of the inequalities, at their bounds, random phase | VERIFIED (RTL simulation) |
| Sensitivity of the check below the bounds | VERIFIED |
| On-die T_IO share and t_dcd share (post-route SDF, 3 corners) | DERIVED (lower bound of T_IO) |
| Physical T_IO, physical t_dcd, host t_su | OPEN: needs silicon and the demo board |
