#!/usr/bin/env bash
# E4 (reviewer R1-2a): energy at an equal BRAM count.  The BRAM differences between the
# Dhrystone builds come from a 19-word trap-handler stub at data[7000..7018] in some
# Instruction_Memory.v copies (revision_r2/E3_E5_findings.md).  No benchmark executes it, so
# adding or removing it changes the ROM's BRAM count and nothing else.  This builds
# experimental copies -- never the reported RTL -- with the stub added or removed:
#   copy RV-IM100_RTL/project_files/.sweep/r2/<key> -> RV-IM100_RTL/project_files/.sweep/e4/<key>_<mode>stub, patch
#   Instruction_Memory.v, re-implement at the build's R2 clock (logs/sweep_exact_r2/state.json)
#   with the same project strategy (scripts/bitstream_impl.tcl reimpl).
# One build at a time, and only with >= E4_MIN_GB free (SAIF captures may run alongside).
#   scripts/r2_e4_build.sh KEY:add|remove ...   -> logs/r2_e4/<key>_<mode>stub.log, summary.tsv
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; R="$E/.."
L="$E/logs/r2_e4"; mkdir -p "$L" "$R/RV-IM100_RTL/project_files/.sweep/e4" "$R/bitstream/e4"
source /tools/Xilinx/2025.2/Vivado/settings64.sh
STUBSRC="$R/RV-IM100_RTL/project_files/.sweep/r2/RV64IM_7SP_BRAM_dhrystone"
for job in "$@"; do
  key="${job%%:*}"; mode="${job##*:}"; tag="${key}_${mode}stub"
  src="$R/RV-IM100_RTL/project_files/.sweep/r2/$key"; work="$R/RV-IM100_RTL/project_files/.sweep/e4/$tag"
  bit="$R/bitstream/e4/$tag.bit"
  [ -s "$bit" ] && { echo "skip $tag"; continue; }
  if [ ! -d "$work" ]; then
    mkdir -p "$work"
    rsync -a --exclude='*.runs' --exclude='*.cache' --exclude='*.hw' --exclude='*.sim' "$src/" "$work/"
  fi
  python3 - "$work" "$mode" "$STUBSRC" <<'PY' || { echo "!! $tag patch failed"; continue; }
import pathlib, re, sys
work, mode, stubsrc = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3])
skip = re.compile(r"\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/")
def imem(p):
    fs = [f for f in p.rglob("Instruction_Memory.v") if not skip.search(str(f))]
    assert len(fs) == 1, fs
    return fs[0]
STUB = re.compile(r"^[ \t]*data\[\s*70(0\d|1[0-8])\s*\]\s*=.*\n", re.M)
def live_stub(t):
    # stub lines outside /* */ comments
    out = []; pos = 0
    for m in STUB.finditer(t):
        if t.rfind("/*", 0, m.start()) <= t.rfind("*/", 0, m.start()):
            out.append(m)
    return out
f = imem(work); t = f.read_text(errors="replace")
have = live_stub(t)
if mode == "remove":
    if not have:
        print("already without stub"); sys.exit(0)
    assert len(have) == 19, len(have)
    for m in reversed(have):
        t = t[:m.start()] + t[m.end():]
    assert not live_stub(t)
elif mode == "add":
    if have:
        assert len(have) == 19; print("already with stub"); sys.exit(0)
    st = imem(stubsrc).read_text(errors="replace")
    lines = "".join(m.group(0) for m in live_stub(st)); assert lines.count("\n") == 19
    m = re.search(r'^[ \t]*\$readmemh\([^;]*\);[^\n]*\n', t, re.M); assert m
    t = t[:m.end()] + lines + t[m.end():]
    assert len(live_stub(t)) == 19
else:
    raise SystemExit("mode must be add or remove")
f.write_text(t); print("patched", f, mode)
PY
  clk=$(python3 -c "import json;print(json.load(open('$E/logs/sweep_exact_r2/state.json'))['$key']['history'][-1]['clk'])")
  img=$(grep -ho 'readmemh("\./[^"]*' $(find "$work" -name Instruction_Memory.v | grep -vE '\.cache/|\.runs/|\.gen/|\.ip_user_files/|\.sim/') | sed 's#readmemh("./##')
  mem=$(find "$work" -name "$img" -not -path '*.runs*' | head -1)
  WX=$(find "$work" -maxdepth 1 -name '*.xpr' | head -1); rm -f "$work"/*.lock
  while [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -lt "${E4_MIN_GB:-14}" ]; do sleep 60; done
  echo ">>> $tag at $clk MHz  $(date +%H:%M)"
  timeout 7200 vivado -mode batch -nojournal -nolog -notrace -source "$E/scripts/bitstream_impl.tcl" \
    -tclargs "$WX" "$clk" "$mem" "$bit" reimpl > "$L/$tag.log" 2>&1
  wns=$(grep -m1 '^CLOCK name=clk_out1' "$L/$tag.log" | sed -n 's/.*wns=\([^ ]*\).*/\1/p')
  ut=$(ls "$work"/*.runs/impl_1/*_utilization_placed.rpt 2>/dev/null | head -1)
  bram=$([ -n "$ut" ] && awk -F'|' '/^\| Block RAM Tile /{gsub(/ /,"",$3);print $3;exit}' "$ut")
  printf "%s\t%s\t%s\t%s\t%s\n" "$tag" "$clk" "${wns:-?}" "${bram:-?}" "$([ -s "$bit" ] && echo bit || echo NO-BIT)" | tee -a "$L/summary.tsv"
done
echo "=== E4 builds finished $(date)"
