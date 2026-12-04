#!/usr/bin/env bash
# E2 (R3-3c): out-of-context post-route results for the 16 RV-IM100 cores and
# the comparison cores.  The core projects are copied to RV-IM100_RTL/project_files/.sweep/e2/ and
# only the copies are run; reports go to logs/r2_e2/<name>/.
#   scripts/r2_e2_all.sh [name ...]      (default: all)    PAR=4 by default
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/../RV-IM100_RTL/project_files"; C="$E/../comparison_cores"
L="$E/logs/r2_e2"; S="$R/.sweep/e2"
mkdir -p "$L" "$S"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
TCL="$E/scripts/r2_e2_route.tcl"

rvim() {  # variant
  local v=$1 src dst xpr
  src="$R/RV${v:2:2}s/cores/$v"; dst="$S/$v"
  rm -rf "$dst"; cp -a "$src" "$dst"
  xpr=$(find "$dst" -maxdepth 2 -name '*.xpr' | grep -v archive | head -1); rm -f "${xpr%.xpr}.lock"
  mkdir -p "$L/$v"; cd "$L/$v" || return 1
  timeout 7200 vivado -mode batch -nojournal -nolog -notrace -source "$TCL" \
    -tclargs rvim "$xpr" "$L/$v" "$dst" > "$L/$v.log" 2>&1
}
ext() {  # name synthmode top clkport sources...
  local n=$1 m=$2; shift 2
  local top=$1 clk=$2; shift 2
  mkdir -p "$L/${n}_$m"; cd "$L/${n}_$m" || return 1
  timeout 7200 vivado -mode batch -nojournal -nolog -notrace -source "$TCL" \
    -tclargs ext "$n" "$top" "$clk" "$m" "$L/${n}_$m" "$S/ext_${n}_$m" "$@" > "$L/${n}_$m.log" 2>&1
}
post() {  # job dcpdir: post-route phys_opt; on a crash retry once with 1 thread
  local j=$1 d=$2 t
  for t in 4 1; do
    (cd "$L/$j" && timeout 3600 vivado -mode batch -nojournal -nolog -notrace \
       -source "$E/scripts/r2_e2_postroute.tcl" -tclargs "$d" "$L/$j" $t > "$L/$j.post$t.log" 2>&1)
    grep -q '^E2_OK' "$L/$j.post$t.log" && { cp "$L/$j.post$t.log" "$L/$j.post.log"; return 0; }
  done
  return 1
}
one() {
  local job=$1 t0 d; t0=$(date +%H:%M:%S)
  case $job in
    picorv32_*_4ns) export E2_PERIOD=4.000; ext picorv32 "$(cut -d_ -f2 <<<"$job")_4ns" picorv32_top clk "$C/picorv32/picorv32.v" "$C/synth/picorv32/picorv32_top.v" ;;
    picorv32_*)  ext picorv32 "${job#*_}" picorv32_top clk "$C/picorv32/picorv32.v" "$C/synth/picorv32/picorv32_top.v" ;;
    rvcorep_*)   ext rvcorep  "${job#*_}" RVCore CLK "$C/rvcorep_orig/rvcorep_ver053/proc.v" ;;
    vexriscv_nodebug_*) ext vexriscv_nodebug "${job##*_}" VexRiscv clk "$C/generated/VexRiscv_FullNoMmuNoCache_NoDebug.v" ;;
    vexriscv_*)  ext vexriscv "${job#*_}" VexRiscv clk "$C/generated/VexRiscv_FullNoMmuNoCache.v" ;;
    *)           rvim "$job" ;;
  esac
  case $job in RV*) d="$S/$job" ;; vexriscv_nodebug_*) d="$S/ext_vexriscv_nodebug_${job##*_}" ;; *) d="$S/ext_$job" ;; esac
  if grep -q '^E2_ROUTED_OK' "$L/$job.log"; then post "$job" "$d"; fi
  echo "<<< $job $t0-$(date +%H:%M:%S) $(grep -m1 -oE 'E2_ROUTED_OK|E2_FAIL.*' "$L/$job.log") $(grep -m1 '^E2_ROUTE clk' "$L/$job.log" | grep -oE 'fmax=[0-9.]+') final:$(grep -m1 '^E2_FINAL clk' "$L/$job.post.log" 2>/dev/null | grep -oE 'fmax=[0-9.]+' || echo none)"
}
export -f one rvim ext post; export E R C L S TCL

if (($#)); then JOBS=("$@"); else
  JOBS=(RV32I_5SP RV32IM_5SP RV32IM_6SP RV32IM_7SP RV32IM_7SP_BRAM RV32IM_7SP_BRAM_Opt RV32IM_8SP_withoutOpt RV32IM_8SP
        RV64I_5SP RV64IM_5SP RV64IM_6SP RV64IM_7SP RV64IM_7SP_BRAM RV64IM_7SP_BRAM_Opt RV64IM_8SP_withoutOpt RV64IM_8SP)
  for m in r1 perf; do JOBS+=(picorv32_$m rvcorep_$m vexriscv_$m vexriscv_nodebug_$m); done
fi
echo "=== E2: ${#JOBS[@]} jobs, ${PAR:-4} at a time, $(date) ==="
printf '%s\n' "${JOBS[@]}" | xargs -P "${PAR:-4}" -I{} bash -c 'one {}'
echo "=== finished $(date) ==="
