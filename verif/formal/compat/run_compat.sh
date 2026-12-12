#!/bin/bash
# Compatibility miter (frozen spec 6.1): Step 3a pe_core vs Step 1 pe_core, N = 3.
#   verif/formal/compat/run_compat.sh [depth]     BMC from reset to <depth> cycles (default 12)
# The RTL is read without -formal, so the embedded proof harness properties (and their
# assumptions) are not part of the miter. Extra yosys defines via COMPAT_DEFS (e.g. -DCOMPAT_LITERAL).
set -u
cd "$(dirname "$0")"
D=${1:-12}
OUT=${OUT:-build}
mkdir -p $OUT
SRC=../../../src
t0=$SECONDS
yosys -q -l $OUT/compat.yosys.log -p "read_verilog $SRC/pe_core.v $SRC/pe_engine.v pe_core_s1.v pe_engine_s1.v; \
      read_verilog -formal ${COMPAT_DEFS:-} fv_compat.v; prep -top fv_compat; flatten; memory_map; opt -fast; \
      setundef -undriven -init -zero; async2sync; dffunmap; write_smt2 -wires $OUT/compat.smt2" \
  || { echo "compat: yosys FAILED"; exit 1; }
if yosys-smtbmc -s z3 --presat -t $D $OUT/compat.smt2 > $OUT/compat_bmc$D.log 2>&1; then
  echo "PASS  compat BMC $D cycles from reset ($((SECONDS-t0)) s): bounded, not an unbounded proof"
else
  echo "FAIL  compat BMC $D ($((SECONDS-t0)) s, see $OUT/compat_bmc$D.log)"; exit 1
fi
