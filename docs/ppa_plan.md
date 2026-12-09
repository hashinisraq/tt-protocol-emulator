# PPA plan and measured deltas

Planning document for the frozen feature set (global registers, timestamp, pin ownership,
IRQ, FIFO chaining, SPI burst). Measured numbers and projections are kept apart: a
projection is never reported as a result.

## Baseline (measured)

Tag `baseline-step0` (`85dcef8`), CI run 47978502356 (LibreLane 3.1.0.dev8, IHP
sg13cmos5l, 8x4 tiles). Details: `verif/baseline/BASELINE.md`.

| Item | Value |
|---|---|
| Post-route utilisation | **47.98 %** (579,740.72 µm² std cells / 1,208,172.67 µm² core) |
| Post-route std cells (no fill) | 42,574 |
| Synthesis (CI) | 38,157 cells, 511,921.85 µm², 3,156 flip-flops |
| Routed setup / hold violations | 0 / 0 in all three corners |
| Exact routed WNS / TNS | pending (GDS_logs artifact) |

The README figure of 44.3 % came from an earlier run and is not the baseline.

## Per-feature estimates (projections, before implementation)

Estimates from the spec review, in IHP cells including flip-flops, ±50 %. Replaced by the
measured delta of each step as it lands.

| Step | Feature | Flip-flops (est.) | Cells (est.) |
|---|---|---|---|
| 1 | Global registers, ERR, host flag access, levels, status bits | ~22 | 350-500 |
| 3a | Pin ownership (ALLOW, release, conflict, denied, debug) | ~60 | 450-650 |
| 3b | Timestamp | 32 | 200-300 |
| 3c | IRQ acknowledge, aggregation, pin routing | ~7 | 40-60 |
| 3d | FIFO chaining (second TX write port) | 0 | 350-500 |
| 4 | SPI burst | ~4 | 150-250 |
| | **Total** | **~125** | **~1,550-2,250** |

Projected post-route utilisation after all steps: the measured 47.98 % plus the added area.
At the cell-count range above this projects to roughly 50-51 %, below the 60 % placement
density target. **This is a projection only**; the real number comes from the GDS run after
each step.

## Measured deltas

Method (identical for baseline and step, so the delta is meaningful even though absolute
numbers differ from LibreLane's): `verif/ppa/synth_ihp.sh <git-ref> <liberty> <out>` runs
Yosys `synth -flatten`, `dfflibmap` and `abc -liberty -D 33333` with the IHP sg13cmos5l
liberty of PDK commit `e73adb40` (the CI PDK); `verif/ppa/sta.py` then runs a gate-level STA
on the mapped netlist (NLDM cell delays, fanout pin loads, no wires, ideal clock). These are
**pre-layout** numbers; routed timing needs a GDS run.

Calibration and noise:
- Flip-flop area matches CI exactly (154,608.65 µm² for 3,156 flops). Combinational area is
  lower than CI's (no timing buffering, no per-flop tie cells): only deltas are used.
- The flow is deterministic for the same inputs, but ABC's result moves with small netlist
  changes: the same RTL presented differently gave up to 1.5k µm² and 0.5 ns of difference,
  and the three identical engines differ from each other by up to 7.5 ns of slack inside one
  netlist. Small timing deltas are therefore reported per engine, not as a single number.

### Step 1: global register block, new host commands, status bits

Commit `656d6fb` vs tag `baseline-step0`.

| Item (typ map) | Baseline | Step 1 | Delta |
|---|---|---|---|
| Cells | 24,804 | 25,340 | +536 (+2.2 %) |
| Area | 369,241.44 µm² | 372,547.24 µm² | +3,305.80 µm² (+0.90 %) |
| Flip-flops | 3,156 | 3,168 | +12 (ERR bits 10:0, SPI abort pulse) |
| Sequential area | 154,608.65 µm² | 155,196.52 µm² | +587.87 µm² |

The spec estimated ~22 flip-flops and 350-500 cells for this step; the measured result is 12
flip-flops (ERR bits 15:11 are constant until later steps) and +536 cells.

Projected post-route utilisation (projection, not measured): 47.98 % + 3,306 / 1,208,173
≈ **48.3 %**.

Gate-level STA. Constraints and path group: one clock, period 33.333 ns, ideal (no skew, no
uncertainty), setup checks only; all paths in one group, ending at every flip-flop data pin
(setup from the liberty table at the arriving slew) and at every primary output (required
time = period, no output delay); start points are flip-flop CLK->Q arcs and primary inputs
(arrival 0, 50 ps slew, no input delay). Loads are fanout pin capacitances; no wires.

Worst slack over all constrained endpoints (3,180 baseline, 3,192 Step 1). Every value here
is a **slack** (required minus arrival); all are positive. **No endpoint has negative slack in
either netlist**:

| Corner | Baseline slack | Step 1 slack | Change of slack (Step 1 - baseline) | Worst path (both) |
|---|---|---|---|---|
| slow 1.08 V 125 °C | +11.965 ns | **+11.033 ns** | -0.932 ns | eng2 / eng1 PC -> instruction decode -> execute -> CRC register |
| typ 1.20 V 25 °C | +19.587 ns | +18.982 ns | -0.605 ns | same |
| fast 1.32 V -40 °C | +24.292 ns | +23.872 ns | -0.420 ns | same |

Per engine, slow corner: the worst slack of the paths ending in each engine's state registers.
The "change" row is a **difference between two positive slacks**, not a slack:

| | Engine 0 | Engine 1 | Engine 2 |
|---|---|---|---|
| Baseline path | `cfg[9][4]` (CRC_WIDTH) -> `crc[9]` | `pc[2]` -> `crc[7]` | `pc[2]` -> `crc[6]` |
| Baseline slack | +19.494 ns (arrival 13.615, setup 0.224, 70 cells) | +13.021 ns (20.110, 0.202, 77) | +11.965 ns (21.155, 0.213, 76) |
| Step 1 path | `cfg[9][4]` -> `crc[7]` | `pc[2]` -> `crc[5]` | `pc[2]` -> `crc[11]` |
| Step 1 slack | +18.023 ns (15.119, 0.192, 69) | +11.033 ns (22.098, 0.202, 74) | +11.429 ns (21.691, 0.213, 77) |
| Change of slack | -1.471 ns | -1.988 ns | -0.536 ns |

All three engines lose 0.5-2.0 ns of (still positive) slack. The worst path itself contains no
Step 1 logic, but Step 1 adds two engine outputs (`push_drop`, `txf_rej`) whose logic taps the
instruction-decode and FIFO-state nets that sit on that path, so the extra fanout is a
plausible real cause; ABC variance (above) makes the exact size uncertain. Pre-layout margin
at 30 MHz stays above 11 ns at the slow corner. These are gate-only numbers: the routed
slack is lower (wires, clock tree) and comes from the GDS run.

New and changed Step 1 paths (slow corner):

| Endpoint | Baseline | Step 1 | Path |
|---|---|---|---|
| `ERR` (new) | - | 21.390 ns | engine PC -> instruction decode -> PUSH noblock drop -> ERR |
| `FLAGS` | 23.403 ns | 21.672 ns | host W1S/W1C term added before the engine writes |
| SPI `rd_latch` | 29.684 ns | 29.499 ns | RD_GLB leg added to the host read mux |
| SPI `tx_sr` | 31.456 ns | 31.489 ns | status bit 12 into the MISO snapshot |

Routed timing for Step 1: pending a GDS run of the Step 1 commit.
