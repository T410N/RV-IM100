#!/usr/bin/env bash
# E3 (reviewer R1-2a, R3-3b): per-memory BRAM use of selected R2 builds, read from the routed
# checkpoints in RV-IM100_RTL/project_files/.sweep/r2 (read-only: open_checkpoint, report only).
# One Vivado at a time, and only with >= E3_MIN_GB free (the SAIF captures run alongside).
#   scripts/r2_e3_bram.sh KEY ...   -> logs/r2_e3/<key>.{hier.rpt,bram.tsv,lutram.tsv}
# E3_SRC (checkpoint tree, default RV-IM100_RTL/project_files/.sweep/r2) and E3_OUT (default logs/r2_e3) select
# another build set, e.g. the stub-free copies in RV-IM100_RTL/project_files/.sweep/e3_stubfree.
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
source /tools/Xilinx/2025.2/Vivado/settings64.sh
for k in "$@"; do
  out="$E/${E3_OUT:-logs/r2_e3}/$k"; [ -s "$out.bram.tsv" ] && { echo "skip $k"; continue; }
  dcp=$(ls "${E3_SRC:-$R/RV-IM100_RTL/project_files/.sweep/r2}"/$k/*.runs/impl_1/*_routed.dcp | head -1)
  while [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -lt "${E3_MIN_GB:-8}" ]; do sleep 30; done
  timeout 1800 vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/r2_e3_bram.tcl" \
    -tclargs "$dcp" "$out" > "$out.log" 2>&1
  echo "$k $(grep -c E3_OK "$out.log") $(($(wc -l < "$out.bram.tsv" 2>/dev/null || echo 1)-1)) BRAM cells"
done
