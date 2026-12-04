# E2 last step, the form used for every core: post-route phys_opt_design with
# the Explore step's optimizations except -routing_opt.  The full Explore form
# segfaults in Vivado 2025.2 on some out-of-context cores (HAPSRouteMgr::route,
# a null instance pin; RV32I_5SP, RV32IM_5SP/6SP/7SP, RV32IM_8SP_withoutOpt),
# so one form that runs on all of them keeps the comparison even.
#   argv: <dcp dir> <out> <threads>
lassign $argv dcpdir out thr
set_param general.maxThreads $thr
source [file join [file dirname [info script]] r2_e2_procs.tcl]
open_checkpoint $dcpdir/routed.dcp
phys_opt_design -placement_opt -critical_cell_opt -rewire -critical_pin_opt -retime
puts "E2_UNROUTED_FINAL [llength [get_nets -quiet -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL}]]"
clocks FINAL
util FINAL
report_utilization    -file $out/utilization_final_b.rpt
report_timing_summary -max_paths 10 -file $out/timing_final_b.rpt
report_timing -delay_type max -max_paths 1 -input_pins -file $out/critical_path_final_b.rpt
write_checkpoint -force $dcpdir/final_b.dcp
puts "E2_OK threads=$thr"
