#!/usr/bin/env bash
# R2: huffbench, slre and wikisort with the 12 KB stack (R1 T5,
# revision_0922/T5/link_12KBstack.ld), on the R2 simulators (build/socs_*) and,
# as the reproduction check, on the frozen R1 simulators (build_r1_frozen/socs_*).
# Images: build/embench_12k/<isa>/ from
#   EMBENCH_OUT=build/embench_12k EMBENCH_LD=../revision_0922/T5/link_12KBstack.ld \
#   EMBENCH_ONLY="huffbench slre wikisort" scripts/build_embench.sh
# Out: logs/r2_embench_sim/stack12k/{r1,r2}.csv (variant,bench,status,cycles,instret).
set -uo pipefail
E="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; O="$E/logs/r2_embench_sim/stack12k"; mkdir -p "$O"
one() {
  set=$1 v=$2 b=$3
  case $set in r1) exe="$E/build_r1_frozen/socs_$v/Vsim_top";; r2) exe="$E/build/socs_$v/Vsim_top";; esac
  isa="rv${v:2:2}$([[ $v == *IM* ]] && echo im || echo i)"; w="$O/$set/$v"; mkdir -p "$w"
  [ -x "$exe" ] || { echo "$set,socs_$v,$b,NO-SIM,,"; return; }
  "$exe" +HEX="$E/build/embench_12k/$isa/$b.hex" +HALT_ADDR=10012000 +UART="$w/$b.uart" \
     +PROF="$w/$b.prof" +MAX_CYCLES=400000000 > "$w/$b.out" 2>&1
  python3 - "$set" "$v" "$b" "$w/$b.uart" <<'PY'
import re,sys,os
s,v,b,u=sys.argv[1:]; t=open(u).read() if os.path.exists(u) else ""
m=re.search(r"EMBENCH\s+([0-9a-f]+)\s+([0-9a-f]+)\s+(ok|BAD)",t)
print(f"{s},socs_{v},{b},"+(f"{'ok' if m.group(3)=='ok' else 'VERIFY-FAIL'},{int(m.group(1),16)},{int(m.group(2),16)}" if m else "NO-RESULT,,"))
PY
}
export -f one; export E O
for s in r1 r2; do for v in RV32I_5SP RV32IM_5SP RV32IM_6SP RV32IM_7SP RV32IM_7SP_BRAM RV32IM_7SP_BRAM_Opt RV32IM_8SP RV32IM_8SP_withoutOpt \
  RV64I_5SP RV64IM_5SP RV64IM_6SP RV64IM_7SP RV64IM_7SP_BRAM RV64IM_7SP_BRAM_Opt RV64IM_8SP RV64IM_8SP_withoutOpt; do
  for b in huffbench slre wikisort; do echo "$s $v $b"; done; done; done \
| xargs -P 6 -n 3 bash -c 'one "$@"' _ > "$O/all.txt"
for s in r1 r2; do { echo variant,bench,status,cycles,instret; grep "^$s," "$O/all.txt" | cut -d, -f2- | sort; } > "$O/$s.csv"; done
cut -d, -f1,4 "$O/all.txt" | sort | uniq -c
