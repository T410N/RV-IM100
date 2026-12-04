# E5: per-module LUT/FF of one synthesized core-only checkpoint.  argv: <synth.dcp> <out prefix>
lassign $argv dcp out
open_checkpoint $dcp
report_utilization -hierarchical -hierarchical_depth 2 -file $out.hier.rpt
# LUTs by the pipeline register / stage they drive, coarse: count LUT cells per hierarchical parent
set f [open $out.lut_by_parent.tsv w]
foreach c [get_cells -hier -filter {PRIMITIVE_GROUP == LUT}] { puts $f [get_property PARENT $c] }
close $f
puts "E5_OK"
