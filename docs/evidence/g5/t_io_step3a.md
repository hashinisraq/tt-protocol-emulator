# On-die T_IO, Step 3a (da51205), GDS run 48817588543, routed netlist + post-route SDF
```
python3 verif/ppa/t_io.py final/nl/tt_um_hashinisraq_protoemu.nl.v <stapostpnr>/<corner>/*.sdf
```
netlist: tt_um_hashinisraq_protoemu.nl.v
MISO flop _67322_ (sg13cmos5l_dfrbpq_1, Q net miso), 1 cells to uo_out[7]
SCK sync flop _67318_ (sg13cmos5l_dfrbpq_1), 2 cells from ui_in[0]: sg13cmos5l_buf_1, sg13cmos5l_and2_1
clock cells: sync 5, miso 5

| corner | in rise | in fall | t_dcd,die | clk->sync CLK | clk->MISO CLK | CLK->Q | out | T_IO,die spec form | T_IO,die with clocks |
|---|---|---|---|---|---|---|---|---|---|
| nom_fast_1p32V_m40C | 0.200 | 0.182 | 0.018 | 0.662 | 0.620 | 0.238 | 0.275 | 0.713 | 0.671 |
| nom_typ_1p20V_25C | 0.312 | 0.274 | 0.038 | 0.896 | 0.846 | 0.370 | 0.423 | 1.105 | 1.055 |
| nom_slow_1p08V_125C | 0.498 | 0.446 | 0.052 | 1.296 | 1.238 | 0.585 | 0.665 | 1.748 | 1.690 |

All values in ns, inside the user macro only (no pads, TT muxes or board).
