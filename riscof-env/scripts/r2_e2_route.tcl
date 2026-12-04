# E2: out-of-context post-route results for one core.  Writes only under <out>
# and <dcp dir>; for an RV-IM100 core it runs in a COPY of the core project.
#   argv: rvim <xpr of the copy> <out> <dcp dir>
#         ext  <name> <top> <clkport> <r1|perf> <out> <dcp dir> <sources...>
#
# Synthesis: RV-IM100 cores use their project's synth_1 (Flow_PerfOptimized_high,
# -mode out_of_context, 5 ns).  External cores use R1's synth_extcore.tcl
# command ("r1") or the RV-IM100 strategy's options ("perf").
# Implementation: the same steps the SoC builds' Performance_Explore runs
# (impl_1/runme.log): opt/place/phys_opt Explore, route Explore -tns_cleanup,
# post-route phys_opt Explore.  The last step is r2_e2_postroute.tcl, in its own
# process: it segfaulted on RV32I_5SP in the pilot, so the routed result is kept
# first.  HD.CLK_SRC puts the OOC clock on a global buffer, as it is in system.  Fmax = 1000 / (5 - WNS), per capture clock.
set_param general.maxThreads 4
set part xc7a200tsbg484-1
set mode [lindex $argv 0]

source [file join [file dirname [info script]] r2_e2_procs.tcl]

if {$mode eq "rvim"} {
    lassign [lrange $argv 1 end] xpr out dcpdir
    open_project $xpr
    set run [lindex [get_runs -filter {IS_SYNTHESIS}] 0]
    puts "E2_PROJECT [current_project] top=[get_property TOP [current_fileset]] synth=[get_property STRATEGY $run]"
    reset_run $run
    launch_runs $run -jobs 4
    wait_on_run $run
    if {[get_property PROGRESS $run] ne "100%"} { puts "E2_FAIL synth"; exit 1 }
    open_run $run -name synth_view
} else {
    lassign [lrange $argv 1 6] name top clkport smode out dcpdir
    set srcs [lrange $argv 7 end]
    create_project -in_memory -part $part
    foreach f $srcs { read_verilog -quiet $f }
    file mkdir $out
    set fh [open $out/clock.xdc w]
    # E2_PERIOD: tighter target for a core that meets 5 ns after routing (it
    # would stop optimizing and be understated; PROVENANCE.md's rule)
    set per 5.000
    if {[info exists ::env(E2_PERIOD)]} { set per $::env(E2_PERIOD) }
    puts $fh "create_clock -period $per -name coreclk \[get_ports $clkport\]"
    close $fh
    read_xdc $out/clock.xdc
    puts "E2_PROJECT $name top=$top synth=$smode"
    if {[string match perf* $smode]} {
        synth_design -top $top -part $part -mode out_of_context -directive PerformanceOptimized \
            -fsm_extraction one_hot -keep_equivalent_registers -resource_sharing off -no_lc -shreg_min_size 5
    } else {
        synth_design -top $top -part $part -mode out_of_context
    }
}
file mkdir $out $dcpdir
clocks SYNTH
util SYNTH

set cports [get_ports -quiet [get_property SOURCE_PINS [get_clocks]]]
if {[llength $cports] != 1} { puts "E2_FAIL clock ports: $cports"; exit 1 }
set_property HD.CLK_SRC BUFGCTRL_X0Y0 $cports
puts "E2_CLKSRC [get_property HD.CLK_SRC $cports] on $cports"

opt_design -directive Explore
place_design -directive Explore
phys_opt_design -directive Explore
route_design -directive Explore -tns_cleanup

set nr [llength [get_nets -quiet -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL}]]
puts "E2_UNROUTED $nr"
clocks ROUTE
util ROUTE
report_utilization    -file $out/utilization_routed.rpt
report_timing_summary -max_paths 10 -file $out/timing_routed.rpt
report_timing -delay_type max -max_paths 1 -input_pins -file $out/critical_path.rpt
report_route_status   -file $out/route_status.rpt
write_checkpoint -force $dcpdir/routed.dcp
puts "E2_ROUTED_OK"
