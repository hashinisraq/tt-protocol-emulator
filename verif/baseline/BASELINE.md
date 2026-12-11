# Step 0 baseline

Reference point for every later change. Nothing in `src/`, `model/sim.py`, `model/asm.py`,
`programs/` or the existing tests was modified to produce it.

## Identity

| Item | Value |
|---|---|
| Baseline commit | `85dcef83d37946c7d95830378149ee106f0f7e6b` ("updated README.md"), = `origin/main` on 2026-12-09 |
| Tag | `baseline-step0` (annotated, on the commit above) |
| Step 0 tooling | branch `step0-baseline` (adds `verif/golden/`, `verif/baseline/`, `model/test_golden_manifest.py`, README section); no RTL or model change |
| CI run of the baseline commit | GitHub Actions run 47978502356: `gds`, `precheck`, `gl_test`, `test`, `docs` all passed |

## Golden manifest

| Item | Value |
|---|---|
| File | `verif/golden/programs.manifest` (+ `programs.sha256`) |
| Programs / words | 44 / 540 |
| sha256 (canonical lines) | `b45b4e7efa717f6f21546ee39c6c0ee287006deac3fdef4da9c3f4bf575a9bd5` |
| Assembler | `model/asm.py` sha256 `693d988551936c2188ff6340ddc5099d830ce8358437f6ca0b6d3fac0be877a1` (no version string; the file hash identifies it) |
| Check | `python3 -I verif/golden/check_golden.py` (also `model/test_golden_manifest.py`, which self-tests the diagnostics) |

## Local regression (2026-12-09, all on the baseline commit)

| Suite | Command | Result | Time |
|---|---|---|---|
| Golden manifest | `python3 -I verif/golden/check_golden.py` | OK, 44 programs / 540 words | <1 s |
| Model + assembler | `cd model && python3 test_model.py` / `python3 -m pytest -q` | 46 passed | 11 s |
| Lockstep, silicon config | `cd verif && make N=3` | 27/27 pass, 0 mismatches | 63 s |
| Lockstep, README default | `cd verif && make N=4` | 27/27 pass, 0 mismatches | 106 s |
| Long constrained random | `cd verif && make N=3 TESTCASE=test_random_lockstep SEEDS=100 CYCLES=4000` | pass, 0 mismatches | 210 s |
| Full chip over host SPI (RTL) | `cd test && make` | 4/4 pass | 7 s |
| Host driver | `python3 host/test_host.py` | 8/8 pass | 21 s |
| Examples | `python3 examples/0*.py` | 5/5 exit 0 | - |
| Playground JS vs Python | `python3 playground/crosscheck.py 300` | 300 scenarios, 251,200 cycles, 0 mismatches; `presets.py` rebuild identical to the committed page | 16 s |
| Formal (BMC + k-induction) | `bash verif/formal/run_formal.sh` | 3/3 proved: host_spi (depth 6), engine (3), core (2) | 118 s |
| Coverage (Verilator) | `bash verif/coverage/run_coverage.sh` | branch 100 % (core, engine); line 100 % core, 99.1 % engine (line 456); toggle 96.7 % core, 94.9 % engine, 96.1 % debug port | 131 s |
| Lint | `verilator --lint-only -Wall -Wno-DECLFILENAME ...` | clean (only `DECLFILENAME`: the template file name `project.v`) | - |
| sigrok decoding | `python3 verif/sigrok/run_sigrok.py` | 23 of 25 matched, 2 decoder limits, 0 failed | 284 s |

One command for all of the above: `bash verif/baseline/run_baseline.sh` (`RUN_COVERAGE=1 RUN_SIGROK=1` for the slow ones; plain `COVERAGE` would switch on cocotb's Python coverage).

Not re-run in Step 0:
- **Mutation testing** (`verif/mutation/mutate.py`, several hours on 2 cores). Committed result: 180 of 194 valid mutants killed (92.8 %), `verif/mutation/results.json`. Re-run at the end of implementation (regression stage R2).
- **Third-party I2C RTL check** (`verif/i2c_rtl`): not reproducible from the repository. Only its `Makefile` is tracked; `tb_i2c.v` and `test_i2c_rtl.py` are missing, and the OpenCores sources are deliberately not redistributed.

## Implementation (CI run 47978502356, LibreLane 3.1.0.dev8)

Synthesis (Yosys 0.70, `28ba3cb9`):

| Item | Value |
|---|---|
| Cells | 38,157 |
| Area | 511,921.85 µm², of which sequential 154,608.65 µm² (30.2 %) |
| Flip-flops | 3,156 `sg13cmos5l_dfrbpq_1`, each with one `sg13cmos5l_tiehi` (3,156 tie cells, 22.9k µm²: the async reset pin is tied off because the design uses synchronous reset) |
| Largest groups | 7,725 buf_1, 3,186 o21ai_1, 3,120 nand2_1, 2,619 nor2_1, 2,472 mux2_1, 1,769 a21oi_1, 777 mux4_1 |

Place and route:

| Item | Value |
|---|---|
| Die / core | 1724.16 x 710.64 µm (8x4 tiles) / core area 1,208,172.67 µm² |
| Placement density target | 60 % (`PL_TARGET_DENSITY_PCT`) |
| Final std-cell area (no fill) | 579,740.72 µm² in 42,574 cells, **utilisation 47.98 %** (DPL reports 47.9 %) |
| Final cell mix | 24,008 combinational, 3,156 sequential, 10,271 buffers, 3,594 timing-repair buffers, 517 clock buffers, 722 + 7 inverters, 299 antenna diodes, 72,888 fill |
| Global routing | 50.83 % usage; overflow 273 (Metal3 272) at global route, resolved in detailed routing |
| Detailed routing | 0 DRC violations after the 3rd antenna-repair pass; wire length 2,505,805 µm |
| Signoff | Magic DRC clean, Netgen LVS clean (1.5.331), precheck passed, gate-level test 4/4 |

Routed STA (OpenROAD post-PnR, 3 corners, `CLOCK_PERIOD` 33.333 ns):

| Corner | Setup violations | Hold violations | Max cap violations | Max slew violations |
|---|---|---|---|---|
| nom_fast_1p32V_m40C | 0 | 0 | 81 | 0 |
| nom_slow_1p08V_125C | 0 | 0 | 78 | >= 10 (cell truncated in the log) |
| nom_typ_1p20V_25C | 0 | 0 | 79 | 8 |

**Exact WNS/TNS per corner are not in this record.** LibreLane prints its STA table at
80 columns in the CI log, which cuts the slack values, and the full reports are only in the
`GDS_logs` artifact (`runs/wokwi/55-openroad-stapostpnr/`, `runs/wokwi/final/metrics.json`),
which could not be downloaded from the session that made this record. To complete it:

    gh run download 47978502356 -R hashinisraq/tt-protocol-emulator -n GDS_logs -D gds_logs

The README numbers (44.3 %, 38,655 cells, 3,105 flip-flops, 2.8 m, slacks +20.5/+16.2/+6.4 ns)
do not match this run and are from an earlier run; they stay unverified until the artifact
is read.

**Toolchain moved after this record.** The tt-gds-action tag `ttihp27a` was moved upstream
(action `c3bc88b` -> `715292c`, LibreLane 3.1.0.dev8 -> 3.1.0rc1, Yosys 0.70 -> 0.71, same PDK).
A re-run of this same commit (CI run 48361191246, tag `baseline-step0`) with the new tools gives
47.76 % utilisation, 42,134 cells, 0 setup/hold violations, worst setup slack +24.60 / +11.90 /
+19.82 ns (fast / slow / typ); it is the like-for-like reference for later steps
(docs/ppa_plan.md). To reproduce the original numbers exactly, the action must be pinned to
`c3bc88b5690120c76e1dbd802544452cd36fa40c`.

## Configuration and constraints

- `src/config.json`: `CLOCK_PERIOD` 33.333, `PL_TARGET_DENSITY_PCT` 60, `RUN_CTS` 1, IHP IO pad
  cells excluded, hold margins 0.1 / 0.05 ns, linter on.
- SDC: LibreLane default `librelane/scripts/base.sdc` (no project SDC).
- `info.yaml`: 8x4 tiles, top `tt_um_hashinisraq_protoemu`, `clock_hz` 60000000 (**does not
  match the 30 MHz sign-off; known, to be fixed with the implementation**).

## Tool versions

CI (GDS): `TinyTapeout/tt-gds-action@ttihp27a` (`c3bc88b5`), tt-support-tools `79afbe46`,
LibreLane `3.1.0.dev8` (container `ghcr.io/librelane/librelane:3.1.0.dev8`), Yosys 0.70
(`28ba3cb9`), Magic 8.3 rev 706, Netgen 1.5.331, KLayout 0.29.12 (precheck), PDK
`ihp-sg13cmos5l` via ciel, IHP-sg13 version `e73adb4045731ddec21634146d536380057f6a26`.

Local regression: Ubuntu 24.04.5, Python 3.13.18, cocotb 2.1.0, pytest 8.4.2, Icarus Verilog
12.0, Yosys 0.71 (YoWASP `b4c586fd3`), z3 5.5.0 (pip `z3-solver`), Verilator 5.020, node
22.23.5, sigrok-cli 0.7.2.

**z3 note:** with the distribution z3 4.8.12 the engine proof dies with a broken pipe (a
solver crash, not a counterexample). Use a recent z3.

## Baseline findings (nothing fixed in Step 0)

1. Exact routed WNS/TNS not captured (artifact download needed, see above).
2. Max-cap violations in all corners (78-81) and max-slew violations in slow/typ, reported by
   LibreLane as warnings; the nets are not yet identified.
3. Post-route utilisation is 47.98 %, not 44.3 % as in the README. The PPA headroom
   estimates in the frozen spec were based on 44.3 %; with the same added cells the expected
   result is about 50-51 %.
4. `info.yaml` `clock_hz` (60 MHz) does not match the 30 MHz sign-off. Fixed after the
   baseline in a separate configuration commit (`clock_hz` 30000000, top-level testbench clock
   33.334 ns); the tag `baseline-step0` keeps the original configuration.
5. `verif/formal/run_formal.sh` and `verif/coverage/run_coverage.sh` are not executable in
   git (mode 100644); run them with `bash`.
6. `verif/i2c_rtl` cannot run from the repository (testbench files not tracked).
7. sigrok outputs embed the absolute checkout path in their first line, so every run on
   another machine shows a diff in `verif/sigrok/out/`.
8. Formal needs a recent z3 (4.8.12 crashes on the engine proof).
