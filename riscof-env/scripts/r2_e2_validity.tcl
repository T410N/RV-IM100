# E2 validity (work plan §6): every out-of-context routed checkpoint, opened read-only.
#   vivado -mode batch -source r2_e2_validity.tcl -tclargs <out dir> <name>=<routed.dcp> ...
# Per checkpoint, into <out dir>/<name>/: report_route_status, report_drc, check_timing -verbose,
# report_timing_summary, report_clocks; one E2V line per item for r2_e2_validity.py.
set_param general.maxThreads 2
set out [lindex $argv 0]
foreach arg [lrange $argv 1 end] {
    lassign [split $arg =] name dcp
    set d $out/$name; file mkdir $d
    open_checkpoint $dcp
    report_route_status          -file $d/route_status.rpt
    report_drc                   -file $d/drc.rpt
    check_timing -verbose        -file $d/check_timing.rpt
    report_timing_summary -max_paths 5 -report_unconstrained -file $d/timing_summary.rpt
    report_clocks                -file $d/clocks.rpt
    set nr [llength [get_nets -quiet -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL || ROUTE_STATUS == CONFLICTS}]]
    set clks {}
    foreach c [get_clocks] { lappend clks "[get_property NAME $c]:[get_property PERIOD $c]:[get_property SOURCE_PINS $c]" }
    set src [get_ports -quiet [get_property SOURCE_PINS [get_clocks]]]
    set p [get_timing_paths -delay_type max -max_paths 1 -nworst 1]
    set h [get_timing_paths -delay_type min -max_paths 1 -nworst 1]
    set wns [expr {[llength $p] ? [get_property SLACK $p] : "none"}]
    set whs [expr {[llength $h] ? [get_property SLACK $h] : "none"}]
    set tns 0.0; set ths 0.0; set nfs 0; set nfh 0
    foreach q [get_timing_paths -delay_type max -max_paths 100000 -nworst 1 -slack_lesser_than 0] { set tns [expr {$tns + [get_property SLACK $q]}]; incr nfs }
    foreach q [get_timing_paths -delay_type min -max_paths 100000 -nworst 1 -slack_lesser_than 0] { set ths [expr {$ths + [get_property SLACK $q]}]; incr nfh }
    puts "E2V $name dcp=$dcp unrouted=$nr wns=$wns tns=$tns fail_setup=$nfs whs=$whs ths=$ths fail_hold=$nfh clocks={$clks} clk_src=[get_property -quiet HD.CLK_SRC $src] part=[get_property PART [current_design]]"
    close_design
}
puts "E2V_DONE"
