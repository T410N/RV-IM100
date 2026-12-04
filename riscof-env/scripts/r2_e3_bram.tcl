# E3: where the BRAMs of one routed build go.  argv: <routed.dcp> <out prefix>
lassign $argv dcp out
open_checkpoint $dcp
report_utilization -hierarchical -hierarchical_depth 3 -file $out.hier.rpt
set f [open $out.bram.tsv w]
puts $f "cell\tref\tparent\twidth_a\twidth_b\tmode\tdoa_reg\tdob_reg\taddr_bits_used"
foreach c [get_cells -hier -filter {PRIMITIVE_GROUP == BMEM}] {
  set p [get_property PARENT $c]
  set used [llength [get_nets -quiet -of [get_pins -quiet -filter {DIRECTION == IN && NAME =~ *ADDRARDADDR*} -of $c]]]
  puts $f "$c\t[get_property REF_NAME $c]\t$p\t[get_property READ_WIDTH_A $c]\t[get_property READ_WIDTH_B $c]\t[get_property RAM_MODE $c]\t[get_property DOA_REG $c]\t[get_property DOB_REG $c]\t$used"
}
close $f
# memories still in LUTs (distributed RAM/ROM) per parent
set f [open $out.lutram.tsv w]
foreach c [get_cells -hier -filter {PRIMITIVE_GROUP == DMEM}] { puts $f "[get_property PARENT $c]" }
close $f
puts "E3_OK"
