# Experiment 1: GRT_RESIZER_HOLD_SLACK_MARGIN 0.05 -> 0.10 (fef2883, run 48933327121): INVALID

Status: INVALID (not a negative result). Excluded from optimisation conclusions; kept for audit.

resolved.json confirms GRT_RESIZER_HOLD_SLACK_MARGIN = 0.1, but RUN_POST_GRT_RESIZER_TIMING = False, so
OpenROAD.ResizerTimingPostGRT (the only consumer of that margin) was skipped. The routed netlist is
byte-identical to Step 3a (da51205, run 48817588543); 233/243 metrics are identical, the 10 that differ are
runtime counters. Replaced by exp-post-grt-timing (deb9aa6).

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
| `design__instance__count__stdcell` | 43011 | 43011 | +0 |
| `design__instance__area__stdcell` | 589059 | 589059 | +0 |
| `design__instance__utilization` | 0.487562 | 0.487562 | +0 |
| `design__instance__count__class:sequential_cell` | 3231 | 3231 | +0 |
| `route__wirelength` | 2801312 | 2801312 | +0 |
| `antenna_diodes_count` | 60 | 60 | +0 |
| `route__drc_errors` | 0 | 0 | +0 |
| `route__antenna_violation__count` | 0 | 0 | +0 |
| `magic__drc_error__count` | 0 | 0 | +0 |
| `design__lvs_error__count` | 0 | 0 | +0 |

## Timing (post-route STA)

| Corner | Setup WS | Setup TNS | Setup vios | Hold WS | Hold TNS | Hold vios |
|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | +20.8177 -> +20.8177 | +0.0000 -> +0.0000 | 0 -> 0 | +0.0647 -> +0.0647 | +0.0000 -> +0.0000 | 0 -> 0 |
| nom_slow_1p08V_125C | +11.6897 -> +11.6897 | +0.0000 -> +0.0000 | 0 -> 0 | +0.6347 -> +0.6347 | +0.0000 -> +0.0000 | 0 -> 0 |
| nom_typ_1p20V_25C | +17.8166 -> +17.8166 | +0.0000 -> +0.0000 | 0 -> 0 | +0.2796 -> +0.2796 | +0.0000 -> +0.0000 | 0 -> 0 |

Worst path per corner (start -> end by RTL register / port name):

| Check | Corner | Run | Slack | Arrival | Required | Cells | Start -> end |
|---|---|---|---|---|---|---|---|
| setup | nom_fast_1p32V_m40C | ref | +20.8177 | 12.771 | 33.588 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_fast_1p32V_m40C | new | +20.8177 | 12.771 | 33.588 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_slow_1p08V_125C | ref | +11.6897 | 22.418 | 34.108 | 116 | `h_valid` -> `u_core.g_eng[1].u_eng.rx_mem[3][4]` |
| setup | nom_slow_1p08V_125C | new | +11.6897 | 22.418 | 34.108 | 116 | `h_valid` -> `u_core.g_eng[1].u_eng.rx_mem[3][4]` |
| setup | nom_typ_1p20V_25C | ref | +17.8166 | 15.944 | 33.761 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_typ_1p20V_25C | new | +17.8166 | 15.944 | 33.761 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| hold | nom_fast_1p32V_m40C | ref | +0.0647 | 1.059 | 0.994 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_fast_1p32V_m40C | new | +0.0647 | 1.059 | 0.994 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_slow_1p08V_125C | ref | +0.6347 | 2.089 | 1.454 | 34 | `u_core.g_eng[1].u_eng.cfg[9][3]` -> `u_core.g_eng[1].u_eng.cfg[9][3]` |
| hold | nom_slow_1p08V_125C | new | +0.6347 | 2.089 | 1.454 | 34 | `u_core.g_eng[1].u_eng.cfg[9][3]` -> `u_core.g_eng[1].u_eng.cfg[9][3]` |
| hold | nom_typ_1p20V_25C | ref | +0.2796 | 1.511 | 1.232 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_typ_1p20V_25C | new | +0.2796 | 1.511 | 1.232 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |

## Design-rule violations (max slew / cap / fanout)

| Corner | Check | Pins ref -> new | Logical nets ref -> new | Unchanged | New | Fixed | New touching new-only flops |
|---|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | cap | 178 -> 178 | 41 -> 41 | 41 | 0 | 0 | 0 |
| nom_fast_1p32V_m40C | slew | 2 -> 2 | 1 -> 1 | 1 | 0 | 0 | 0 |
| nom_fast_1p32V_m40C | fanout | 57 -> 57 | 23 -> 23 | 23 | 0 | 0 | 0 |
| nom_slow_1p08V_125C | cap | 176 -> 176 | 41 -> 41 | 41 | 0 | 0 | 0 |
| nom_slow_1p08V_125C | slew | 512 -> 512 | 61 -> 61 | 61 | 0 | 0 | 0 |
| nom_slow_1p08V_125C | fanout | 57 -> 57 | 23 -> 23 | 23 | 0 | 0 | 0 |
| nom_typ_1p20V_25C | cap | 177 -> 177 | 41 -> 41 | 41 | 0 | 0 | 0 |
| nom_typ_1p20V_25C | slew | 48 -> 48 | 17 -> 17 | 17 | 0 | 0 | 0 |
| nom_typ_1p20V_25C | fanout | 57 -> 57 | 23 -> 23 | 23 | 0 | 0 | 0 |

### nom_fast_1p32V_m40C

**max cap**

- unchanged (41):
  - `h_data[1]` (14 pins)
  - `h_data[2]` (13 pins)
  - `h_data[3]` (12 pins)
  - `h_data[4]` (11 pins)
  - `h_data[7]` (11 pins)
  - `h_data[6]` (11 pins)
  - `h_data[0]` (10 pins)
  - `h_data[9]` (10 pins)
  - `h_data[10]` (9 pins)
  - `h_data[5]` (9 pins)
  - `h_data[8]` (9 pins)
  - `h_data[12]` (6 pins)
  - `h_data[14]` (6 pins)
  - `h_data[11]` (5 pins)
  - `rst_n` (5 pins)
  - `h_data[13]` (4 pins)
  - `h_data[15]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (3 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- unchanged (1):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)

**max fanout**

- unchanged (23):
  - `h_data[3]` (5 pins)
  - `h_data[1]` (5 pins)
  - `h_data[4]` (5 pins)
  - `h_data[15]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[6]` (4 pins)
  - `h_data[8]` (4 pins)
  - `h_data[2]` (2 pins)
  - `h_data[11]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (2 pins)
  - `h_data[14]` (2 pins)
  - `h_data[13]` (2 pins)
  - `h_data[12]` (2 pins)
  - `h_data[9]` (2 pins)
  - `rst_n` (2 pins)
  - `h_data[5]` (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)
  - `h_data[0]` (1 pins)

### nom_slow_1p08V_125C

**max cap**

- unchanged (41):
  - `h_data[1]` (14 pins)
  - `h_data[2]` (13 pins)
  - `h_data[3]` (12 pins)
  - `h_data[4]` (11 pins)
  - `h_data[7]` (11 pins)
  - `h_data[6]` (11 pins)
  - `h_data[0]` (10 pins)
  - `h_data[9]` (10 pins)
  - `h_data[5]` (9 pins)
  - `h_data[8]` (9 pins)
  - `h_data[10]` (8 pins)
  - `h_data[14]` (6 pins)
  - `h_data[11]` (5 pins)
  - `h_data[12]` (5 pins)
  - `rst_n` (5 pins)
  - `h_data[13]` (4 pins)
  - `h_data[15]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (3 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)

**max slew**

- unchanged (61):
  - `h_data[4]` (42 pins)
  - `h_data[7]` (34 pins)
  - `h_data[2]` (33 pins)
  - `h_data[3]` (31 pins)
  - `h_data[10]` (29 pins)
  - `h_data[12]` (28 pins)
  - `h_data[13]` (28 pins)
  - `h_data[14]` (28 pins)
  - `h_data[8]` (25 pins)
  - `h_data[6]` (21 pins)
  - `h_data[0]` (20 pins)
  - `h_data[15]` (18 pins)
  - `h_data[5]` (18 pins)
  - `h_data[1]` (16 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (13 pins)
  - `h_data[11]` (10 pins)
  - `rst_n` (10 pins)
  - `h_data[9]` (10 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +242] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +275] (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +555] -> [u_core.g_eng[1].u_eng.rx_mem[0][1], u_core.g_eng[1].u_eng.rx_mem[1][1], u_core.g_eng[1].u_eng.rx_mem[2][1] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +583] -> [u_core.g_eng[1].u_eng.rx_mem[0][5], u_core.g_eng[1].u_eng.rx_mem[1][5], u_core.g_eng[1].u_eng.rx_mem[2][5] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +601] -> [u_core.g_eng[1].u_eng.rx_mem[0][11], u_core.g_eng[1].u_eng.rx_mem[1][11], u_core.g_eng[1].u_eng.rx_mem[2][11] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +600] -> [u_core.g_eng[1].u_eng.rx_mem[0][10], u_core.g_eng[1].u_eng.rx_mem[1][10], u_core.g_eng[1].u_eng.rx_mem[2][10] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +598] -> [u_core.g_eng[1].u_eng.rx_mem[0][8], u_core.g_eng[1].u_eng.rx_mem[1][8], u_core.g_eng[1].u_eng.rx_mem[2][8] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +262] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +259] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[131], u_core.dbg_flat[136], u_core.dbg_flat[145] +130] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[138], u_core.dbg_flat[143], u_core.dbg_flat[154] +117] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +640] -> [-] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[39], u_core.e_oe_val[39], u_core.e_out_own[39] +2] (2 pins)
  - logic [u_core.dbg_flat[335], u_core.dbg_flat[336], u_core.dbg_flat[337] +52] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +646] -> [u_core.e_oe_val[39], u_core.e_out_val[39]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +562] -> [u_core.g_eng[1].u_eng.rx_mem[0][2], u_core.g_eng[1].u_eng.rx_mem[1][2], u_core.g_eng[1].u_eng.rx_mem[2][2] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[33], u_core.e_oe_val[33], u_core.e_out_own[33] +2] (2 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +2] (2 pins)
  - logic [u_core.g_eng[2].u_eng.acc[0], u_core.g_eng[2].u_eng.acc[1], u_core.g_eng[2].u_eng.acc[2] +7] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +348] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +490] -> [u_core.g_eng[0].u_eng.tx_mem[0][0], u_core.g_eng[0].u_eng.tx_mem[0][10], u_core.g_eng[0].u_eng.tx_mem[0][11] +61] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[0].u_eng.rx_mem[0][12], u_core.g_eng[0].u_eng.rx_mem[1][12], u_core.g_eng[0].u_eng.rx_mem[2][12] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[16], u_core.e_oe_val[16], u_core.e_out_own[16] +2] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +35] -> [u_spi.rd_latch[11]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[17], u_core.e_oe_val[17], u_core.e_out_own[17] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +41] -> [u_spi.rd_latch[8]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[0].u_eng.rx_mem[0][4], u_core.g_eng[0].u_eng.rx_mem[1][4], u_core.g_eng[0].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[0].u_eng.rx_mem[0][6], u_core.g_eng[0].u_eng.rx_mem[1][6], u_core.g_eng[0].u_eng.rx_mem[2][6] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +601] -> [u_core.g_eng[0].u_eng.rx_mem[0][11], u_core.g_eng[0].u_eng.rx_mem[1][11], u_core.g_eng[0].u_eng.rx_mem[2][11] +1] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +25] -> [u_spi.rd_latch[15]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[0].u_eng.rx_mem[0][9], u_core.g_eng[0].u_eng.rx_mem[1][9], u_core.g_eng[0].u_eng.rx_mem[2][9] +1] (2 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[129], u_core.dbg_flat[134], u_core.dbg_flat[147] +142] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[132], u_core.dbg_flat[181], u_core.dbg_flat[182] +27] (1 pins)

**max fanout**

- unchanged (23):
  - `h_data[3]` (5 pins)
  - `h_data[1]` (5 pins)
  - `h_data[4]` (5 pins)
  - `h_data[15]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[6]` (4 pins)
  - `h_data[8]` (4 pins)
  - `h_data[2]` (2 pins)
  - `h_data[11]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (2 pins)
  - `h_data[14]` (2 pins)
  - `h_data[13]` (2 pins)
  - `h_data[12]` (2 pins)
  - `h_data[9]` (2 pins)
  - `rst_n` (2 pins)
  - `h_data[5]` (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)
  - `h_data[0]` (1 pins)

### nom_typ_1p20V_25C

**max cap**

- unchanged (41):
  - `h_data[1]` (14 pins)
  - `h_data[2]` (13 pins)
  - `h_data[3]` (12 pins)
  - `h_data[4]` (11 pins)
  - `h_data[7]` (11 pins)
  - `h_data[6]` (11 pins)
  - `h_data[0]` (10 pins)
  - `h_data[9]` (10 pins)
  - `h_data[10]` (9 pins)
  - `h_data[5]` (9 pins)
  - `h_data[8]` (9 pins)
  - `h_data[14]` (6 pins)
  - `h_data[11]` (5 pins)
  - `h_data[12]` (5 pins)
  - `rst_n` (5 pins)
  - `h_data[13]` (4 pins)
  - `h_data[15]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (3 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)

**max slew**

- unchanged (17):
  - `h_data[4]` (7 pins)
  - `h_data[12]` (7 pins)
  - `h_data[2]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +640] -> [-] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[39], u_core.e_oe_val[39], u_core.e_out_own[39] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (2 pins)
  - logic [u_core.dbg_flat[335], u_core.dbg_flat[336], u_core.dbg_flat[337] +52] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +646] -> [u_core.e_oe_val[39], u_core.e_out_val[39]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +555] -> [u_core.g_eng[1].u_eng.rx_mem[0][1], u_core.g_eng[1].u_eng.rx_mem[1][1], u_core.g_eng[1].u_eng.rx_mem[2][1] +1] (2 pins)

**max fanout**

- unchanged (23):
  - `h_data[3]` (5 pins)
  - `h_data[1]` (5 pins)
  - `h_data[4]` (5 pins)
  - `h_data[15]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[6]` (4 pins)
  - `h_data[8]` (4 pins)
  - `h_data[2]` (2 pins)
  - `h_data[11]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (2 pins)
  - `h_data[14]` (2 pins)
  - `h_data[13]` (2 pins)
  - `h_data[12]` (2 pins)
  - `h_data[9]` (2 pins)
  - `rst_n` (2 pins)
  - `h_data[5]` (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)
  - `h_data[0]` (1 pins)
