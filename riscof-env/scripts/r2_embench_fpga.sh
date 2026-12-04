#!/usr/bin/env bash
# R2: the five FPGA Embench bitstreams of each variant (80 builds) on the R2 RTL.
#
# As in R1 (scripts/embench_fpga_all.sh), each build is a copy of the variant's
# CoreMark project at the CoreMark run clock: here the converged R2 CoreMark copy
# RV-IM100_RTL/project_files/.sweep/r2/<v>_coremark (R2 RTL, PLL and BAUD_DIV already at the R2
# CoreMark clock, logs/sweep_exact_r2/state.json).  Embench images are
# clock-independent (cycles from mcycle) and are the R1 images,
# build/embench_fpga/<isa>/<bench>.mem.  The R1 projects are not touched.
#
# Out: bitstream/r2/embench/<RV32|RV64>/<v>/<v>_embench_<b>.bit, MANIFEST.csv in
# the R1 format, logs in logs/r2_embench_fpga/.  Resumable.
#   scripts/r2_embench_fpga.sh [-P 4]
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
P=4; [ "${1:-}" = "-P" ] && P="$2"
TAG="${SWEEP_TAG:-r2}"   # SWEEP_TAG=r2_stubfree: from .sweep/r2_stubfree/<v>_coremark into bitstream/r2_stubfree/embench
OUT="$R/bitstream/$TAG/embench"; LOGS="$E/logs/${TAG}_embench_fpga"; mkdir -p "$OUT" "$LOGS"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
python3 - "$E" "$TAG" > "$LOGS/jobs.tsv" <<'PY'
import json, sys
s = json.load(open(f"{sys.argv[1]}/logs/sweep_exact_{sys.argv[2]}/state.json"))
for k, v in sorted(s.items()):
    if not k.endswith("_coremark"):
        continue
    h = v["history"][-1]; assert v["done"] and h["ok"], k
    var = k[:-len("_coremark")]
    isa = "rv%s%s" % (var[2:4], "im" if "IM" in var else "i")
    for b in ("matmult-int", "crc32", "nettle-aes", "statemate", "md5sum"):
        print("\t".join([var, isa, b, f"{h['clk']:.6f}"]))
PY
one() {
  IFS=$'\t' read -r v isa b clk <<< "$1"
  tag="${v}_${b}"; arch="RV${v:2:2}"
  bit="$OUT/$arch/$v/${v}_embench_${b}.bit"
  [ -s "$bit" ] && { echo "$tag already built"; return; }
  mem="$E/build/embench_fpga/$isa/$b.mem"
  [ -s "$mem" ] || { echo "!! $tag: no image $mem"; return; }
  src="$R/RV-IM100_RTL/project_files/.sweep/$TAG/${v}_coremark"; work="$R/RV-IM100_RTL/project_files/.sweep/$TAG/${v}_embench_${b}"
  if [ ! -d "$work" ]; then
    cp -a "$src" "$work"
    rm -rf "$work"/*.runs "$work"/*.cache "$work"/*.hw "$work"/*.sim
    find "$work" -name '*.mem' -not -path '*.gen*' -delete 2>/dev/null
  fi
  cp "$mem" "$work/$b.mem"
  python3 - "$work" "$b.mem" <<'PY'
import re,sys,pathlib
proj,image=sys.argv[1],sys.argv[2]
skip=re.compile(r"\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/")
for f in [x for x in pathlib.Path(proj).rglob("Instruction_Memory.v") if not skip.search(str(x))]:
    t=f.read_text(errors="replace")
    f.write_text(re.sub(r'(\$readmemh\("\./)[^"]+(")',lambda m:m.group(1)+image+m.group(2),t))
PY
  WX=$(find "$work" -maxdepth 1 -name '*.xpr' | head -1)
  rm -f "$work"/*.lock
  t0=$(date +%s)
  timeout 7200 vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/bitstream_impl.tcl" \
    -tclargs "$WX" "$clk" "$work/$b.mem" "$bit" reimpl > "$LOGS/$tag.log" 2>&1
  wns=$(grep '^CLOCK name=clk_out1' "$LOGS/$tag.log" | head -1 | sed -n 's/.*wns=\([^ ]*\).*/\1/p')
  if [ -s "$bit" ]; then echo "$tag ${clk} WNS=${wns:-?} $(( $(date +%s) - t0 ))s"
  else echo "!! $tag FAILED (WNS=${wns:-?})"; fi
}
export -f one; export E R OUT LOGS TAG
xargs -d '\n' -P "$P" -I{} bash -c 'one "$@"' _ {} < "$LOGS/jobs.tsv"
python3 - "$E" "$R" "$TAG" <<'PY'
import csv, glob, os, re, sys
E, R, TAG = sys.argv[1:]
rows = []
for line in open(f"{E}/logs/{TAG}_embench_fpga/jobs.tsv"):
    v, isa, b, clk = line.rstrip("\n").split("\t")
    arch = "RV" + v[2:4]; rel = f"{arch}/{v}/{v}_embench_{b}.bit"
    log = open(f"{E}/logs/{TAG}_embench_fpga/{v}_{b}.log", errors="replace").read() if os.path.exists(f"{E}/logs/{TAG}_embench_fpga/{v}_{b}.log") else ""
    m = re.search(r"^CLOCK name=clk_out1\S* mhz=(\S+) wns=(\S+)", log, re.M)
    ok = os.path.exists(f"{R}/bitstream/{TAG}/embench/{rel}")
    rows.append(dict(variant=v, benchmark=b, bitstream=os.path.basename(rel), path=rel, isa=isa,
                     variant_clock_mhz=clk, build_clock_mhz=clk, wns_ns=m.group(2) if m else "",
                     note="" if ok and m and float(m.group(2)) >= 0 else ("FAILS TIMING" if m else "NO BITSTREAM")))
with open(f"{R}/bitstream/{TAG}/embench/MANIFEST.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("manifest:", len(rows), "rows,", sum(not r["note"] for r in rows), "meet timing")
PY
