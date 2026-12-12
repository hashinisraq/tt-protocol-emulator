# G4: SDF gate-level simulation with a glitch monitor

## Provenance

| Item | Value |
|---|---|
| Design | Step 3a, commit da51205 (RTL unchanged on `m2-closure`) |
| GDS run | 48817588543 (approved Step 3a physical reference) |
| Netlist | `runs/wokwi/final/nl/tt_um_hashinisraq_protoemu.nl.v`, sha256 `add562af8244f8484d71be33e7d6bf005699ec60e269a31fdb30a9a99797e5f1` |
| SDF fast (1.32 V, -40 C) | `55-openroad-stapostpnr/nom_fast_1p32V_m40C/*.sdf`, sha256 `9c4e823392f41a929832d3948f85b4e896286e4814cc01c4e47e67a443145816` |
| SDF typ (1.20 V, 25 C) | `.../nom_typ_1p20V_25C/*.sdf`, sha256 `3c241fe92207dd1799a644af55e406563b5d35a8f03d19173543044c73134810` |
| SDF slow (1.08 V, 125 C) | `.../nom_slow_1p08V_125C/*.sdf`, sha256 `3d7cdd1fea5455708c0ae7b5cc9f33a2b390d8c106fa838405ffaa5683b07d09` |
| SDF origin | OpenSTA 3.1.0 (LibreLane STAPostPNR), written per corner after detailed routing and RC extraction |
| Cell models | IHP-Open-PDK e73adb4045731ddec21634146d536380057f6a26 (the PDK of the GDS run), `ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog` |
| Simulator | Icarus Verilog 12.0, `-g2012 -gspecify`, `$sdf_annotate`; cocotb 2.1.0 |

## Method

`verif/gl_sdf/`:

| File | Role |
|---|---|
| `run_gl_sdf.sh <nl.v> <stapostpnr_dir> [out]` | Fetches the pinned PDK models, prepares models and SDF, runs the monitor self-test, then all three corners in parallel. Records the sha256 of every input in `provenance.txt`. |
| `prep.py` | The two input transformations (below), each recorded in `prep.txt` |
| `tb_sdf.v` | Same ports as `test/tb.v`, `$sdf_annotate` of the prepared SDF on the user macro, and the glitch monitor |
| `test_gl_sdf.py` | Collects every test of `test/test.py` unchanged, then reports the monitor |
| `Makefile` | Icarus build; `NOSDF=1` gives the zero-delay reference, `MON_SELFTEST=1` the monitor check |

Input transformations, needed because Icarus 12 lacks two features:
- **Cell models.** Icarus 12 does not evaluate timing checks, and leaves the `delayed_*` nets
  of `$setuphold` / `$recrem` undriven, which makes every flop X. `prep.py models` removes the
  timing checks and ties `delayed_x` to `x` in the 16 affected cells. The specify path delays
  (which the SDF annotates) are kept.
  - Consequence: setup, hold, recovery, removal and pulse-width are **not checked in this
    simulation**. They are covered by the signed-off post-route STA of the same run (0
    violations, all corners).
  - The Tiny Tapeout `gl_test` uses Icarus 13, which drives these nets. It is zero-delay.
- **SDF.** Icarus annotates IOPATH and ignores INTERCONNECT. `prep.py sdf` adds each of the
  84001 INTERCONNECT delays into a cell pin to every IOPATH of that cell from the same pin,
  using the larger of rise and fall, so the result is never optimistic. 80504 are folded.
  - Not folded: 3231 delays into flop D pins, which feed timing checks only (max 0.237 ns).
  - Not folded: 266 delays into antenna-diode pins, which have no logic (max 0.639 ns).
  - Not folded: 24 delays into top-level output ports (max 0.090 ns). These are missing from
    the clock-to-output numbers below.
  - The empty top-level DELAY block and the TIMINGCHECK blocks are dropped.

Glitch monitor (`tb_sdf.v`):
- Watches every bit of `uo_out`, `uio_out` and `uio_oe` (24 bits), armed at the first
  release of reset.
- A glitch is any pulse narrower than one clock period (33.334 ns). Every output is meant to
  change at most once per clock edge.
- It also records the narrowest pulse, and the smallest delay from a clock rise to an output
  change. That last number must be greater than 0, which proves the SDF annotation is in
  effect; the report test fails otherwise.
- Self-test (`MON_SELFTEST=1`) injects a 1 ns pulse on `uo_out[0]`. The monitor must report
  it, and does: 1 pulse, width 1.000 ns.

Clock: 30 MHz (33.334 ns), the sign-off frequency. Stimulus: the full-chip tests through the
real SPI pins, with SCK at 6 chip clocks per half period.

## Results

Pin-handover tests, run in the sandbox at all three corners:
- `test_pin_ownership_via_spi`: ALLOW revoke under a conflict, conflict between two engines,
  PIN_DENIED, release.
- `test_global_regs_via_spi`: an engine running while ERR and status change, SPI abort.

| Corner | Tests | Output transitions | Pulses < 1 clock | Narrowest pulse | Smallest clk-to-output |
|---|---|---|---|---|---|
| fast 1.32 V -40 C | 2 / 2 PASS | 72 | 0 | 399.96 ns | 1.060 ns |
| typ 1.20 V 25 C | 2 / 2 PASS | 72 | 0 | 399.91 ns | 1.520 ns |
| slow 1.08 V 125 C | 2 / 2 PASS | 72 | 0 | 399.88 ns | 2.340 ns |

The smallest clock-to-output delay is taken over all 24 outputs, so it is somewhat below the
MISO path computed from the post-route data in [g5_spi_timing.md](g5_spi_timing.md). That
path (clock insertion + CLK to Q + output path) is 1.13, 1.64 and 2.49 ns at fast, typ and
slow. Other outputs have shorter paths, and the port interconnect (at most 90 ps) is not
annotated. The values scale with the corner as expected; zero would mean no annotation.

Full suite: all six tests of `test/test.py` at all three corners, run by `run_gl_sdf.sh` in
WSL. Results are recorded in the consolidated M2 report.

Covered handovers: ALLOW changes, conflicts, PIN_DENIED and release. IRQ routing (pin 11) does
not exist yet; it is added in Step 3c, and this run is repeated there (frozen spec, Step 5).

## Finding: test order dependency in `test_global_regs_via_spi` (fixed)

The test enabled engine 0 without writing its IMEM. IMEM has no reset, so the engine executed
whatever an earlier test had left there.
- In the regular order (fifth test), that was a valid program.
- Run first, as in a filtered gate-level run, the IMEM is X. MISO turned X both with SDF and
  in the zero-delay netlist.

The RTL hides this because a `case` on X takes the default branch.

Fix: the test now writes IMEM word 0 before enabling the engine (after reset the wrap range
is 0..0). Results: RTL 6 / 6 PASS; gate level 1 / 1 PASS zero-delay and at all three SDF
corners. No design change.
