#!/usr/bin/env bash
# Run r2_e2_postroute_b.tcl on every routed E2 checkpoint -> logs/r2_e2/<job>.postb.log
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; L="$E/logs/r2_e2"; S="$E/../RV-IM100_RTL/project_files/.sweep/e2"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
pb() {
  local j=$1 d
  case $j in RV*) d="$S/$j" ;; *) d="$S/ext_$j" ;; esac
  [[ -f $d/routed.dcp ]] || { echo "<<< $j no routed.dcp"; return; }
  (cd "$L/$j" && timeout 3600 vivado -mode batch -nojournal -nolog -notrace \
     -source "$E/scripts/r2_e2_postroute_b.tcl" -tclargs "$d" "$L/$j" 4 > "$L/$j.postb.log" 2>&1)
  echo "<<< $j $(grep -m1 -oE 'E2_OK|Abnormal.*' "$L/$j.postb.log") $(grep -m1 '^E2_FINAL clk' "$L/$j.postb.log" | grep -oE 'fmax=[0-9.]+')"
}
export -f pb; export E L S
ls "$L"/*.log | xargs -n1 basename | grep -vE '\.post' | sed 's/\.log$//' | xargs -P "${PAR:-4}" -I{} bash -c 'pb {}'
echo "=== finished $(date) ==="
