#!/bin/bash
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
#
# Reproduce the local regression baseline (see verif/baseline/BASELINE.md).
#   bash verif/baseline/run_baseline.sh                 # everything except coverage, sigrok
#   RUN_COVERAGE=1 RUN_SIGROK=1 bash verif/baseline/run_baseline.sh
#   OUT=/some/dir bash verif/baseline/run_baseline.sh   # log directory (default /tmp/protoemu_baseline)
# Needs: python3 + cocotb 2.1.0 + pytest 8.4.2 (test/requirements.txt), Icarus Verilog,
#        yosys + yosys-smtbmc + z3 (a recent z3: 4.8.12 crashes on the engine proof),
#        verilator (lint, coverage), node (playground), sigrok-cli (optional).
# Run from a clean checkout: the sigrok step rewrites the tracked verif/sigrok/out/*.txt
# (only the absolute path in each first line changes).
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${OUT:-/tmp/protoemu_baseline}
mkdir -p "$OUT"
cd "$ROOT"
fails=0
step () {   # name command...
  local name=$1; shift
  local t0=$(date +%s)
  if ( "$@" ) > "$OUT/$name.log" 2>&1; then r=PASS; else r=FAIL; fails=$((fails+1)); fi
  printf '%-5s %-28s %5ss  (%s)\n' "$r" "$name" "$(( $(date +%s) - t0 ))" "$OUT/$name.log"
}
results () {   # cocotb results.xml must exist and contain no failures
  python3 -c "import sys,xml.etree.ElementTree as E; r=E.parse(sys.argv[1]).getroot(); \
f=len(r.findall('.//failure'))+len(r.findall('.//error')); n=len(r.findall('.//testcase')); \
print(f'{n} testcases, {f} failed'); sys.exit(1 if f or n==0 else 0)" "$1"
}

export -f results
echo "baseline regression of $(git rev-parse HEAD) -> $OUT"
step golden_manifest   python3 -I verif/golden/check_golden.py
step model_tests       bash -c "cd model && python3 test_model.py"
step model_pytest      bash -c "cd model && python3 -m pytest -q"
step lockstep_n3       bash -c "cd verif && rm -rf sim_build && make N=3 && results results.xml"
step lockstep_n4       bash -c "cd verif && rm -rf sim_build && make N=4 && results results.xml"
step random_n3_100x4000 bash -c "cd verif && rm -rf sim_build && make N=3 TESTCASE=test_random_lockstep SEEDS=100 CYCLES=4000 && results results.xml"
step tt_top_spi        bash -c "cd test && make clean && make && python3 -m cocotb_tools.check_results results.xml"
step spi_timing        bash -c "cd test && make clean && make COCOTB_TEST_MODULES=test_spi_timing FST= && python3 -m cocotb_tools.check_results results.xml"
step host_driver       python3 host/test_host.py
for e in examples/0*.py; do step "example_$(basename "$e" .py)" python3 "$e"; done
step playground_xcheck python3 playground/crosscheck.py 300
step formal            env -u OUT bash verif/formal/run_formal.sh   # its own OUT (build dir)
step lint              verilator --lint-only -Wall -Wno-DECLFILENAME -Isrc --top-module tt_um_hashinisraq_protoemu \
                         src/project.v src/pe_host_spi.v src/pe_core.v src/pe_engine.v
[ "${RUN_COVERAGE:-0}" = 1 ] && step coverage bash verif/coverage/run_coverage.sh
[ "${RUN_SIGROK:-0}" = 1 ]   && step sigrok   python3 verif/sigrok/run_sigrok.py
echo "failures: $fails"
exit $fails
