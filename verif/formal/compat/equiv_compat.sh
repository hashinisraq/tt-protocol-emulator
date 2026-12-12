#!/bin/bash
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
# Compatibility (frozen spec 6.1), unbounded: Step 3a core == Step 1 core under the 6.1 input
# constraints, by Yosys sequential equivalence. blacklist.txt keeps the three internal
# status words (status, u_core.h_status, u_core.status_w) and the raw read data (rdata,
# u_core.h_rdata, which carries status for RD_STATUS) out of the net matching: their bit 12
# (ERR_ANY, which in Step 3a includes CONFLICT_ANY) is outside the 6.1 contract. The compared
# outputs st = status[11:0] and rd (masked read data) are still matched and proven. (equiv_make by net name, equiv_simple and
# equiv_induct over SEQ steps, equiv_status -assert). Exit code 0 = every matched net proven.
#   verif/formal/compat/equiv_compat.sh [SEQ]
set -u
cd "$(dirname "$0")"
SEQ=${1:-4}
OUT=${OUT:-build}; mkdir -p $OUT
SRC=../../../src
t0=$SECONDS
yosys -q -p "read_verilog -DSYNTHESIS pe_core_s1.v pe_engine_s1.v equiv_compat.v; hierarchy -top compat_gold; \
  prep -top compat_gold -flatten; memory; opt_clean; rename compat_gold gold; write_rtlil $OUT/gold.il" || exit 3
yosys -q -p "read_verilog -DSYNTHESIS $SRC/pe_core.v $SRC/pe_engine.v equiv_compat.v; hierarchy -top compat_gate; \
  prep -top compat_gate -flatten; memory; opt_clean; rename compat_gate gate; write_rtlil $OUT/gate.il" || exit 3
yosys -q -l $OUT/equiv.log -p "read_rtlil $OUT/gold.il; read_rtlil $OUT/gate.il; equiv_make -blacklist blacklist.txt gold gate eq; \
  hierarchy -top eq; tee -q -o $OUT/outputs.txt select -list o:*; \
  tee -q -o $OUT/outputs_equiv.txt select -list t:\$equiv %x:+[Y] o:* %i; \
  equiv_simple -seq $SEQ; equiv_induct -seq $SEQ; tee -o $OUT/status.txt equiv_status; equiv_status -assert"
rc=$?
grep -E "Found|unproven|proven" $OUT/status.txt | head -5
miss=$(comm -23 <(sed 's/_gold$//' $OUT/outputs.txt | sed 's/.*\///' | sort -u) <(sed 's/.*\///' $OUT/outputs_equiv.txt | sed 's/_gold$//' | sort -u))
echo "outputs: $(wc -l < $OUT/outputs.txt) listed, compared through \$equiv: $(wc -l < $OUT/outputs_equiv.txt)${miss:+, NOT compared: $miss}"
[ -z "$miss" ] || rc=1
[ $rc = 0 ] && echo "PASS  compat equivalence (unbounded, equiv_induct -seq $SEQ, $((SECONDS-t0)) s)" \
            || echo "FAIL  compat equivalence ($((SECONDS-t0)) s, see $OUT/status.txt)"
exit $rc
