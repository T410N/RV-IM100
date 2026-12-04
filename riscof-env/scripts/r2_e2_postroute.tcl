# E2 last step: post-route phys_opt_design -directive Explore on the routed
# checkpoint, as Performance_Explore does after routing.  argv: <dcp dir> <out> <threads>
lassign $argv dcpdir out thr
set_param general.maxThreads $thr
source [file join [file dirname [info script]] r2_e2_procs.tcl]
open_checkpoint $dcpdir/routed.dcp
phys_opt_design -directive Explore
puts "E2_UNROUTED_FINAL [llength [get_nets -quiet -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL}]]"
clocks FINAL
util FINAL
report_utilization    -file $out/utilization_final.rpt
report_timing_summary -max_paths 10 -file $out/timing_final.rpt
report_timing -delay_type max -max_paths 1 -input_pins -file $out/critical_path_final.rpt
write_checkpoint -force $dcpdir/final.dcp
puts "E2_OK threads=$thr"
