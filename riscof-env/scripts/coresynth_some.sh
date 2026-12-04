#!/usr/bin/env bash
# Core-only synthesis of named variants into a chosen log directory, so the R1
# logs in logs/coresynth are never overwritten.
#   scripts/coresynth_some.sh <logdir> <variant> [<variant> ...]
set -uo pipefail
ENV_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO=${REPO:-$ENV_DIR/../RV-IM100}   # override to synthesize an alternate tree (e.g. ablation copies)
LOGS=$(realpath -m "$1"); shift
mkdir -p "$LOGS"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
one() {
    local name=$1 xpr
    xpr=$(find "$REPO/RV${name:2:2}s/cores/$name" -maxdepth 2 -name '*.xpr' | grep -v archive | head -1)
    rm -f "${xpr%.xpr}.lock"
    echo ">>> $name $(date +%H:%M:%S)"
    timeout 3600 vivado -mode batch -nojournal -nolog -notrace \
        -source "$ENV_DIR/scripts/core_synth.tcl" -tclargs "$xpr" > "$LOGS/$name.log" 2>&1
    echo "<<< $name rc=$? $(grep -m1 -oE 'DONE|READONLY_SKIP' "$LOGS/$name.log") $(date +%H:%M:%S)"
}
export -f one; export ENV_DIR REPO LOGS
printf '%s\n' "$@" | xargs -P "${PAR:-2}" -I{} bash -c 'one {}'
echo "=== finished $(date) ==="
