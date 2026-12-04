#!/usr/bin/env bash
# Core-only re-synthesis after the misaligned-trap fix: 8 RV64 cores plus the
# unchanged RV32IM_8SP as a reproducibility control.  Logs go to
# logs/r2_ma/coresynth so the R1 logs in logs/coresynth stay untouched.
set -uo pipefail
ENV_DIR=/home/khwl/Desktop/RV-IM100/riscof-env
REPO=$ENV_DIR/../RV-IM100
LOGS=$ENV_DIR/logs/r2_ma/coresynth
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
printf '%s\n' RV32IM_8SP RV64IM_8SP RV64I_5SP RV64IM_5SP RV64IM_6SP RV64IM_7SP \
    RV64IM_7SP_BRAM RV64IM_7SP_BRAM_Opt RV64IM_8SP_withoutOpt | xargs -P 2 -I{} bash -c 'one {}'
echo "=== finished $(date) ==="
