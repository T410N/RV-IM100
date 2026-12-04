#!/usr/bin/env bash
# R2: SAIF power of the 32 board builds on their R2 implementations, v3 method.
#
# The v3 flow (scripts/saif_v3.sh: no SDF, PC bus located in the netlist) on each converged R2 sweep copy
# RV-IM100_RTL/project_files/.sweep/r2/<v>_<b> (logs/sweep_exact_r2/state.json): netlist from the
# routed run that produced bitstream/r2/<v>_<b>_<mhz>MHz.bit, the R1 capture
# timeline (core released at 70 us, UART fast-forward to 1100 us, 100 us window
# from 1200 us), PC samples every 10 us, read_saif coverage, flat and -hier
# power.  Output: saif_r3/<v>_<b>/.  Resumable (a build with power_saif.rpt is
# skipped).  Read-only on the R1 projects.
# SWEEP_TAG=<tag> (default r2) takes the copies .sweep/<tag> and logs/sweep_exact_<tag>/state.json;
# SAIF_DIR (default saif_r3) is the output.  For any tag other than r2 the netlist is
# always written from the tag's own routed run (NETLIST_SRC=none).
#   [SWEEP_TAG=r2_stubfree SAIF_DIR=saif_stubfree] scripts/r2_saif_v3.sh [-P 4] [KEY ...]
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
P=4; [ "${1:-}" = "-P" ] && { P="$2"; shift 2; }
TAG="${SWEEP_TAG:-r2}"; S="${SAIF_DIR:-saif_r3}"
if [ "$TAG" = r2 ]; then NS="${NETLIST_SRC:-saif_r2}"; else NS=none; fi
mkdir -p "$E/$S"
python3 - "$E" "$R" "$TAG" "$@" > "$E/$S/jobs.tsv" <<'PY'
import json, sys, pathlib
E, R, tag, only = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3], set(sys.argv[4:])
s = json.load(open(f"{E}/logs/sweep_exact_{tag}/state.json"))
for k, v in sorted(s.items(), key=lambda kv: (not kv[0].startswith("RV64"), kv[0])):
    if only and k not in only:
        continue
    assert v["done"] and v["history"][-1]["ok"], k
    xpr = sorted((R / "RV-IM100_RTL/project_files/.sweep" / tag / k).glob("*.xpr"))
    assert len(xpr) == 1, k
    var, bench = k.rsplit("_", 1)
    print("\t".join([var, bench, str(xpr[0].relative_to(R / "RV-IM100_RTL" / "project_files"))]))
PY
echo "=== $(wc -l < "$E/$S/jobs.tsv") builds, $P in parallel, tag $TAG -> $S, netlist source $NS, $(date)"
job() {
  IFS=$'\t' read -r v b xpr <<< "$1"
  [ -s "$E/$S/${v}_${b}/power_saif_hier.rpt" ] && { echo "skip ${v}_${b}"; return; }
  SAIF_DIR="$S" NETLIST_SRC="$NS" timeout 43200 bash "$E/scripts/saif_v3.sh" "$v" "$b" "$xpr" \
    > "$E/$S/${v}_${b}.log" 2>&1
  echo "$(date +%m-%d_%H:%M) $(tail -1 "$E/$S/${v}_${b}.log")"
}
export -f job; export E S NS
xargs -d '\n' -P "$P" -I{} bash -c 'job "$@"' _ {} < "$E/$S/jobs.tsv"
echo "=== finished $(date)"
