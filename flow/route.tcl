# Out-of-context placement and routing of the default split RTL on XC7Z020.
set root [file normalize [file join [file dirname [info script]] ..]]
set part xc7z020clg484-1
set ns 10.0
set out [file join $root build vendor camera_top]
if {[info exists ::env(PART)]} {set part $::env(PART)}
if {[info exists ::env(PERIOD_NS)]} {set ns $::env(PERIOD_NS)}
if {[info exists ::env(CAM1_ROUTE_OUTPUT)]} {set out $::env(CAM1_ROUTE_OUTPUT)}
if {![string is double -strict $ns] || $ns <= 0} {error "PERIOD_NS must be positive"}
file mkdir $out

# A synchronous model of the host interface, including synchronous rst_n.
# Both edges of the timing window are constrained. The clock and XDC
# are loaded before synthesis so implementation starts from the same target.
set xdc [file join $out rtl_ooc.xdc]
set constraints [open $xdc w]
puts $constraints [format {create_clock -name cam_clk -period %.6f [get_ports clk]} $ns]
puts $constraints {set_input_delay -clock cam_clk -min 0.200 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $constraints {set_input_delay -clock cam_clk -max 1.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
puts $constraints {set_output_delay -clock cam_clk -min -0.200 [all_outputs]}
puts $constraints {set_output_delay -clock cam_clk -max 1.000 [all_outputs]}
close $constraints

read_verilog -sv [lsort [glob [file join $root src rtl *.sv]]]
read_xdc $xdc
synth_design -top camera_top -part $part -mode out_of_context
opt_design
place_design
phys_opt_design
route_design
report_timing_summary -delay_type min_max -max_paths 3 -report_unconstrained -check_timing_verbose -file [file join $out rtl_timing.rpt]
report_utilization -file [file join $out rtl_utilization.rpt]
report_route_status -file [file join $out rtl_route.rpt]
check_timing -verbose -file [file join $out rtl_constraints.rpt]

set setup [get_timing_paths -max_paths 1 -delay_type max]
set hold [get_timing_paths -max_paths 1 -delay_type min]
if {[llength $setup] == 0 || [llength $hold] == 0} {
    error "No setup or hold paths were timed"
}
set origin [open [file join $out rtl_run.tsv] w]
puts $origin "tool\t[version -short]"
puts $origin "part\t$part"
puts $origin "period_ns\t[get_property PERIOD [get_clocks cam_clk]]"
puts $origin "fully_routed\t[report_route_status -boolean_check ROUTED_FULLY]"
puts $origin "route_errors\t[report_route_status -boolean_check ERRORS_IN_ROUTES]"
puts $origin "setup_slack_ns\t[get_property SLACK [lindex $setup 0]]"
puts $origin "hold_slack_ns\t[get_property SLACK [lindex $hold 0]]"
close $origin
exit
