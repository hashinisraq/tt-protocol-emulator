#!/bin/bash
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
#
# Pre-layout synthesis + gate-level STA used for the per-step area/timing deltas in
# docs/ppa_plan.md. Same flow for both sides of a comparison, so deltas are meaningful;
# absolute numbers differ from LibreLane's (no timing buffering, no per-flop tie cells).
#   bash verif/ppa/synth_ihp.sh <git-ref> <ihp-liberty.lib> <out-prefix>
#   python3 verif/ppa/sta.py <out-prefix>.json <ihp-liberty.lib> 33.333 10
# Needs yosys (0.71 used), python3 with liberty-parser, and the IHP sg13cmos5l stdcell
# liberty (IHP-Open-PDK commit e73adb40, libs.ref/sg13cmos5l_stdcell/lib/). Run it from a
# directory that holds the liberty and the outputs (YoWASP yosys only sees the current one).
set -eu
REF=$1; LIB=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd)
SRC=$(mktemp -d -p "$PWD" .ppa_src.XXXX); trap 'rm -rf "$SRC"' EXIT
git -C "$ROOT" archive "$REF" src | tar -x -C "$SRC"
yosys -l "$OUT.log" -p "
read_liberty -lib $LIB
read_verilog -DSYNTHESIS $SRC/src/project.v $SRC/src/pe_host_spi.v $SRC/src/pe_core.v $SRC/src/pe_engine.v
synth -top tt_um_hashinisraq_protoemu -flatten
dfflibmap -liberty $LIB
abc -liberty $LIB -D 33333 -script $HERE/map_time.abc
hilomap -singleton -hicell sg13cmos5l_tiehi L_HI -locell sg13cmos5l_tielo L_LO
opt_clean -purge
tee -o $OUT.stat stat -liberty $LIB
write_json $OUT.json
" > /dev/null
grep -E " cells$|Chip area|sequential" "$OUT.stat"
