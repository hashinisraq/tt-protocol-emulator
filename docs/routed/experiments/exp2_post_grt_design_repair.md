# Experiment 2: RUN_POST_GRT_DESIGN_REPAIR (dac5813, run 48933336276) vs Step 3a (da51205, run 48817588543)

Config-only. resolved.json differs from Step 3a in exactly one key: RUN_POST_GRT_DESIGN_REPAIR False -> True.
Step executed: flow.log line 119 'OpenROAD.RepairDesignPostGRT' at runs/wokwi/41-openroad-repairdesignpostgrt
(repair_design -verbose -max_wire_length 0.0 -slew_margin 10.0 -cap_margin 10.0).
Step result: 'final | +0.0% | 0 resized | 0 buffers | 27 nets repaired'; found 9 slew and 18 cap violations
(estimated, post-GRT parasitics). Followed by detailed_placement and a GRT re-run (GRT_DESIGN_REPAIR_RUN_GRT=True).

Final netlist logic cells are identical to Step 3a: only antenna diodes (266 -> 223), decap and fill differ.
Buffer, timing-repair buffer, inverter, multi-input and sequential counts are unchanged (10374 / 3743 / 746 / 24109 / 3231).
All timing and rule-check deltas therefore come from placement legalisation and re-routing, not from repair.

Jobs: gds, gl_test, precheck, viewer all success on dac5813. DRC (magic) 0, LVS 0, antenna 0, route DRC 0.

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
| `design__instance__count__stdcell` | 43011 | 42968 | -43 |
| `design__instance__area__stdcell` | 589059 | 588825 | -234 |
| `design__instance__utilization` | 0.487562 | 0.487369 | -0.000193 |
| `design__instance__count__class:sequential_cell` | 3231 | 3231 | +0 |
| `route__wirelength` | 2801312 | 2799781 | -1531 |
| `antenna_diodes_count` | 60 | 50 | -10 |
| `route__drc_errors` | 0 | 0 | +0 |
| `route__antenna_violation__count` | 0 | 0 | +0 |
| `magic__drc_error__count` | 0 | 0 | +0 |
| `design__lvs_error__count` | 0 | 0 | +0 |

## Timing (post-route STA)

| Corner | Setup WS | Setup TNS | Setup vios | Hold WS | Hold TNS | Hold vios |
|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | +20.8177 -> +21.1720 | +0.0000 -> +0.0000 | 0 -> 0 | +0.0647 -> +0.1090 | +0.0000 -> +0.0000 | 0 -> 0 |
| nom_slow_1p08V_125C | +11.6897 -> +11.3850 | +0.0000 -> +0.0000 | 0 -> 0 | +0.6347 -> +0.6182 | +0.0000 -> +0.0000 | 0 -> 0 |
| nom_typ_1p20V_25C | +17.8166 -> +18.2651 | +0.0000 -> +0.0000 | 0 -> 0 | +0.2796 -> +0.2950 | +0.0000 -> +0.0000 | 0 -> 0 |

Worst path per corner (start -> end by RTL register / port name):

| Check | Corner | Run | Slack | Arrival | Required | Cells | Start -> end |
|---|---|---|---|---|---|---|---|
| setup | nom_fast_1p32V_m40C | ref | +20.8177 | 12.771 | 33.588 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_fast_1p32V_m40C | new | +21.1720 | 12.533 | 33.705 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_slow_1p08V_125C | ref | +11.6897 | 22.418 | 34.108 | 116 | `h_valid` -> `u_core.g_eng[1].u_eng.rx_mem[3][4]` |
| setup | nom_slow_1p08V_125C | new | +11.3850 | 22.855 | 34.240 | 116 | `h_valid` -> `u_core.g_eng[1].u_eng.rx_mem[1][8]` |
| setup | nom_typ_1p20V_25C | ref | +17.8166 | 15.944 | 33.761 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| setup | nom_typ_1p20V_25C | new | +18.2651 | 15.623 | 33.888 | 66 | `rst_n` -> `u_core.g_eng[1].u_eng.rx_mem[0][15]` |
| hold | nom_fast_1p32V_m40C | ref | +0.0647 | 1.059 | 0.994 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_fast_1p32V_m40C | new | +0.1090 | 1.094 | 0.985 | 32 | `u_spi.rx_sr[3]` -> `h_data[4]` |
| hold | nom_slow_1p08V_125C | ref | +0.6347 | 2.089 | 1.454 | 34 | `u_core.g_eng[1].u_eng.cfg[9][3]` -> `u_core.g_eng[1].u_eng.cfg[9][3]` |
| hold | nom_slow_1p08V_125C | new | +0.6182 | 2.068 | 1.450 | 34 | `u_core.g_eng[1].u_eng.cfg[9][3]` -> `u_core.g_eng[1].u_eng.cfg[9][3]` |
| hold | nom_typ_1p20V_25C | ref | +0.2796 | 1.511 | 1.232 | 32 | `u_spi.rx_sr[11]` -> `h_data[12]` |
| hold | nom_typ_1p20V_25C | new | +0.2950 | 1.513 | 1.218 | 28 | `u_core.sync1[0]` -> `u_core.g_eng[0].u_eng.pins_in[0]` |

## Design-rule violations (max slew / cap / fanout)

| Corner | Check | Pins ref -> new | Logical nets ref -> new | Unchanged | New | Fixed | New touching new-only flops |
|---|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | cap | 178 -> 175 | 41 -> 40 | 33 | 7 | 8 | 0 |
| nom_fast_1p32V_m40C | slew | 2 -> 0 | 1 -> 0 | 0 | 0 | 1 | 0 |
| nom_fast_1p32V_m40C | fanout | 57 -> 53 | 23 -> 22 | 17 | 5 | 6 | 0 |
| nom_slow_1p08V_125C | cap | 176 -> 171 | 41 -> 40 | 33 | 7 | 8 | 0 |
| nom_slow_1p08V_125C | slew | 512 -> 528 | 61 -> 59 | 52 | 7 | 9 | 0 |
| nom_slow_1p08V_125C | fanout | 57 -> 53 | 23 -> 22 | 17 | 5 | 6 | 0 |
| nom_typ_1p20V_25C | cap | 177 -> 172 | 41 -> 40 | 33 | 7 | 8 | 0 |
| nom_typ_1p20V_25C | slew | 48 -> 37 | 17 -> 17 | 11 | 6 | 6 | 0 |
| nom_typ_1p20V_25C | fanout | 57 -> 53 | 23 -> 22 | 17 | 5 | 6 | 0 |

### nom_fast_1p32V_m40C

**max cap**

- unchanged (33):
  - `h_data[0]` (12 pins)
  - `h_data[4]` (12 pins)
  - `h_data[2]` (12 pins)
  - `h_data[10]` (11 pins)
  - `h_data[7]` (11 pins)
  - `h_data[3]` (11 pins)
  - `h_data[6]` (11 pins)
  - `h_data[1]` (10 pins)
  - `h_data[9]` (10 pins)
  - `h_data[8]` (9 pins)
  - `h_data[15]` (7 pins)
  - `h_data[5]` (7 pins)
  - `h_data[12]` (7 pins)
  - `h_data[14]` (5 pins)
  - `h_data[13]` (5 pins)
  - `rst_n` (4 pins)
  - `h_data[11]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (2 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
- new (7):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.imem[16][0], u_core.g_eng[1].u_eng.imem[16][10], u_core.g_eng[1].u_eng.imem[16][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[23][0], u_core.g_eng[0].u_eng.imem[23][10], u_core.g_eng[0].u_eng.imem[23][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[19][0], u_core.g_eng[0].u_eng.imem[19][10], u_core.g_eng[0].u_eng.imem[19][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (1 pins)
  - logic [u_core.dbg_flat[93], u_core.dbg_flat[94], u_core.dbg_flat[95] +9] -> [u_core.dbg_flat[11], u_core.dbg_flat[14], u_core.dbg_flat[27] +111] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[20][0], u_core.g_eng[0].u_eng.imem[20][10], u_core.g_eng[0].u_eng.imem[20][11] +45] (1 pins)
- fixed (8):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- fixed (1):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)

**max fanout**

- unchanged (17):
  - `h_data[3]` (6 pins)
  - `h_data[0]` (6 pins)
  - `h_data[6]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[1]` (4 pins)
  - `h_data[4]` (3 pins)
  - `h_data[15]` (2 pins)
  - `h_data[14]` (2 pins)
  - `h_data[11]` (2 pins)
  - `h_data[2]` (2 pins)
  - `h_data[9]` (2 pins)
  - `h_data[12]` (2 pins)
  - `rst_n` (2 pins)
  - `h_data[5]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (1 pins)
  - `h_data[13]` (1 pins)
- new (5):
  - `h_data[7]` (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[0][0] +128] (1 pins)
  - `u_core.g_eng[0].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[2].u_eng.autopull, u_core.g_eng[2].u_eng.autopush, u_core.g_eng[2].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[2] +145] (1 pins)
- fixed (6):
  - `h_data[8]` (4 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)

### nom_slow_1p08V_125C

**max cap**

- unchanged (33):
  - `h_data[0]` (12 pins)
  - `h_data[10]` (11 pins)
  - `h_data[7]` (11 pins)
  - `h_data[4]` (11 pins)
  - `h_data[3]` (11 pins)
  - `h_data[2]` (11 pins)
  - `h_data[1]` (10 pins)
  - `h_data[6]` (10 pins)
  - `h_data[9]` (10 pins)
  - `h_data[8]` (9 pins)
  - `h_data[15]` (7 pins)
  - `h_data[5]` (7 pins)
  - `h_data[12]` (7 pins)
  - `h_data[14]` (5 pins)
  - `h_data[13]` (4 pins)
  - `rst_n` (4 pins)
  - `h_data[11]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (2 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
- new (7):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[23][0], u_core.g_eng[0].u_eng.imem[23][10], u_core.g_eng[0].u_eng.imem[23][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[19][0], u_core.g_eng[0].u_eng.imem[19][10], u_core.g_eng[0].u_eng.imem[19][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.imem[16][0], u_core.g_eng[1].u_eng.imem[16][10], u_core.g_eng[1].u_eng.imem[16][11] +13] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (1 pins)
  - logic [u_core.dbg_flat[93], u_core.dbg_flat[94], u_core.dbg_flat[95] +9] -> [u_core.dbg_flat[11], u_core.dbg_flat[14], u_core.dbg_flat[27] +111] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[20][0], u_core.g_eng[0].u_eng.imem[20][10], u_core.g_eng[0].u_eng.imem[20][11] +45] (1 pins)
- fixed (8):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- unchanged (52):
  - `h_data[8]` (36 pins)
  - `h_data[7]` (34 pins)
  - `h_data[4]` (32 pins)
  - `h_data[10]` (32 pins)
  - `h_data[2]` (31 pins)
  - `h_data[6]` (31 pins)
  - `h_data[13]` (28 pins)
  - `h_data[14]` (28 pins)
  - `h_data[3]` (28 pins)
  - `h_data[0]` (27 pins)
  - `h_data[5]` (20 pins)
  - `h_data[12]` (19 pins)
  - `h_data[1]` (19 pins)
  - `rst_n` (18 pins)
  - `h_data[15]` (16 pins)
  - `h_data[9]` (13 pins)
  - `h_data[11]` (10 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (9 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +242] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +275] (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +555] -> [u_core.g_eng[1].u_eng.rx_mem[0][1], u_core.g_eng[1].u_eng.rx_mem[1][1], u_core.g_eng[1].u_eng.rx_mem[2][1] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +598] -> [u_core.g_eng[1].u_eng.rx_mem[0][8], u_core.g_eng[1].u_eng.rx_mem[1][8], u_core.g_eng[1].u_eng.rx_mem[2][8] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[131], u_core.dbg_flat[136], u_core.dbg_flat[145] +130] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +601] -> [u_core.g_eng[1].u_eng.rx_mem[0][11], u_core.g_eng[1].u_eng.rx_mem[1][11], u_core.g_eng[1].u_eng.rx_mem[2][11] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (3 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[138], u_core.dbg_flat[143], u_core.dbg_flat[154] +117] (3 pins)
  - logic [u_core.dbg_flat[335], u_core.dbg_flat[336], u_core.dbg_flat[337] +52] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +640] -> [-] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[39], u_core.e_oe_val[39], u_core.e_out_own[39] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[16], u_core.e_oe_val[16], u_core.e_out_own[16] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +583] -> [u_core.g_eng[1].u_eng.rx_mem[0][5], u_core.g_eng[1].u_eng.rx_mem[1][5], u_core.g_eng[1].u_eng.rx_mem[2][5] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +562] -> [u_core.g_eng[1].u_eng.rx_mem[0][2], u_core.g_eng[1].u_eng.rx_mem[1][2], u_core.g_eng[1].u_eng.rx_mem[2][2] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +600] -> [u_core.g_eng[1].u_eng.rx_mem[0][10], u_core.g_eng[1].u_eng.rx_mem[1][10], u_core.g_eng[1].u_eng.rx_mem[2][10] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[33], u_core.e_oe_val[33], u_core.e_out_own[33] +2] (2 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[17], u_core.e_oe_val[17], u_core.e_out_own[17] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[0].u_eng.rx_mem[0][6], u_core.g_eng[0].u_eng.rx_mem[1][6], u_core.g_eng[0].u_eng.rx_mem[2][6] +1] (2 pins)
  - logic [u_core.g_eng[2].u_eng.acc[0], u_core.g_eng[2].u_eng.acc[1], u_core.g_eng[2].u_eng.acc[2] +7] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +348] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[0].u_eng.rx_mem[0][12], u_core.g_eng[0].u_eng.rx_mem[1][12], u_core.g_eng[0].u_eng.rx_mem[2][12] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +646] -> [u_core.e_oe_val[39], u_core.e_out_val[39]] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +41] -> [u_spi.rd_latch[8]] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +25] -> [u_spi.rd_latch[15]] (2 pins)
- new (7):
  - logic [h_addr[0], h_addr[1], h_addr[2] +29] -> [u_spi.rd_latch[14]] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +562] -> [u_core.g_eng[0].u_eng.rx_mem[0][2], u_core.g_eng[0].u_eng.rx_mem[1][2], u_core.g_eng[0].u_eng.rx_mem[2][2] +1] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +59] -> [u_spi.rd_latch[1]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[0].u_eng.rx_mem[0][13], u_core.g_eng[0].u_eng.rx_mem[1][13], u_core.g_eng[0].u_eng.rx_mem[2][13] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +598] -> [u_core.g_eng[0].u_eng.rx_mem[0][8], u_core.g_eng[0].u_eng.rx_mem[1][8], u_core.g_eng[0].u_eng.rx_mem[2][8] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.e_out_own[29], u_core.e_out_val[29], u_core.err[13]] (2 pins)
- fixed (9):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +262] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +259] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +490] -> [u_core.g_eng[0].u_eng.tx_mem[0][0], u_core.g_eng[0].u_eng.tx_mem[0][10], u_core.g_eng[0].u_eng.tx_mem[0][11] +61] (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +35] -> [u_spi.rd_latch[11]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[0].u_eng.rx_mem[0][4], u_core.g_eng[0].u_eng.rx_mem[1][4], u_core.g_eng[0].u_eng.rx_mem[2][4] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +601] -> [u_core.g_eng[0].u_eng.rx_mem[0][11], u_core.g_eng[0].u_eng.rx_mem[1][11], u_core.g_eng[0].u_eng.rx_mem[2][11] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[0].u_eng.rx_mem[0][9], u_core.g_eng[0].u_eng.rx_mem[1][9], u_core.g_eng[0].u_eng.rx_mem[2][9] +1] (2 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[129], u_core.dbg_flat[134], u_core.dbg_flat[147] +142] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[132], u_core.dbg_flat[181], u_core.dbg_flat[182] +27] (1 pins)

**max fanout**

- unchanged (17):
  - `h_data[3]` (6 pins)
  - `h_data[0]` (6 pins)
  - `h_data[6]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[1]` (4 pins)
  - `h_data[4]` (3 pins)
  - `h_data[15]` (2 pins)
  - `h_data[14]` (2 pins)
  - `h_data[11]` (2 pins)
  - `h_data[2]` (2 pins)
  - `h_data[9]` (2 pins)
  - `h_data[12]` (2 pins)
  - `rst_n` (2 pins)
  - `h_data[5]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (1 pins)
  - `h_data[13]` (1 pins)
- new (5):
  - `h_data[7]` (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[0][0] +128] (1 pins)
  - `u_core.g_eng[0].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[2].u_eng.autopull, u_core.g_eng[2].u_eng.autopush, u_core.g_eng[2].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[2] +145] (1 pins)
- fixed (6):
  - `h_data[8]` (4 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)

### nom_typ_1p20V_25C

**max cap**

- unchanged (33):
  - `h_data[0]` (12 pins)
  - `h_data[2]` (12 pins)
  - `h_data[10]` (11 pins)
  - `h_data[7]` (11 pins)
  - `h_data[4]` (11 pins)
  - `h_data[3]` (11 pins)
  - `h_data[1]` (10 pins)
  - `h_data[6]` (10 pins)
  - `h_data[9]` (10 pins)
  - `h_data[8]` (9 pins)
  - `h_data[15]` (7 pins)
  - `h_data[5]` (7 pins)
  - `h_data[12]` (7 pins)
  - `h_data[14]` (5 pins)
  - `h_data[13]` (4 pins)
  - `rst_n` (4 pins)
  - `h_data[11]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (2 pins)
  - logic [u_core.g_eng[0].u_eng.acc[0], u_core.g_eng[0].u_eng.acc[10], u_core.g_eng[0].u_eng.acc[11] +47] -> [u_core.dbg_flat[79], u_core.dbg_flat[83], u_core.g_eng[0].u_eng.acc[10] +20] (2 pins)
  - `u_core.g_eng[1].u_eng.irq` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +39] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +322] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[259], u_core.dbg_flat[261], u_core.dbg_flat[262] +310] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[26][0], u_core.g_eng[0].u_eng.imem[26][10], u_core.g_eng[0].u_eng.imem[26][11] +45] (1 pins)
  - logic [u_core.dbg_flat[212], u_core.dbg_flat[213], u_core.dbg_flat[214] +18] -> [u_core.dbg_flat[128], u_core.dbg_flat[133], u_core.dbg_flat[148] +149] (1 pins)
  - logic [u_core.g_eng[0].u_eng.pins_in[0], u_core.g_eng[0].u_eng.pins_in[10], u_core.g_eng[0].u_eng.pins_in[11] +22] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +190] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[0].u_eng.autopull, u_core.g_eng[0].u_eng.autopush, u_core.g_eng[0].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.g_eng[0].u_eng.cfg[8][0], u_core.g_eng[0].u_eng.cfg[8][10], u_core.g_eng[0].u_eng.cfg[8][11] +98] (1 pins)
- new (7):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.imem[16][0], u_core.g_eng[1].u_eng.imem[16][10], u_core.g_eng[1].u_eng.imem[16][11] +13] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[23][0], u_core.g_eng[0].u_eng.imem[23][10], u_core.g_eng[0].u_eng.imem[23][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[19][0], u_core.g_eng[0].u_eng.imem[19][10], u_core.g_eng[0].u_eng.imem[19][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (1 pins)
  - logic [u_core.dbg_flat[93], u_core.dbg_flat[94], u_core.dbg_flat[95] +9] -> [u_core.dbg_flat[11], u_core.dbg_flat[14], u_core.dbg_flat[27] +111] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[20][0], u_core.g_eng[0].u_eng.imem[20][10], u_core.g_eng[0].u_eng.imem[20][11] +45] (1 pins)
- fixed (8):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[22][0], u_core.g_eng[0].u_eng.imem[22][10], u_core.g_eng[0].u_eng.imem[22][11] +45] (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +2] -> [u_core.g_eng[0].u_eng.imem[15][0], u_core.g_eng[0].u_eng.imem[15][10], u_core.g_eng[0].u_eng.imem[15][11] +45] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (1 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][14]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.dbg_flat[60], u_core.e_out_own[7], u_core.e_out_val[7] +5] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +6] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[101] +323] (1 pins)

**max slew**

- unchanged (11):
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +604] -> [u_core.g_eng[1].u_eng.rx_mem[0][14], u_core.g_eng[1].u_eng.rx_mem[1][14], u_core.g_eng[1].u_eng.rx_mem[2][14] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +548] -> [u_core.g_eng[1].u_eng.rx_mem[0][0], u_core.g_eng[1].u_eng.rx_mem[1][0], u_core.g_eng[1].u_eng.rx_mem[2][0] +1] (3 pins)
  - logic [u_core.dbg_flat[335], u_core.dbg_flat[336], u_core.dbg_flat[337] +52] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +323] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +640] -> [-] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.e_oe_own[39], u_core.e_oe_val[39], u_core.e_out_own[39] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +605] -> [u_core.g_eng[1].u_eng.rx_mem[0][15], u_core.g_eng[1].u_eng.rx_mem[1][15], u_core.g_eng[1].u_eng.rx_mem[2][15] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +273] -> [u_core.err[9]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +569] -> [u_core.g_eng[1].u_eng.rx_mem[0][3], u_core.g_eng[1].u_eng.rx_mem[1][3], u_core.g_eng[1].u_eng.rx_mem[2][3] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.g_eng[1].u_eng.rx_mem[0][13], u_core.g_eng[1].u_eng.rx_mem[1][13], u_core.g_eng[1].u_eng.rx_mem[2][13] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +602] -> [u_core.g_eng[1].u_eng.rx_mem[0][12], u_core.g_eng[1].u_eng.rx_mem[1][12], u_core.g_eng[1].u_eng.rx_mem[2][12] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +576] -> [u_core.g_eng[1].u_eng.rx_mem[0][4], u_core.g_eng[1].u_eng.rx_mem[1][4], u_core.g_eng[1].u_eng.rx_mem[2][4] +1] (1 pins)
- new (6):
  - `h_data[8]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +590] -> [u_core.g_eng[1].u_eng.rx_mem[0][6], u_core.g_eng[1].u_eng.rx_mem[1][6], u_core.g_eng[1].u_eng.rx_mem[2][6] +1] (3 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +599] -> [u_core.g_eng[1].u_eng.rx_mem[0][9], u_core.g_eng[1].u_eng.rx_mem[1][9], u_core.g_eng[1].u_eng.rx_mem[2][9] +1] (2 pins)
  - `h_data[0]` (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +603] -> [u_core.e_oe_own[16], u_core.e_oe_val[16], u_core.e_out_own[16] +2] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +242] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +275] (1 pins)
- fixed (6):
  - `h_data[4]` (7 pins)
  - `h_data[12]` (7 pins)
  - `h_data[2]` (4 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +646] -> [u_core.e_oe_val[39], u_core.e_out_val[39]] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +597] -> [u_core.g_eng[1].u_eng.rx_mem[0][7], u_core.g_eng[1].u_eng.rx_mem[1][7], u_core.g_eng[1].u_eng.rx_mem[2][7] +1] (2 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +555] -> [u_core.g_eng[1].u_eng.rx_mem[0][1], u_core.g_eng[1].u_eng.rx_mem[1][1], u_core.g_eng[1].u_eng.rx_mem[2][1] +1] (2 pins)

**max fanout**

- unchanged (17):
  - `h_data[3]` (6 pins)
  - `h_data[0]` (6 pins)
  - `h_data[6]` (5 pins)
  - `h_data[10]` (5 pins)
  - `h_data[1]` (4 pins)
  - `h_data[4]` (3 pins)
  - `h_data[15]` (2 pins)
  - `h_data[14]` (2 pins)
  - `h_data[11]` (2 pins)
  - `h_data[2]` (2 pins)
  - `h_data[9]` (2 pins)
  - `h_data[12]` (2 pins)
  - `rst_n` (2 pins)
  - `h_data[5]` (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[101], u_core.dbg_flat[102], u_core.dbg_flat[103] +278] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[128], u_core.dbg_flat[129], u_core.dbg_flat[130] +337] (1 pins)
  - `h_data[13]` (1 pins)
- new (5):
  - `h_data[7]` (2 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[0][0] +128] (1 pins)
  - `u_core.g_eng[0].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[2].u_eng.autopull, u_core.g_eng[2].u_eng.autopush, u_core.g_eng[2].u_eng.cfg[0][0] +128] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[0], u_core.dbg_flat[100], u_core.dbg_flat[2] +145] (1 pins)
- fixed (6):
  - `h_data[8]` (4 pins)
  - `u_core.g_eng[1].u_eng.cfg[2][12]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +1] -> [u_core.err[0], u_core.err[10], u_core.err[12] +105] (1 pins)
  - `u_core.g_eng[2].u_eng.cfg[4][5]` (1 pins)
  - logic [h_addr[0], h_addr[1], h_addr[2] +11] -> [u_core.g_eng[1].u_eng.autopull, u_core.g_eng[1].u_eng.autopush, u_core.g_eng[1].u_eng.cfg[4][0] +7] (1 pins)
  - logic [h_cmd[0], h_cmd[1], h_cmd[2] +4] -> [u_core.dbg_flat[256], u_core.dbg_flat[257], u_core.dbg_flat[258] +55] (1 pins)
