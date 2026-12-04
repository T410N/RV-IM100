# E2: per-clock timing and utilization lines shared by r2_e2_route.tcl and r2_e2_postroute.tcl
proc clocks {tag} {
    foreach clk [lsort [get_clocks]] {
        set per [get_property PERIOD $clk]
        set p [get_timing_paths -delay_type max -to $clk -max_paths 1 -nworst 1]
        set s none; set fm n/a
        if {[llength $p]} { set s [get_property SLACK $p]; set fm [format %.3f [expr {1000.0/($per-$s)}]] }
        puts "E2_$tag clk=$clk period=$per wns=$s fmax=$fm"
    }
}
proc util {tag} {
    set seen {}
    foreach line [split [report_utilization -return_string] "\n"] {
        foreach {k pat} {LUT "Slice LUTs\\*?" LUTRAM "LUT as Memory" FF "Slice Registers" \
                         BRAM "Block RAM Tile" DSP "DSPs"} {
            if {$k ni $seen && [regexp "^\\|\\s+$pat\\s*\\|\\s+(\[0-9.\]+)\\s+\\|" $line -> n]} {
                puts "E2_${tag}_UTIL $k $n"; lappend seen $k
            }
        }
    }
}
