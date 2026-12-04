#!/usr/bin/env bash
# SAIF capture, v3 (R2) -- zero-delay netlist simulation, PC located from the netlist.
#
# Differences from saif_v2.sh, and why:
#   * NO SDF.  write_verilog -mode timesim -sdf_anno true puts $sdf_annotate("netlist.sdf")
#     in the netlist, so the v1/v2 captures (R1 and the first R2 pass) were in fact
#     slow-corner timing simulations, although the paper states "without SDF".  With
#     SDF, timing checks fired (up to ~20k violations) and several cores hung or
#     restarted (R2 first pass: 5 of 32 diverged from the RTL; RV64IM_8SP_withoutOpt
#     Dhrystone froze at 170 us).  The same netlist without SDF runs as the RTL does.
#     The $sdf_annotate line is stripped from a copy of the netlist; nothing else changes.
#   * The PC bus is found in the netlist (scripts/saif_pcport.py): the ProgramCounter
#     output driven by the pc_reg flip-flops, with its bit offset (Vivado drops constant
#     low bits, so Q[0] can be PC bit 1..5).  v2 assumed a port named Q, which on
#     RV32IM_7SP is a 1-bit input.
#   * The PC is also sampled every 50 us from release to the window, so a divergence
#     can be located without re-running.
# Timeline, window and power step are those of v2.
#
#   $1 variant  $2 bench  $3 xpr (relative to RV-IM100/)  [$4 window_us, default 100]
#   Netlist: ${NETLIST_SRC:-saif_r2}/<v>_<b>/netlist.v (written from the same routed run) if present,
#   else written here from the project's routed run.  A campaign on new implementations
#   (e.g. SWEEP_TAG=r2_stubfree) must set NETLIST_SRC=none, or it would reuse the old netlist.  Output: ${SAIF_DIR:-saif_r3}/<v>_<b>/.
set -uo pipefail
ENV_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; ROOT="$ENV_DIR/.."
source /tools/Xilinx/2025.2/Vivado/settings64.sh
V="$1"; B="$2"; XPR="$ROOT/RV-IM100_RTL/project_files/$3"; WIN="${4:-100}"
W="$ENV_DIR/${SAIF_DIR:-saif_r3}/${V}_${B}"
mkdir -p "$W"; cd "$W" || exit 1
rm -f "$(dirname "$XPR")"/*.lock

SRC="$ENV_DIR/${NETLIST_SRC:-saif_r2}/${V}_${B}"
if [ ! -s netlist.v ]; then
  if [ -s "$SRC/netlist.v" ]; then
    grep -v '\$sdf_annotate' "$SRC/netlist.v" > netlist.v; cp "$SRC/netlist.log" netlist.log
  else
    vivado -mode batch -nojournal -nolog -notrace -source "$ENV_DIR/scripts/saif_netlist.tcl" \
           -tclargs "$XPR" "$W" > netlist.log 2>&1
    sed -i '/\$sdf_annotate/d' netlist.v; rm -f netlist.sdf
  fi
fi
[ -s netlist.v ] || { echo "!! $V/$B netlist failed"; exit 1; }
grep -q '\$sdf_annotate' netlist.v && { echo "!! $V/$B netlist still annotates SDF"; exit 1; }
TOP=$(sed -n 's/^TOP //p' netlist.log | head -1)
[ -n "$TOP" ] || { echo "!! $V/$B no top"; exit 1; }
read -r PCBUS PCW PCOFF < <(python3 "$ENV_DIR/scripts/saif_pcport.py" netlist.v)
[ -n "${PCBUS:-}" ] || { echo "!! $V/$B no PC bus in netlist"; exit 1; }
echo "$PCBUS $PCW $PCOFF" > pcport.txt

cp "$XILINX_VIVADO/data/verilog/src/glbl.v" . 2>/dev/null
sed "s/@TOP@/$TOP/" "$ENV_DIR/scripts/tb_saif.v.in" > tb_saif.v
if [ ! -f xsim.dir/tb_ns/xsimk ]; then
  # At most two compiles at a time, and only with memory to spare: xelab on an RV64 netlist peaks
  # at 6.5-7.5 GB, and five concurrent compiles exhausted the 30 GB machine on 2026-11-11
  # (OOM kills, then a hard freeze).  The simulations themselves need ~1.6 GB each.
  # Two compile slots (.elab.lock and .elab.lock.1); a compile starts only with >= ELAB_MIN_GB free.
  L="$ENV_DIR/${SAIF_DIR:-saif_r3}/.elab.lock"; done_elab=0
  while [ $done_elab = 0 ]; do
    for slot in "$L" "$L.1"; do
      exec {fd}>"$slot"
      if flock -n $fd; then
        while [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -lt "${ELAB_MIN_GB:-10}" ]; do sleep 30; done
        xvlog netlist.v glbl.v tb_saif.v > xvlog.log 2>&1
        xelab -relax -debug typical -mt auto -L simprims_ver -L unisims_ver -L secureip \
              tb_saif glbl -s tb_ns > xelab.log 2>&1
        flock -u $fd; exec {fd}>&-; done_elab=1; break
      fi
      exec {fd}>&-
    done
    [ $done_elab = 1 ] || sleep 20
  done
fi
[ -f xsim.dir/tb_ns/xsimk ] || { echo "!! $V/$B elaborate failed"; exit 1; }
grep -qi "SDF backannotation" xelab.log && { echo "!! $V/$B SDF was annotated"; exit 1; }

cat > cap.tcl <<TCL
proc pcv {} { global pcq; return [get_value -radix hex \$pcq] }
set pcq ""
foreach sc [get_scopes /tb_saif/dut/*] {
  foreach o [get_objects -quiet \$sc/program_counter/*] {
    if {[string trim [lindex [split \$o /] end]] eq [string trim {$PCBUS}]} { set pcq \$o; break }
  }
  if {\$pcq ne ""} break
}
puts "PCOBJ {\$pcq} width=$PCW offset=$PCOFF"
if {\$pcq eq ""} { puts "PCOBJ_MISSING"; quit }
run 70 us
set cands [get_objects -r /tb_saif/dut/*benchmark_start*]
set bs ""
foreach c \$cands { if {![string match "*_reg*" \$c]} { set bs \$c; break } }
if {\$bs eq "" && [llength \$cands]} { set bs [lindex \$cands 0] }
if {\$bs eq ""} { puts "NO_BENCHMARK_START"; quit }
add_force \$bs 1 -cancel_after 100ns
run 30 us
puts "TRACE t=[current_time] pc=[pcv]"
set tb [lindex [get_objects -r /tb_saif/dut/tx_busy] 0]
if {\$tb ne ""} {
  add_force \$tb 0
  for {set i 0} {\$i < 20} {incr i} { run 50 us; puts "TRACE t=[current_time] pc=[pcv]" }
  remove_forces -all; puts "FASTFWD_DONE"
}
run 50 us; puts "TRACE t=[current_time] pc=[pcv]"
run 50 us
set steps [expr {$WIN / 10}]
for {set try 0} {\$try < 6} {incr try} {
    set u0 [get_value -radix dec /tb_saif/uart_chars]
    open_saif kernel.saif
    log_saif [get_objects -r /tb_saif/dut/*]
    for {set s 0} {\$s < \$steps} {incr s} {
        puts "PC t=[current_time] pc=[pcv]"
        run 10 us
    }
    puts "PC t=[current_time] pc=[pcv]"
    close_saif
    set du [expr {[get_value -radix dec /tb_saif/uart_chars] - \$u0}]
    puts "WINDOW try=\$try uart_delta=\$du len=${WIN}us"
    if {\$du <= 1} { puts "WINDOW_ACCEPTED uart_delta=\$du"; break }
    if {\$try == 5} { puts "WINDOW_BEST_EFFORT uart_delta=\$du" }
}
quit
TCL
[ -s kernel.saif ] || xsim tb_ns -tclbatch cap.tcl > xsim.log 2>&1
[ -s kernel.saif ] || { echo "!! $V/$B capture failed"; exit 1; }
echo "    $V/$B timing violations: $(grep -c 'Timing violation' xsim.log)"

cat > power.tcl <<'TCL'
set xpr  [lindex $argv 0]
set saif [lindex $argv 1]
open_project -quiet $xpr
open_run [lindex [get_runs -filter {IS_IMPLEMENTATION}] 0]
report_power -file power_vectorless.rpt
read_saif -strip_path tb_saif/dut $saif
report_power -file power_saif.rpt
report_power -hier all -file power_saif_hier.rpt
puts "SAIF_POWER_OK"
close_project
TCL
while [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -lt "${POWER_MIN_GB:-6}" ]; do sleep 30; done
vivado -mode batch -nojournal -nolog -notrace -source power.tcl -tclargs "$XPR" "$W/kernel.saif" > power.log 2>&1
grep -q SAIF_POWER_OK power.log || { echo "!! $V/$B power failed"; exit 1; }
echo "=== $V/$B $(grep -m1 'Design nets matched' power.log) $(grep -m1 'Total On-Chip' power_saif.rpt)"
