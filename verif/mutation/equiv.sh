#!/bin/bash
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
#
# Sequential equivalence check of a surviving mutant against the original RTL (Yosys equiv_*):
#   CHP="-chparam N 3" [BL=blacklist.txt] bash verif/mutation/equiv.sh pe_core <gold_dir> <mutant_dir> pe_core.v pe_engine.v
# Both designs are flattened (pe_core, N = 3 as on silicon), matched by net name and proven
# equal with equiv_simple / equiv_induct (4 steps). BL lists nets that must not be matched:
# only the mutated net itself (e.g. an engine output that the core ignores when its valid is
# low); every other net, outputs included, must be proven equal. Exit code 0 = equivalent.
# With YoWASP yosys, run it from a directory that contains both source directories.
top=$1; g=$2; m=$3; shift 3
gf=""; mf=""; for f in "$@"; do gf="$gf $g/$f"; mf="$mf $m/$f"; done
yosys -q -p "read_verilog -DSYNTHESIS $gf; hierarchy -top $top ${CHP:-}; prep -top $top -flatten; memory; opt_clean; rename $top gold; write_rtlil $m/gold.il" || exit 3
yosys -q -p "read_verilog -DSYNTHESIS $mf; hierarchy -top $top ${CHP:-}; prep -top $top -flatten; memory; opt_clean; rename $top gate; write_rtlil $m/gate.il" || exit 3
yosys -q -l $m/eq.log -p "read_rtlil $m/gold.il; read_rtlil $m/gate.il; equiv_make ${BL:+-blacklist $BL} gold gate eq; hierarchy -top eq; tee -q -o $m/outputs.txt select -list o:*; tee -q -o $m/outputs_equiv.txt select -list t:\$equiv %x:+[Y] o:* %i; equiv_simple -seq 4; equiv_induct -seq 4; equiv_status -assert"
