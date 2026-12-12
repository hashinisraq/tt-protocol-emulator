# Experiment 3: RUN_POST_GRT_RESIZER_TIMING true with GRT hold margin 0.10 (deb9aa6, run 48950982875) vs Step 3a (da51205, run 48817588543)

Status: VALID; structural hold improvement; PREFERRED CANDIDATE for the M5 final physical configuration
(decided Dec 12). Config-only, branch exp-post-grt-timing, not merged. The Step 3a reference (run 48817588543) and
the main configuration are unchanged.

Trade-offs, kept explicit: setup slack -0.09 / -0.26 / -0.09 ns (fast / typ / slow), max slew violations 512 -> 531,
max fanout violations 57 -> 75. Not an unconditional physical improvement.

The +0.1024 ns fast-corner hold slack is the result achieved in this run. It is not a guaranteed 0.10 ns final hold
margin. In M5 the configuration is rerun on the integrated design (IRQ, timestamp) and compared with the default
configuration, including whether the higher slew / fanout counts cause sign-off problems.

## Evidence that the step ran and used the margin

- resolved.json differs from Step 3a in exactly two keys: GRT_RESIZER_HOLD_SLACK_MARGIN 0.05 -> 0.1 and
  RUN_POST_GRT_RESIZER_TIMING False -> True.
- flow.log line 137: "Running 'OpenROAD.ResizerTimingPostGRT' at 'runs/wokwi/43-openroad-resizertimingpostgrt'".
- The step's config.json holds GRT_RESIZER_HOLD_SLACK_MARGIN 0.1. Its log
  (43-openroad-resizertimingpostgrt/openroad-resizertimingpostgrt.log) shows:

```
+ repair_timing -verbose -setup -setup_margin 0.025000000000000001387778780781445675529539585113525390625 -max_buffer_percent 50.0
[INFO RSZ-0100] Repair move sequence: UnbufferMove SizeUpMove SwapPinsMove BufferMove CloneMove SplitLoadMove 
[INFO RSZ-0098] No setup violations found
+ repair_timing -verbose -hold -setup_margin 0.025000000000000001387778780781445675529539585113525390625 -hold_margin 0.1 -max_buffer_percent 50.0
[INFO RSZ-0046] Found 18 endpoints with hold violations.
Iteration | Resized | Buffers | Cloned Gates |   Area   |   WNS   |   TNS   | Endpoint
--------------------------------------------------------------------------------------
        0 |       0 |       0 |            0 |    +0.0% |   0.018 |   0.000 | _68075_/D
       10 |       0 |       7 |            0 |    +0.0% |   0.065 |   0.000 | _67607_/D
    final |       0 |      11 |            0 |    +0.0% |   0.104 |   0.000 | _67700_/D
--------------------------------------------------------------------------------------
[INFO RSZ-0032] Inserted 11 hold buffers.
[INFO RSZ-0506] Runtime: 2.27s
```

So the hold repair ran with -hold_margin 0.1. Against that margin it found 18 endpoints, and it inserted 11 hold buffers
(timing_repair_buffer count 3743 -> 3754; no resizes, no clones). The setup repair found nothing to do. The
post-GRT estimate after repair is a worst hold of +0.104 ns against the 0.1 ns target.

## Sign-off result (post-route STA, all corners)

- Fast-corner worst hold slack: +0.0647 -> +0.1024 ns. Every endpoint's hold slack is at least the worst slack,
  so the former worst path u_spi.rx_sr[11] -> h_data[12] is now at least +0.102 ns. The 0.10 ns target is met at
  sign-off in this run, but that was not guaranteed by the setting.
- The new fast-corner worst hold path is eng0.x[0] -> eng0.x[3].
- Typical hold slack: +0.280 -> +0.289 ns. Slow hold slack: +0.635 -> +0.618 ns.
- Setup slack: fast +20.82 -> +20.73 ns, typ +17.82 -> +17.56 ns, slow +11.69 -> +11.60 ns. No setup or hold
  violations at any corner.
- Cells: 43011 -> 43078 (+67 = 11 hold buffers + 56 antenna diodes).
  Area: 589059 -> 589544 um^2. Utilisation: 48.76 % -> 48.80 %.
- Wire length: global route 4.124 -> 4.095 m, detailed route 2.801 -> 2.778 m.
- Worst-corner violation counts: max cap 178 -> 160, max slew (slow) 512 -> 531, max fanout 57 -> 75.
- DRC 0, LVS 0, antenna 0, route DRC 0. Jobs gds, precheck, gl_test and viewer all succeeded on deb9aa6.

Full comparison below (verif/ppa/routed_compare.py).

## Provenance

| | Reference | New |
|---|---|---|
| LibreLane (resolved.json) | 3.1.0rc1 | 3.1.0rc1 |
| DESIGN_NAME | tt_um_hashinisraq_protoemu | tt_um_hashinisraq_protoemu |
| PDK | ihp-sg13cmos5l | ihp-sg13cmos5l |
| STD_CELL_LIBRARY | sg13cmos5l_stdcell | sg13cmos5l_stdcell |
| CLOCK_PERIOD | 33.333 | 33.333 |
| PL_TARGET_DENSITY_PCT | 60 | 60 |
| Flip-flops (netlist) | 3231 | 3231 |
| Flip-flops only in this run | - | - |

## Area

| Metric | Reference | New | Delta |
|---|---|---|---|
| `design__instance__count__stdcell` | 43011 | 43078 | +67 |
| `design__instance__area__stdcell` | 589059 | 589544 | +485 |
| `design__instance__utilization` | 0.487562 | 0.487963 | +0.000401 |
| `design__instance__count__class:sequential_cell` | 3231 | 3231 | +0 |
| `route__wirelength` | 2801312 | 2778114 | -2.32e+04 |
| `antenna_diodes_count` | 60 | 116 | +56 |
| `route__drc_errors` | 0 | 0 | +0 |
| `route__antenna_violation__count` | 0 | 0 | +0 |
| `magic__drc_error__count` | 0 | 0 | +0 |
| `design__lvs_error__count` | 0 | 0 | +0 |

## Timing (post-route STA)

| Corner | Setup WS | Setup TNS | Setup vios | Hold WS | Hold TNS | Hold vios |
|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | +20.8177 -> +20.7295 | +0.0000 -> +0.0000 | 0 -> 0 | +0.0647 -> +0.1024 | +0.0000 -> +0.0000 | 0 -> 0 |
| nom_slow_1p08V_125C | +11.6897 -> +11.6039 | +0.0000 -> +0.0000 | 0 -> 0 | +0.6347 -> +0.6183 | +0.0000 -> +0.0000 | 0 -> 0 |
| nom_typ_1p20V_25C | +17.8166 -> +17.5590 | +0.0000 -> +0.0000 | 0 -> 0 | +0.2796 -> +0.2893 | +0.0000 -> +0.0000 | 0 -> 0 |

Worst path per corner (start -> end by RTL register / port name):

| Check | Corner | Run | Slack | Arrival | Required | Cells | Start -> end |
|---|---|---|---|---|---|---|---|
| setup | nom_fast_1p32V_m40C | ref | +20.8177 | 12.771 | 33.588 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_fast_1p32V_m40C | new | +20.7295 | 12.979 | 33.709 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][13]` |
| setup | nom_slow_1p08V_125C | ref | +11.6897 | 22.418 | 34.108 | 116 | `h_valid` -> `u_core.g_eng[1].u_eng.rx_mem[3][4]` |
| setup | nom_slow_1p08V_125C | new | +11.6039 | 22.633 | 34.237 | 116 | `h_valid` -> `u_core.g_eng[1].u_eng.rx_mem[1][8]` |
| setup | nom_typ_1p20V_25C | ref | +17.8166 | 15.944 | 33.761 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_typ_1p20V_25C | new | +17.5590 | 16.332 | 33.891 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][13]` |
| hold | nom_fast_1p32V_m40C | ref | +0.0647 | 1.059 | 0.994 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_fast_1p32V_m40C | new | +0.1024 | 1.141 | 1.039 | 36 | `eng0.x[0]` -> `eng0.x[3]` |
| hold | nom_slow_1p08V_125C | ref | +0.6347 | 2.089 | 1.454 | 34 | `u_core.g_eng[1].u_eng.cfg[9][3]` -> `u_core.g_eng[1].u_eng.cfg[9][3]` |
| hold | nom_slow_1p08V_125C | new | +0.6183 | 2.242 | 1.624 | 28 | `u_core.sync1[0]` -> `u_core.g_eng[0].u_eng.pins_in[0]` |
| hold | nom_typ_1p20V_25C | ref | +0.2796 | 1.511 | 1.232 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_typ_1p20V_25C | new | +0.2893 | 1.513 | 1.224 | 28 | `u_core.sync1[0]` -> `u_core.g_eng[0].u_eng.pins_in[0]` |

## Design-rule violations (max slew / cap / fanout)

| Corner | Check | Pins ref -> new | Logical nets ref -> new | Unchanged | New | Fixed | New touching new-only flops |
|---|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | cap | 178 -> 160 | 41 -> 36 | 28 | 8 | 13 | 0 |
| nom_fast_1p32V_m40C | slew | 2 -> 0 | 1 -> 0 | 0 | 0 | 1 | 0 |
| nom_fast_1p32V_m40C | fanout | 57 -> 75 | 23 -> 25 | 20 | 5 | 3 | 0 |
| nom_slow_1p08V_125C | cap | 176 -> 157 | 41 -> 35 | 28 | 7 | 13 | 0 |
| nom_slow_1p08V_125C | slew | 512 -> 531 | 61 -> 56 | 50 | 6 | 11 | 0 |
| nom_slow_1p08V_125C | fanout | 57 -> 75 | 23 -> 25 | 20 | 5 | 3 | 0 |
| nom_typ_1p20V_25C | cap | 177 -> 159 | 41 -> 36 | 28 | 8 | 13 | 0 |
| nom_typ_1p20V_25C | slew | 48 -> 31 | 17 -> 12 | 7 | 5 | 10 | 0 |
| nom_typ_1p20V_25C | fanout | 57 -> 75 | 23 -> 25 | 20 | 5 | 3 | 0 |

### nom_fast_1p32V_m40C

**max cap**

- unchanged (28):
  - `h_data[2]` (13 pins)
  - `h_data[0]` (11 pins)
  - `h_data[10]` (10 pins)
  - `h_data[4]` (10 pins)
  - `h_data[8]` (9 pins)
  - `h_data[7]` (9 pins)
  - `h_data[5]` (9 pins)
  - `h_data[6]` (9 pins)
  - `h_data[1]` (8 pins)
  - `h_data[9]` (8 pins)
  - `h_data[3]` (8 pins)
  - `h_data[15]` (7 pins)
  - `h_data[13]` (6 pins)
  - `h_data[11]` (6 pins)
  - `h_data[12]` (5 pins)
  - `rst_n` (5 pins)
  - `h_data[14]` (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
- new (8):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.imem[22][0], u_core.g_eng[1].u_eng.imem[22][10], u_core.g_eng[1].u_eng.imem[22][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[2].u_eng.imem[20][0], u_core.g_eng[2].u_eng.imem[20][10], u_core.g_eng[2].u_eng.imem[20][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[20][0], u_core.g_eng[0].u_eng.imem[20][10], u_core.g_eng[0].u_eng.imem[20][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[18][0], u_core.g_eng[0].u_eng.imem[18][10], u_core.g_eng[0].u_eng.imem[18][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [u_core.dbg_flat[218], u_core.dbg_flat[219], u_core.dbg_flat[220] +12] -> [u_core.dbg_flat[139], u_core.dbg_flat[142], u_core.dbg_flat[155] +111] (1 pins)
- fixed (13):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- fixed (1):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)

**max fanout**

- unchanged (20):
  - `h_data[3]` (8 pins)
  - `h_data[1]` (7 pins)
  - `h_data[8]` (6 pins)
  - `h_data[4]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[14]` (5 pins)
  - `h_data[6]` (4 pins)
  - `h_data[15]` (4 pins)
  - `h_data[11]` (3 pins)
  - `h_data[5]` (3 pins)
  - `h_data[12]` (3 pins)
  - `h_data[0]` (3 pins)
  - `h_data[9]` (3 pins)
  - `h_data[2]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (2 pins)
  - `h_data[13]` (2 pins)
  - `rst_n` (2 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
- new (5):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - `h_data[7]` (1 pins)
- fixed (3):
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)

### nom_slow_1p08V_125C

**max cap**

- unchanged (28):
  - `h_data[2]` (12 pins)
  - `h_data[0]` (11 pins)
  - `h_data[4]` (10 pins)
  - `h_data[10]` (9 pins)
  - `h_data[8]` (9 pins)
  - `h_data[7]` (9 pins)
  - `h_data[5]` (9 pins)
  - `h_data[6]` (9 pins)
  - `h_data[1]` (8 pins)
  - `h_data[9]` (8 pins)
  - `h_data[3]` (8 pins)
  - `h_data[15]` (7 pins)
  - `h_data[13]` (6 pins)
  - `h_data[11]` (6 pins)
  - `h_data[12]` (5 pins)
  - `rst_n` (5 pins)
  - `h_data[14]` (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
- new (7):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.imem[22][0], u_core.g_eng[1].u_eng.imem[22][10], u_core.g_eng[1].u_eng.imem[22][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[20][0], u_core.g_eng[0].u_eng.imem[20][10], u_core.g_eng[0].u_eng.imem[20][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[2].u_eng.imem[20][0], u_core.g_eng[2].u_eng.imem[20][10], u_core.g_eng[2].u_eng.imem[20][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[18][0], u_core.g_eng[0].u_eng.imem[18][10], u_core.g_eng[0].u_eng.imem[18][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
- fixed (13):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- unchanged (50):
  - `h_data[8]` (54 pins)
  - `h_data[2]` (42 pins)
  - `h_data[1]` (40 pins)
  - `h_data[4]` (37 pins)
  - `h_data[11]` (34 pins)
  - `h_data[7]` (33 pins)
  - `rst_n` (27 pins)
  - `h_data[0]` (24 pins)
  - `h_data[6]` (24 pins)
  - `h_data[15]` (22 pins)
  - `h_data[10]` (20 pins)
  - `h_data[5]` (20 pins)
  - `h_data[12]` (19 pins)
  - `h_data[9]` (18 pins)
  - `h_data[13]` (10 pins)
  - `h_data[14]` (10 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +242] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +275] (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +583] -> [u_core.g_eng[1].u_eng.rx_mem[0][5], u_core.g_eng[1].u_eng.rx_mem[1][5], u_core.g_eng[1].u_eng.rx_mem[2][5] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +598] -> [u_core.g_eng[1].u_eng.rx_mem[0][8], u_core.g_eng[1].u_eng.rx_mem[1][8], u_core.g_eng[1].u_eng.rx_mem[2][8] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +555] -> [u_core.g_eng[1].u_eng.rx_mem[0][1], u_core.g_eng[1].u_eng.rx_mem[1][1], u_core.g_eng[1].u_eng.rx_mem[2][1] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +600] -> [u_core.g_eng[1].u_eng.rx_mem[0][10], u_core.g_eng[1].u_eng.rx_mem[1][10], u_core.g_eng[1].u_eng.rx_mem[2][10] +1] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[131], u_core.dbg_flat[136], u_core.dbg_flat[145] +130] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[129], u_core.dbg_flat[134], u_core.dbg_flat[147] +142] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[138], u_core.dbg_flat[143], u_core.dbg_flat[154] +117] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +601] -> [u_core.g_eng[1].u_eng.rx_mem[0][11], u_core.g_eng[1].u_eng.rx_mem[1][11], u_core.g_eng[1].u_eng.rx_mem[2][11] +1] (3 pins)
  - logic [u_core.dbg_flat[335], u_core.dbg_flat[336], u_core.dbg_flat[337] +52] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +640] -> [-] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[39], u_core.e_oe_val[39], u_core.e_out_own[39] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +562] -> [u_core.g_eng[1].u_eng.rx_mem[0][2], u_core.g_eng[1].u_eng.rx_mem[1][2], u_core.g_eng[1].u_eng.rx_mem[2][2] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[17], u_core.e_oe_val[17], u_core.e_out_own[17] +2] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +41] -> [u_spi.rd_latch[8]] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +25] -> [u_spi.rd_latch[15]] (2 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +490] -> [u_core.g_eng[0].u_eng.tx_mem[0][0], u_core.g_eng[0].u_eng.tx_mem[0][10], u_core.g_eng[0].u_eng.tx_mem[0][11] +61] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[16], u_core.e_oe_val[16], u_core.e_out_own[16] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[0].u_eng.rx_mem[0][6], u_core.g_eng[0].u_eng.rx_mem[1][6], u_core.g_eng[0].u_eng.rx_mem[2][6] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[33], u_core.e_oe_val[33], u_core.e_out_own[33] +2] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +35] -> [u_spi.rd_latch[11]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (1 pins)
  - `h_data[3]` (1 pins)
- new (6):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (5 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +59] -> [u_spi.rd_latch[1]] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +29] -> [u_spi.rd_latch[14]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[0].u_eng.rx_mem[0][13], u_core.g_eng[0].u_eng.rx_mem[1][13], u_core.g_eng[0].u_eng.rx_mem[2][13] +1] (2 pins)
- fixed (11):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +262] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +259] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +646] -> [u_core.e_oe_val[39], u_core.e_out_val[39]] (2 pins)
  - logic [u_core.g_eng[2].u_eng.acc[0], u_core.g_eng[2].u_eng.acc[1], u_core.g_eng[2].u_eng.acc[2] +7] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +348] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[0].u_eng.rx_mem[0][12], u_core.g_eng[0].u_eng.rx_mem[1][12], u_core.g_eng[0].u_eng.rx_mem[2][12] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[0].u_eng.rx_mem[0][4], u_core.g_eng[0].u_eng.rx_mem[1][4], u_core.g_eng[0].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +601] -> [u_core.g_eng[0].u_eng.rx_mem[0][11], u_core.g_eng[0].u_eng.rx_mem[1][11], u_core.g_eng[0].u_eng.rx_mem[2][11] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[0].u_eng.rx_mem[0][9], u_core.g_eng[0].u_eng.rx_mem[1][9], u_core.g_eng[0].u_eng.rx_mem[2][9] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[132], u_core.dbg_flat[181], u_core.dbg_flat[182] +27] (1 pins)

**max fanout**

- unchanged (20):
  - `h_data[3]` (8 pins)
  - `h_data[1]` (7 pins)
  - `h_data[8]` (6 pins)
  - `h_data[4]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[14]` (5 pins)
  - `h_data[6]` (4 pins)
  - `h_data[15]` (4 pins)
  - `h_data[11]` (3 pins)
  - `h_data[5]` (3 pins)
  - `h_data[12]` (3 pins)
  - `h_data[0]` (3 pins)
  - `h_data[9]` (3 pins)
  - `h_data[2]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (2 pins)
  - `h_data[13]` (2 pins)
  - `rst_n` (2 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
- new (5):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - `h_data[7]` (1 pins)
- fixed (3):
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)

### nom_typ_1p20V_25C

**max cap**

- unchanged (28):
  - `h_data[2]` (12 pins)
  - `h_data[0]` (11 pins)
  - `h_data[10]` (10 pins)
  - `h_data[4]` (10 pins)
  - `h_data[8]` (9 pins)
  - `h_data[7]` (9 pins)
  - `h_data[5]` (9 pins)
  - `h_data[6]` (9 pins)
  - `h_data[1]` (8 pins)
  - `h_data[9]` (8 pins)
  - `h_data[3]` (8 pins)
  - `h_data[15]` (7 pins)
  - `h_data[13]` (6 pins)
  - `h_data[11]` (6 pins)
  - `h_data[12]` (5 pins)
  - `rst_n` (5 pins)
  - `h_data[14]` (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
- new (8):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.imem[22][0], u_core.g_eng[1].u_eng.imem[22][10], u_core.g_eng[1].u_eng.imem[22][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[20][0], u_core.g_eng[0].u_eng.imem[20][10], u_core.g_eng[0].u_eng.imem[20][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[2].u_eng.imem[20][0], u_core.g_eng[2].u_eng.imem[20][10], u_core.g_eng[2].u_eng.imem[20][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[18][0], u_core.g_eng[0].u_eng.imem[18][10], u_core.g_eng[0].u_eng.imem[18][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [u_core.dbg_flat[218], u_core.dbg_flat[219], u_core.dbg_flat[220] +12] -> [u_core.dbg_flat[139], u_core.dbg_flat[142], u_core.dbg_flat[155] +111] (1 pins)
- fixed (13):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- unchanged (7):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (3 pins)
  - logic [u_core.dbg_flat[335], u_core.dbg_flat[336], u_core.dbg_flat[337] +52] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +640] -> [-] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[39], u_core.e_oe_val[39], u_core.e_out_own[39] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (2 pins)
- new (5):
  - `h_data[8]` (6 pins)
  - `h_data[0]` (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (2 pins)
- fixed (10):
  - `h_data[4]` (7 pins)
  - `h_data[12]` (7 pins)
  - `h_data[2]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +646] -> [u_core.e_oe_val[39], u_core.e_out_val[39]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +555] -> [u_core.g_eng[1].u_eng.rx_mem[0][1], u_core.g_eng[1].u_eng.rx_mem[1][1], u_core.g_eng[1].u_eng.rx_mem[2][1] +1] (2 pins)

**max fanout**

- unchanged (20):
  - `h_data[3]` (8 pins)
  - `h_data[1]` (7 pins)
  - `h_data[8]` (6 pins)
  - `h_data[4]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[14]` (5 pins)
  - `h_data[6]` (4 pins)
  - `h_data[15]` (4 pins)
  - `h_data[11]` (3 pins)
  - `h_data[5]` (3 pins)
  - `h_data[12]` (3 pins)
  - `h_data[0]` (3 pins)
  - `h_data[9]` (3 pins)
  - `h_data[2]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (2 pins)
  - `h_data[13]` (2 pins)
  - `rst_n` (2 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
- new (5):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - `h_data[7]` (1 pins)
- fixed (3):
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)
