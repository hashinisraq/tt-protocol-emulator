#!/bin/bash
# SPDX-FileCopyrightText: © 2026 Hashin Israq
# SPDX-License-Identifier: Apache-2.0
# Gate-level SDF simulation of the full-chip tests at the three sign-off corners, with the
# glitch monitor (M2 G4).
#   verif/gl_sdf/run_gl_sdf.sh <final.nl.v> <stapostpnr_dir> [out_dir]
# <stapostpnr_dir> is the '*-openroad-stapostpnr' folder of the GDS run (one subfolder per
# corner with the post-route SDF). Needs iverilog 12, cocotb, git (PDK models are fetched
# sparse from IHP-Open-PDK at the pinned commit). Corners run in parallel.
set -u
cd "$(dirname "$0")"
[ $# -ge 2 ] || { echo "usage: $0 <final.nl.v> <stapostpnr_dir> [out_dir]"; exit 2; }
NL=$(readlink -f "$1"); STA=$(readlink -f "$2"); OUT=$(readlink -f "${3:-out}")
PDK_COMMIT=e73adb4045731ddec21634146d536380057f6a26
CORNERS="nom_fast_1p32V_m40C nom_typ_1p20V_25C nom_slow_1p08V_125C"
[ -f "$NL" ] || { echo "netlist not found: $1"; exit 2; }
for c in $CORNERS; do
  ls "$STA/$c"/*.sdf > /dev/null 2>&1 || { echo "no SDF for corner $c under: $2"; exit 2; }
done
mkdir -p "$OUT"
PDK=pdk/IHP-Open-PDK
if [ ! -d $PDK ]; then
  mkdir -p pdk && git clone -q --filter=blob:none --sparse https://github.com/IHP-GmbH/IHP-Open-PDK $PDK
  git -C $PDK sparse-checkout set ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog
fi
git -C $PDK checkout -q $PDK_COMMIT || { echo "PDK checkout failed"; exit 1; }
python3 prep.py models $PDK/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog "$OUT/models" | tee "$OUT/prep.txt"
{ echo "netlist  $(sha256sum "$NL")"; echo "pdk      IHP-Open-PDK $PDK_COMMIT"
  echo "iverilog $(iverilog -V 2>&1 | head -1)"; echo "cocotb   $(python3 -c 'import cocotb; print(cocotb.__version__)')"; } > "$OUT/provenance.txt"
rm -f "$OUT/glitch_report.txt" "$OUT/exit.txt"
# monitor sensitivity: a 1 ns pulse injected into the monitored outputs must be reported
make NOSDF=1 MON_SELFTEST=1 SDF_CORNER= SIM_BUILD=sim_build/selftest NETLIST="$NL" MODELS="$OUT/models" \
  COCOTB_RESULTS_FILE="$OUT/results_selftest.xml" GLITCH_OUT="$OUT/selftest.txt" \
  COCOTB_TEST_FILTER='test_host_readback\|test_zz' > "$OUT/sim_selftest.log" 2>&1
echo "selftest exit $?" >> "$OUT/exit.txt"
for c in $CORNERS; do
  sdf=$(ls "$STA/$c"/*.sdf)
  echo "sdf $c $(sha256sum "$sdf")" >> "$OUT/provenance.txt"
  python3 prep.py sdf "$sdf" "$OUT/$c.sdf" | sed "s/^/$c /" | tee -a "$OUT/prep.txt"
  ( make NETLIST="$NL" SDF="$OUT/$c.sdf" SDF_CORNER=$c MODELS="$OUT/models" \
      COCOTB_RESULTS_FILE="$OUT/results_$c.xml" GLITCH_OUT="$OUT/glitch_report.txt" \
      > "$OUT/sim_$c.log" 2>&1; echo "$c exit $?" >> "$OUT/exit.txt" ) &
done
wait
cat "$OUT/exit.txt"
for c in $CORNERS; do
  echo "== $c"; grep -E "^\s+\*\* (test|TESTS)" "$OUT/sim_$c.log" | sed 's/^ *//'
done
cat "$OUT/selftest.txt" "$OUT/glitch_report.txt"
! grep -q "exit [^0]" "$OUT/exit.txt"
