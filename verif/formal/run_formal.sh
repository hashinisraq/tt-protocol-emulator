#!/bin/bash
# Formal proofs with yosys + yosys-smtbmc + z3 (no SymbiYosys needed).
#   verif/formal/run_formal.sh            all proofs
# Each proof: bounded model check from reset (BMC) and k-induction (unbounded).
set -u
cd "$(dirname "$0")"
SRC=${SRC:-../../src}
OUT=${OUT:-build}
mkdir -p $OUT
: > $OUT/runtimes.txt
fails=0
prove () {   # name top depth files...
  local name=$1 top=$2 depth=$3; shift 3
  local t0=$SECONDS t1
  yosys -q -l $OUT/$name.yosys.log -p "read_verilog -formal -D FORMAL -I. $*; prep -top $top; \
        async2sync; dffunmap; write_smt2 -wires $OUT/$name.smt2" || { echo "$name: yosys FAILED"; fails=$((fails+1)); return; }
  local ok=0
  yosys-smtbmc -s z3 --presat -t $depth $OUT/$name.smt2 > $OUT/$name.bmc.log 2>&1 && ok=1
  t1=$SECONDS
  [ $ok = 1 ] && { yosys-smtbmc -s z3 --presat -i -t $depth $OUT/$name.smt2 > $OUT/$name.ind.log 2>&1 || ok=0; }
  echo "$name bmc=$((t1-t0))s induction=$((SECONDS-t1))s" >> $OUT/runtimes.txt
  if [ $ok = 1 ]; then
    echo "PASS  $name (BMC $depth cycles + k-induction depth $depth: proved for all time; bmc $((t1-t0)) s, induction $((SECONDS-t1)) s)"
  else
    echo "FAIL  $name (see $OUT/$name.*.log)"; fails=$((fails+1))
  fi
}
prove host_spi fv_host_spi 6 $SRC/pe_host_spi.v fv_host_spi.v
[ -f fv_engine.v ] && prove engine fv_engine ${ENGINE_DEPTH:-3} $SRC/pe_engine.v fv_engine.v
[ -f fv_core.v ]   && prove core   fv_core   2 $SRC/pe_core.v $SRC/pe_engine.v fv_core.v
# the same proofs without the host rule "EXEC / STEP only while disabled" (BAD_CMD case)
[ -f fv_engine.v ] && prove engine_exec_any fv_engine ${ENGINE_DEPTH:-3} -DFV_EXEC_ANY $SRC/pe_engine.v fv_engine.v
# cover: the illegal case is reachable in that harness (EXEC / STEP to enabled engines, BAD_CMD)
if [ -f fv_core.v ] && [ "${FV_SKIP_EXEC_ANY_CORE:-0}" != 1 ]; then
  yosys -q -p "read_verilog -formal -D FORMAL -I. -DFV_EXEC_ANY $SRC/pe_core.v $SRC/pe_engine.v fv_core.v; prep -top fv_core; async2sync; dffunmap; write_smt2 -wires $OUT/cover_exec_any.smt2" > $OUT/cover_exec_any.yosys.log 2>&1 \
    && yosys-smtbmc -s z3 --presat -c -t 6 $OUT/cover_exec_any.smt2 > $OUT/cover_exec_any.log 2>&1 \
    && echo "PASS  cover_exec_any (all covers reached within 6 cycles)" || { echo "FAIL  cover_exec_any (see $OUT/cover_exec_any.log)"; fails=$((fails+1)); }
fi
[ -f fv_core.v ]   && [ "${FV_SKIP_EXEC_ANY_CORE:-0}" != 1 ] && \
                      prove core_exec_any fv_core 2 -DFV_EXEC_ANY $SRC/pe_core.v $SRC/pe_engine.v fv_core.v
# G3: compatibility with the approved Step 1 core (frozen spec 6.1), unbounded equivalence
t0=$SECONDS
if OUT=build bash compat/equiv_compat.sh 4 > $OUT/compat_equiv.log 2>&1; then
  echo "PASS  compat_equiv (Step 3a core == Step 1 core under the 6.1 constraints, equiv_induct -seq 4, $((SECONDS-t0)) s)"
else
  echo "FAIL  compat_equiv (see $OUT/compat_equiv.log)"; fails=$((fails+1))
fi
echo "compat_equiv total=$((SECONDS-t0))s" >> $OUT/runtimes.txt
# G3: structural host-bus check (top-level connectivity, registered boundary, no SPI bypass)
t0=$SECONDS
if python3 structural/host_bus_check.py > $OUT/host_bus_check.log 2>&1; then
  echo "PASS  host_bus_structural (A1 A2 B1, $((SECONDS-t0)) s)"
else
  echo "FAIL  host_bus_structural (see $OUT/host_bus_check.log)"; fails=$((fails+1))
fi
echo "host_bus_structural total=$((SECONDS-t0))s" >> $OUT/runtimes.txt
exit $fails
