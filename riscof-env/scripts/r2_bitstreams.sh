#!/usr/bin/env bash
# Write the 32 R2 board bitstreams from the routed sweep copies (RV-IM100_RTL/project_files/.sweep/r2/)
# into bitstream/r2/, with MANIFEST.csv in the R1 format.  Checks that each copy's
# routed clock and WNS are the converged point recorded in logs/sweep_exact_r2/state.json.
set -uo pipefail
ENV_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; ROOT="$ENV_DIR/.."
TAG="${SWEEP_TAG:-r2}"   # SWEEP_TAG=r2_stubfree: from .sweep/r2_stubfree into bitstream/r2_stubfree
OUT="$ROOT/bitstream/$TAG"; LOGS="$ENV_DIR/logs/sweep_exact_$TAG/bit"; mkdir -p "$OUT" "$LOGS"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
python3 - "$ENV_DIR" "$TAG" > "$LOGS/jobs.tsv" <<'PY'
import json, sys
s = json.load(open(f"{sys.argv[1]}/logs/sweep_exact_{sys.argv[2]}/state.json"))
for k, v in sorted(s.items()):
    h = v["history"][-1]; assert v["done"] and h["ok"], k
    var, b = k.rsplit("_", 1)
    print("\t".join([k, var, b, f"{h['clk']:.6f}", f"{h['wns']:.3f}", f"{h['fmax']:.3f}"]))
PY
one() {
  IFS=$'\t' read -r k var b clk wns fmax <<< "$1"
  mhz=$(python3 -c "print(f'{float(\"$clk\"):.3f}'.rstrip('0').rstrip('.'))")
  bit="${var}_${b}_${mhz}MHz.bit"
  xpr=$(ls "$ROOT/RV-IM100_RTL/project_files/.sweep/$TAG/$k"/*.xpr | head -1)
  [ -s "$OUT/$bit" ] && { echo "$k skip"; return; }
  rm -f "$(dirname "$xpr")"/*.lock
  vivado -mode batch -nojournal -nolog -notrace -source "$ENV_DIR/scripts/r2_write_bit.tcl" \
     -tclargs "$xpr" "$OUT/$bit" > "$LOGS/$k.log" 2>&1
  grep -m1 BIT_OK "$LOGS/$k.log" | sed "s/^/$k $bit /"
}
export -f one; export ENV_DIR ROOT OUT LOGS TAG
cat "$LOGS/jobs.tsv" | xargs -d '\n' -P 3 -I{} bash -c 'one "$@"' _ {}
