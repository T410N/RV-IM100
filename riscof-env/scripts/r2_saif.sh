#!/usr/bin/env bash
# R2: SAIF power of the 32 board builds on their R2 implementations.
#
# The R1 v2 flow (scripts/saif_v2.sh) on each converged R2 sweep copy
# RV-IM100_RTL/project_files/.sweep/r2/<v>_<b> (logs/sweep_exact_r2/state.json): netlist from the
# routed run that produced bitstream/r2/<v>_<b>_<mhz>MHz.bit, the R1 capture
# timeline (core released at 70 us, UART fast-forward to 1100 us, 100 us window
# from 1200 us), PC samples every 10 us, read_saif coverage, flat and -hier
# power.  Output: saif_r2/<v>_<b>/.  Resumable (a build with power_saif.rpt is
# skipped).  Read-only on the R1 projects.
#   scripts/r2_saif.sh [-P 4] [KEY ...]
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
P=4; [ "${1:-}" = "-P" ] && { P="$2"; shift 2; }
mkdir -p "$E/saif_r2"
python3 - "$E" "$R" "$@" > "$E/saif_r2/jobs.tsv" <<'PY'
import json, sys, pathlib
E, R, only = sys.argv[1], pathlib.Path(sys.argv[2]), set(sys.argv[3:])
s = json.load(open(f"{E}/logs/sweep_exact_r2/state.json"))
for k, v in sorted(s.items(), key=lambda kv: (not kv[0].startswith("RV64"), kv[0])):
    if only and k not in only:
        continue
    assert v["done"] and v["history"][-1]["ok"], k
    xpr = sorted((R / "RV-IM100_RTL/project_files/.sweep/r2" / k).glob("*.xpr"))
    assert len(xpr) == 1, k
    var, bench = k.rsplit("_", 1)
    print("\t".join([var, bench, str(xpr[0].relative_to(R / "RV-IM100_RTL" / "project_files"))]))
PY
echo "=== $(wc -l < "$E/saif_r2/jobs.tsv") builds, $P in parallel, $(date)"
job() {
  IFS=$'\t' read -r v b xpr <<< "$1"
  [ -s "$E/saif_r2/${v}_${b}/power_saif_hier.rpt" ] && { echo "skip ${v}_${b}"; return; }
  SAIF_DIR=saif_r2 timeout 43200 bash "$E/scripts/saif_v2.sh" "$v" "$b" "$xpr" auto \
    > "$E/saif_r2/${v}_${b}.log" 2>&1
  echo "$(date +%m-%d_%H:%M) $(tail -1 "$E/saif_r2/${v}_${b}.log")"
}
export -f job; export E
xargs -d '\n' -P "$P" -I{} bash -c 'job "$@"' _ {} < "$E/saif_r2/jobs.tsv"
echo "=== finished $(date)"
