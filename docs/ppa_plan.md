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

### Step 1 routed (CI GDS runs)

The Tiny Tapeout action tag `ttihp27a` was moved upstream between the original baseline run
and Step 1: run 47978502356 used LibreLane 3.1.0.dev8 / Yosys 0.70 (action `c3bc88b`), the two
runs below use LibreLane 3.1.0rc1 / Yosys 0.71 (action `715292c`), same PDK (`e73adb40`).
Like-for-like comparison is therefore **baseline re-run vs Step 1**; the original run is
listed to show the effect of the tool change.

| Item | Original baseline (47978502356) | Baseline re-run (48361191246) | Step 1 (48365034930) | Step 1 - re-run |
|---|---|---|---|---|
| Commit | `85dcef8` | `85dcef8` (tag `baseline-step0`) | `d176db7` | |
| Synthesis area | 511,921.85 µm² | 509,008.41 µm² | 516,170.64 µm² | +7,162.23 µm² (+1.41 %) |
| Flip-flops | 3,156 | 3,156 | 3,168 | +12 |
| Std cells without fill | 42,574 | 42,134 | 42,721 | +587 |
| Std-cell area without fill | 579,740.71 µm² | 577,057.22 µm² | 585,133.11 µm² | +8,075.89 µm² |
| Utilisation (core 1,208,172.67 µm²) | 47.98 % | 47.76 % | **48.43 %** | +0.67 points |
| DPL utilisation | 47.9 % | 47.6 % | 48.2 % | |
| Global-route overflow | 273 | 438 | 0 | |
| Detailed-route DRC violations | 0 | 0 | 0 | |
| Wire length | 2,505,805 µm | 2,503,694 µm | 2,349,589 µm | -6.2 % |
| Antenna diodes | 299 | 303 | 469 | +166 |
| Setup violations (fast / slow / typ) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | none new |
| Hold violations (fast / slow / typ) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | none new |
| Worst setup slack, all paths, fast / slow / typ (1) | not printed | +21.584 / +11.901 / +18.852 ns | +21.887 / +14.392 / +19.340 ns | +0.30 / +2.49 / +0.49 ns |
| Worst setup slack, reg-to-reg, fast / slow / typ (1) | not printed | +29.603 / +11.901 / +19.822 ns | +29.619 / +14.392 / +21.916 ns | |
| Fmax estimate fast / slow / typ (LibreLane) | not printed | 114.46 / 46.66 / 74.01 MHz | 129.81 / 52.79 / 84.10 MHz | |
| Worst hold slack fast / slow / typ (1) | positive, < 1 ns (all corners) | +0.110 / +0.632 / +0.302 ns | +0.096 / +0.632 / +0.296 ns | -0.014 / 0 / -0.006 ns |
| Setup / hold TNS | 0 / 0 | 0 / 0 | 0 / 0 | (no violating paths) |
| Max-cap violations fast / slow / typ (pins) | 81 / 78 / 79 | 110 / 107 / 108 | 52 / 52 / 52 | (2) |
| Max-slew violations fast / slow / typ (pins) | 0 / >= 10 / 8 | 10 / 384 / 36 | 1 / 166 / 2 | (2) |
| Max-fanout violations (pins, all corners) | not printed | 53 | 66 | (2) |
| Magic DRC / LVS / antenna | pass / pass / pass | pass / pass / pass | pass / pass / pass | |
| Precheck | pass | pass | pass | |
| Gate-level test | 4/4 | 4/4 | 5/5 (incl. global registers) | |

(1) From `metrics.json` and the post-route STA reports (`55-openroad-stapostpnr`) of both
runs. An earlier version of this table derived slack from the Fmax estimate as
33.333 ns - 1/f; that is only right at the slow corner, LibreLane computes the estimate
differently, so those fast/typ values were wrong and are replaced here. The worst fast/typ
setup paths start at the `rst_n` input port (input delay from the default SDC).
(2) Per-net classification (new / fixed / unchanged, by logical net, not by instance name)
and all worst paths with RTL start/end points: [routed/step1_vs_baseline.md](routed/step1_vs_baseline.md).
Summary at the slow corner: max cap 40 -> 21 logical nets (17 unchanged, 4 new, 23 fixed);
max slew 53 -> 17 (9 unchanged, 8 new, 44 fixed); max fanout 24 -> 31 (16 unchanged, 15 new,
8 fixed). The unchanged ones are the host bus `h_data[15:0]` and `rst_n` trees, which fan out
to most of the ~3,160 flip-flops; the new and fixed ones are in the same existing families
(host command / address decode into engine state and pin-drive registers, engine config
decode) and differ by placement. No new max-cap or max-slew net involves a Step 1 register.
Three new max-fanout pins (fanout 9 against a limit of 8) are host write-decode buffers whose
fan-out cone now also includes `ERR[0]` / `ERR[2]` (TXF_OVF): Step 1 added one load to an
already large decode net.

Reading: the +12 flip-flops and +1.4 % synthesis area match the pre-layout estimate; routed
area +0.67 utilisation points. Routed setup slack is better in Step 1 at every corner; that
is place-and-route variation (the routing result differs a lot run to run: overflow 438 vs 0,
wire length -6 %), not an effect of the logic added; the pre-layout STA comparison (0.4-0.9 ns
cost) remains the evidence for the incremental logic cost. No setup or hold violation in any
run; worst hold slack +0.096 ns (fast corner, Step 1) vs +0.110 ns (baseline). Design-rule
violations (max slew/cap/fanout) exist in every run and are dominated by the host-bus and
reset trees; they are LibreLane warnings, not timing failures, and precheck passes.

### Step 3a: pin ownership (pre-layout)

Step 3a commit (RTL of `fb590ad`) vs tag `step1-approved` (`d176db7`), same flow and liberty as above; the
Step 1 side was re-run and reproduces the Step 1 numbers exactly.

| Item (typ map) | Step 1 | Step 3a | Delta |
|---|---|---|---|
| Cells | 25,340 | 25,721 | +381 (+1.5 %) |
| Area | 372,547.24 µm² | 377,957.93 µm² | +5,410.69 µm² (+1.45 %) |
| Flip-flops | 3,168 | 3,231 | +63 (ALLOW 3 x 15, PIN_CONFLICT 15, ERR PIN_DENIED 3) |
| Sequential area | 155,196.52 µm² | 158,282.81 µm² | +3,086.29 µm² |

The spec estimated ~60 flip-flops and 450-650 cells; measured +63 flip-flops and +381 cells.
Projected post-route utilisation (projection, not measured): 48.43 % (Step 1 routed) +
5,411 / 1,208,173 ≈ **48.9 %**.

Gate-level STA, worst slack over all endpoints (3,192 Step 1, 3,255 Step 3a), all positive:

| Corner | Step 1 | Step 3a | Change |
|---|---|---|---|
| slow 1.08 V 125 °C | +11.033 ns | +11.532 ns | +0.499 ns |
| typ 1.20 V 25 °C | +18.982 ns | +19.353 ns | +0.371 ns |
| fast 1.32 V -40 °C | +23.872 ns | +24.137 ns | +0.265 ns |

The worst path is still engine PC -> decode -> execute -> CRC register in both, with no Step 3a
logic on it. Per engine (slow), the CRC endpoint slack moved by -5.674 / +7.598 / +0.103 ns
(engines 0 / 1 / 2): ABC re-mapped the three identical engines differently, so the per-engine
change is mapping variance, not Step 3a cost.

Step 3a paths (slow corner):

| Endpoint | Step 1 | Step 3a | Path |
|---|---|---|---|
| `ERR` | +21.390 ns | +20.738 ns | engine PC -> decode -> drive mask AND NOT ALLOW -> PIN_DENIED[1] (`err[13]`) |
| `PIN_CONFLICT` (new) | - | +30.898 ns | host W1C decode -> `conf_q`; the ownership -> ALLOW -> duplicate-owner path is shorter |
| `ALLOW` (new) | - | +31.043 ns | host WR_CFG decode -> `allow_q` |
| engine `out_val` / `oe_val` | +18.110 ns | +17.368 ns | PC -> decode -> drive (release term added at the register) |
| pins `uo_out` / `uio_out` / `uio_oe` | +32.579 / +32.611 / +32.596 ns | +32.425 / +32.418 / +32.379 ns | now start at `ALLOW` (AND gate before the priority mux) |
| SPI `rd_latch` | +29.499 ns | +29.366 ns | RD_DBG 7 / 8 and RD_GLB PIN_CONFLICT legs on the read mux |

### Step 3a routed (CI run 48817588543, `da51205`, pinned toolchain)

Reference: Step 1 run 48365034930, reproduced byte for byte by run 48802796329
([routed/reproduction_step1.md](routed/reproduction_step1.md)). Full report:
[routed/step3a_vs_step1.md](routed/step3a_vs_step1.md).

| Item | Step 1 | Step 3a | Delta |
|---|---|---|---|
| Placed std cells | 42,721 | 43,011 | +290 |
| Std-cell area | 585,133 µm² | 589,059 µm² | +3,926 µm² |
| Utilisation | 48.43 % | 48.76 % | +0.33 pt |
| Flip-flops | 3,168 | 3,231 | +63 |
| Hold buffers | 2,915 | 2,991 | +76 |
| Placement HPWL | 1.996 m | 2.155 m | +8.0 % |
| Global-route wire length | 3.074 m | 4.124 m | +34.2 % |
| Routed wire length | 2.350 m | 2.801 m | +19.2 % |
| Setup WS fast / typ / slow | +21.887 / +19.340 / +14.392 ns | +20.818 / +17.817 / +11.690 ns | -1.069 / -1.524 / -2.702 ns |
| Hold WS fast / typ / slow | +0.096 / +0.296 / +0.632 ns | +0.065 / +0.280 / +0.635 ns | -0.031 / -0.016 / +0.003 ns |
| Setup / hold TNS, violations | 0 / 0 | 0 / 0 | |
| Max cap / slew (slow) / fanout | 52 / 166 / 66 | 178 / 512 / 57 | |
| Route DRC, Magic DRC, LVS, antenna | 0 | 0 | |
| Power (typ) | 7.90 mW | 8.10 mW | +0.20 mW |
| gds / precheck / gl_test (run 48817588543, all jobs and artifacts on `da51205`) | pass | pass | |

Worst setup path, slow corner: `h_valid` -> engine 1 `rx_mem[3][4]` (host EXEC / RX pop
into the engine push path), 116 cells: logic 11.84 ns (26 cells), buffers 7.71 ns (20),
wire 1.26 ns. Step 1's worst path (`cfg[2][14]` -> `e_oe_val[18]`): logic 11.79 ns (22),
buffers 5.72 ns (12), wire 0.53 ns. Same logic depth; the slack loss is buffering and wire,
consistent with the +8 % placement and +34 % global-route wire length. Neither path contains
Step 3a logic.

## Comparison reference and pinned toolchain

Step 1 is approved. Reference for every later routed comparison: commit `d176db7`, tag
`step1-approved`, CI run 48365034930. Later runs use the same toolchain, pinned in
`.github/workflows/*.yaml` instead of the moving `ttihp27a` tag:

| Component | Pinned to |
|---|---|
| tt-gds-action | `715292c32fb10dbb8efe8e4378e66828e6977c05` (LibreLane 3.1.0rc1, chosen inside the action) |
| tt-support-tools (`tools-ref`) | `86656d938f82c9a21c704294be885e0d21d8b136` |
| IHP sg13cmos5l PDK | `e73adb4045731ddec21634146d536380057f6a26` (hard-coded in the pinned action, installed by ciel) |

The baseline run 47978502356 used the older action `c3bc88b` (LibreLane 3.1.0.dev8); the
like-for-like baseline is the re-run 48361191246 on the same toolchain as Step 1.

## Tracked items (re-checked at every step)

| Item | Step 1 value | Watch for |
|---|---|---|
| Fast-corner worst hold slack | +0.096 ns (baseline +0.110 ns); **Step 3a +0.065 ns** (`u_spi.rx_sr[11]` -> `h_data[12]`) | any drop toward 0; the flow repairs hold to `GRT_RESIZER_HOLD_SLACK_MARGIN` = 0.05 ns, so values near +0.05 to +0.07 ns are the flow's target, not a trend to zero |
| Max-fanout pins on host write-decode buffers that include `ERR[0]` / `ERR[2]` | 3 pins, fanout 9 against limit 8; **Step 3a: all 3 fixed**, 1 new decode pin whose cone includes `ERR[12]` (PIN_DENIED) | count and fanout of these pins, and any new decode-net fanout pins caused by the step's registers |
| Host write-data bus `h_data` max slew / cap (added at Step 3a) | max-cap: all 16 bits in both Step 1 and Step 3a; max-slew (slow): 8 bits at Step 1, all 16 at Step 3a (ALLOW adds 45 flop loads on `h_data[14:0]`) | growth with each new host-written register (3c: IRQ, IRQ_CFG; 3b: TS_DIV) |
