#!/usr/bin/env bash
# E5 (reviewer R1-2b): where the IM_6SP -> IM_7SP core LUT drop comes from.  Opens the R2
# core-only synthesis checkpoints (RV-IM100_RTL/project_files/RV{32,64}s/cores/<v>, synth_1, 2026-11-10;
# incremental synthesis was rejected in all four, so these are default-flow results).
#   scripts/r2_e5_hier.sh VARIANT ...   -> logs/r2_e5/<v>.{hier.rpt,lut_by_parent.tsv}
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
source /tools/Xilinx/2025.2/Vivado/settings64.sh
for n in "$@"; do
  out="$E/logs/r2_e5/$n"; [ -s "$out.hier.rpt" ] && { echo "skip $n"; continue; }
  x=$(find "$R/RV-IM100_RTL/project_files/RV${n:2:2}s/cores/$n" -maxdepth 2 -name '*.xpr' | grep -v archive | head -1)
  dcp=$(ls "$(dirname "$x")"/*.runs/synth_1/*_CORE.dcp | head -1)
  while [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -lt "${E5_MIN_GB:-8}" ]; do sleep 30; done
  timeout 1200 vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/r2_e5_hier.tcl" \
    -tclargs "$dcp" "$out" > "$out.log" 2>&1
  echo "$n $(grep -c E5_OK "$out.log")"
done
