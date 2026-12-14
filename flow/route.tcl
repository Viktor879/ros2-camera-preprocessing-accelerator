# Optional physical check of the hand-written RTL. No board design or bitstream.
set root [file normalize [file join [file dirname [info script]] ..]]
set part xc7z020clg484-1
set ns 10.0
if {[info exists ::env(PART)]} {set part $::env(PART)}
if {[info exists ::env(PERIOD_NS)]} {set ns $::env(PERIOD_NS)}
set out $root/build/vendor
file mkdir $out
read_verilog -sv [glob $root/src/rtl/*.sv]
synth_design -top camera_top -part $part -mode out_of_context
create_clock -name cam_clk -period $ns [get_ports clk]
# Input and output delays are illustrative interface budgets.
set_input_delay -clock cam_clk 1.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]
set_output_delay -clock cam_clk 1.000 [all_outputs]
opt_design
place_design
phys_opt_design
route_design
report_timing_summary -report_unconstrained -file $out/rtl_timing.rpt
report_utilization -file $out/rtl_utilization.rpt
report_route_status -file $out/rtl_route.rpt
check_timing -verbose -file $out/rtl_constraints.rpt
set worst [get_timing_paths -max_paths 1 -delay_type max]
if {[llength $worst]==0} {error "no timed setup paths"}
set slack [get_property SLACK $worst]
puts "CAM1 OOC target $ns ns, worst setup slack $slack ns. Inspect hold and unconstrained paths."
if {$slack < 0} {error "setup timing failed, see rtl_timing.rpt"}
exit
