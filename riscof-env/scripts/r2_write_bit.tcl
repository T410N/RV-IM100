# Write the bitstream of an already routed project (impl_1) and report its clock timing.
#   vivado -mode batch -source r2_write_bit.tcl -tclargs <xpr> <out.bit>
lassign $argv xpr out
open_project -quiet $xpr
open_run impl_1
set p [get_property PERIOD [lindex [get_clocks clk_out1*] 0]]
set w [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup -group [lindex [get_clocks clk_out1*] 0]]]
write_bitstream -force $out
puts "BIT_OK period=$p wns=$w"
