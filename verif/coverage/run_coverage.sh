#!/bin/bash
# RTL code coverage of pe_core (3 engines): the whole lockstep suite records its stimulus,
# a Verilator build with --coverage replays it, verilator_coverage summarizes.
#   verif/coverage/run_coverage.sh     (SEEDS / CYCLES control the random part)
set -eu
cd "$(dirname "$0")"
OUT=build; rm -rf $OUT; mkdir -p $OUT
export COV_TRACE=$PWD/$OUT/trace.txt
( cd .. && rm -rf sim_build && make -s N=3 SEEDS=${SEEDS:-30} CYCLES=${CYCLES:-3000} > $PWD/coverage/$OUT/lockstep.log 2>&1 )
grep -h "TESTS=" $OUT/lockstep.log
verilator --cc --exe --build -j 2 --coverage-line --coverage-toggle -Wno-fatal -Wno-lint \
  -GN=3 --top-module pe_core -Mdir $OUT/obj $PWD/../../src/pe_core.v $PWD/../../src/pe_engine.v \
  $PWD/cov_main.cpp > $OUT/verilator.log 2>&1
( cd $OUT && ./obj/Vpe_core trace.txt )
verilator_coverage --write-info $OUT/coverage.info $OUT/coverage.dat
verilator_coverage --annotate $OUT/annotated --annotate-min 1 $OUT/coverage.dat > /dev/null
python3 summarize.py $OUT/coverage.dat
