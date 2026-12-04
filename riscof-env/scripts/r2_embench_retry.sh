#!/usr/bin/env bash
# R2: rebuild Embench bitstreams that missed timing at the variant's CoreMark
# clock, at a lower clock they close at (R1 precedent: scripts/embench_retry.sh,
# RV64IM_5SP nettle-aes at 30 MHz).  Embench times with mcycle, so the cycle
# count does not depend on the clock; only BAUD_DIV has to follow it.
#
# Works in the R2 copy RV-IM100_RTL/project_files/.sweep/<tag>/<v>_embench_<b> (created by
# scripts/r2_embench_fpga.sh).  For each start clock the PLL's exact output is
# probed (probe_pll.tcl), BAUD_DIV = round(exact/115200), and the build is
# re-implemented; if it still fails, the clock drops by 1 MHz (3 tries at most).
# The failed attempt's log is kept as <v>_<b>.f<clk>.log.  The Embench
# MANIFEST.csv row gets build_clock_mhz, wns_ns and the R1 note.
#   scripts/r2_embench_retry.sh <variant> <bench> <start_mhz> [...]
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
TAG="${SWEEP_TAG:-r2}"   # SWEEP_TAG=r2_stubfree: copies .sweep/r2_stubfree, bitstream/r2_stubfree/embench
OUT="$R/bitstream/$TAG/embench"; LOGS="$E/logs/${TAG}_embench_fpga"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
one() {
  v="$1"; b="$2"; clk="$3"; arch="RV${v:2:2}"; tag="${v}_${b}"
  work="$R/RV-IM100_RTL/project_files/.sweep/$TAG/${v}_embench_${b}"; bit="$OUT/$arch/$v/${v}_embench_${b}.bit"
  WX=$(find "$work" -maxdepth 1 -name '*.xpr' | head -1)
  [ -z "$WX" ] && { echo "!! $tag: no project at $work"; return; }
  for try in 1 2 3; do
    [ -f "$LOGS/$tag.log" ] && mv "$LOGS/$tag.log" "$LOGS/$tag.f$(grep -m1 '^CLOCK name=clk_out1' "$LOGS/$tag.log" | sed -n 's/.*mhz=\([^ ]*\).*/\1/p').log"
    rm -f "$work"/*.lock
    exact=$(vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/probe_pll.tcl" -tclargs "$WX" "$clk" 2>&1 \
            | sed -n 's/^PROBE .*exact=\([0-9.]*\).*/\1/p')
    [ -z "$exact" ] && { echo "!! $tag: PLL probe failed at $clk"; return; }
    baud=$(python3 -c "print(round($exact*1e6/115200))")
    python3 - "$work" "$baud" <<'PY'
import re,sys,pathlib
proj,baud=sys.argv[1],int(sys.argv[2])
skip=re.compile(r"\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/")
n=0
for u in [x for x in pathlib.Path(proj).rglob("UART_TX.v") if not skip.search(str(x))]:
    s=u.read_text(errors="replace"); m=re.search(r"(BAUD_DIV\s*=\s*)(\d+)",s)
    if m: u.write_text(s[:m.start(2)]+str(baud)+s[m.end(2):]); n+=1
assert n>=1, "no BAUD_DIV found"
PY
    echo ">>> $tag try $try at $clk (exact $exact, BAUD_DIV $baud)  $(date +%H:%M:%S)"
    rm -f "$work"/*.lock
    timeout 7200 vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/bitstream_impl.tcl" \
      -tclargs "$WX" "$exact" "$work/$b.mem" "$bit" reimpl > "$LOGS/$tag.log" 2>&1
    wns=$(grep -m1 '^CLOCK name=clk_out1' "$LOGS/$tag.log" | sed -n 's/.*wns=\([^ ]*\).*/\1/p')
    echo "<<< $tag at $exact  WNS=${wns:-?}"
    if [ -n "$wns" ] && python3 -c "import sys; sys.exit(0 if float('$wns')>=0 else 1)"; then
      flock "$OUT/.manifest.lock" python3 - "$OUT/MANIFEST.csv" "$v" "$b" "$exact" "$wns" "$baud" <<'PY'
import csv,sys
m,v,b,clk,wns,baud=sys.argv[1:]
rows=list(csv.DictReader(open(m))); hit=0
for r in rows:
    if r["variant"]==v and r["benchmark"]==b:
        r["build_clock_mhz"]=f"{float(clk):.6f}"; r["wns_ns"]=wns
        r["note"]=f"reduced clock: did not close at the variant clock (BAUD_DIV {baud})"; hit+=1
assert hit==1
with open(m,"w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
PY
      return
    fi
    clk=$(python3 -c "import math; print(math.ceil(float('$clk'))-1)")
  done
  echo "!! $tag did not close in 3 tries"
}
args=("$@"); jobs=()
for ((i=0; i<${#args[@]}; i+=3)); do one "${args[i]}" "${args[i+1]}" "${args[i+2]}" & jobs+=($!); done
wait "${jobs[@]}"
echo "=== retry finished $(date) ==="
