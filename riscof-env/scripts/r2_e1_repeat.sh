#!/usr/bin/env bash
# E1 (reviewer R3-3a): repeated implementations under identical conditions.
#
# The 16 Dhrystone SoC builds at their converged stub-free clock
# (logs/sweep_exact_r2_stubfree/state.json, frozen RTL r2-rtl-freeze-3), each run N
# times from scratch with the exact flow of the step-6 sweep: scripts/sweep_exact.sh
# copies the source project into a NEW working directory RV-IM100_RTL/project_files/.sweep/e1_run<N>/
# (runs/cache deleted), probes the PLL, builds the image for the exact clock, and
# scripts/reimage_impl.tcl resets synthesis and implementation (incremental off)
# and implements with the project's own strategies (Flow_PerfOptimized_high /
# Performance_ExplorePostRoutePhysOpt), maxThreads = nproc, on this machine with
# Vivado 2025.2.  No seed or directive is changed.  Reports per run:
# logs/sweep_exact_e1_run<N>/<build>/f<MHz>/{timing,utilization,power}.rpt.
#   scripts/r2_e1_repeat.sh [-n 3] [-P 4]
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
N=3; P=4
while [ $# -gt 0 ]; do case "$1" in -n) N="$2"; shift 2;; -P) P="$2"; shift 2;; *) echo "usage: $0 [-n N] [-P P]"; exit 2;; esac; done
mkdir -p "$E/logs/r2_e1"
python3 - "$E" "$N" > "$E/logs/r2_e1/jobs.tsv" <<'PY'
import json, sys
s = json.load(open(f"{sys.argv[1]}/logs/sweep_exact_r2_stubfree/state.json"))
keys = sorted((k for k in s if k.endswith("_dhrystone")), key=lambda k: (not k.startswith("RV64"), k))
for run in range(1, int(sys.argv[2]) + 1):
    for k in keys:
        h = s[k]["history"][-1]; assert s[k]["done"] and h["ok"], k
        print("\t".join([str(run), k[:-len("_dhrystone")], f"{h['target']:g}"]))
PY
one() {
  IFS=$'\t' read -r run v f <<< "$1"
  out="$E/logs/sweep_exact_e1_run$run/${v}_dhrystone"
  [ -s "$out/f$f/utilization.rpt" ] && { echo "run$run $v skip"; return; }
  t0=$(date +%s)
  r=$(SWEEP_TAG="e1_run$run" bash "$E/scripts/sweep_exact.sh" "$v" dhrystone "$f" 2>&1 | grep -E '^\s+[0-9.]+\s+[0-9.]+\s' | tail -1)
  echo "run$run $v $r ($(( $(date +%s) - t0 ))s)"
}
export -f one; export E
xargs -d '\n' -P "$P" -I{} bash -c 'one "$@"' _ {} < "$E/logs/r2_e1/jobs.tsv"
echo "=== E1 finished $(date)"
