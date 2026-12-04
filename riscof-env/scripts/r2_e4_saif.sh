#!/usr/bin/env bash
# E4: v3 SAIF capture (no SDF, PC traced) of the pinned-BRAM copies in RV-IM100_RTL/project_files/.sweep/e4/.
# One at a time; a compile starts only with >= 16 GB free, since the main v3 run may be
# compiling at the same time (separate lock).   -> saif_e4/<variant>_<mode>stub_dhrystone/
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
for d in "$R"/RV-IM100_RTL/project_files/.sweep/e4/*_dhrystone_*stub; do
  tag=$(basename "$d"); key=${tag%_*stub}; mode=${tag##*_}; var=${key%_dhrystone}
  [ -s "$R/bitstream/e4/$tag.bit" ] || { echo "!! $tag not built"; continue; }
  xpr=$(cd "$R/RV-IM100_RTL/project_files" && ls .sweep/e4/$tag/*.xpr | head -1)
  SAIF_DIR=saif_e4 ELAB_MIN_GB=16 timeout 43200 bash "$E/scripts/saif_v3.sh" "${var}_$mode" dhrystone "$xpr" \
    > "$E/logs/r2_e4/saif_$tag.log" 2>&1
  echo "$(date +%H:%M) $tag: $(tail -1 "$E/logs/r2_e4/saif_$tag.log" | cut -c1-160)"
done
echo "=== E4 captures finished $(date)"
