# Default is the standalone IP. The optional registered experiment has
# its own full top level, constraints, reports and pass/fail assessment.
set root [file normalize [file join [file dirname [info script]] ..]]
set part xc7z020clg484-1
set ns 10.0
set mode ooc
if {[info exists ::env(PART)]} {set part $::env(PART)}
if {[info exists ::env(PERIOD_NS)]} {set ns $::env(PERIOD_NS)}
if {[info exists ::env(CAM1_CONTEXT)]} {set mode $::env(CAM1_CONTEXT)}
if {$mode ni {ooc registered}} {error "Unknown timing context $mode"}
if {![string is double -strict $ns] || $ns <= 0} {error "PERIOD_NS must be positive"}
set out [file join $root build vendor $mode]
if {[info exists ::env(CAM1_ROUTE_OUTPUT)]} {set out $::env(CAM1_ROUTE_OUTPUT)}
file mkdir $out

set xdc [file join $out rtl_constraints.xdc]
set constraints [open $xdc w]
puts $constraints [format {create_clock -name cam_clk -period %.6f [get_ports clk]} $ns]
if {$mode eq "ooc"} {
    # Explicit OOC assumptions, including the provisional global clock site.
    puts $constraints {set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]}
    puts $constraints {set_input_delay -clock cam_clk -min 0.200 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
    puts $constraints {set_input_delay -clock cam_clk -max 1.000 [get_ports -filter {DIRECTION == IN && NAME != clk}]}
    puts $constraints {set_output_delay -clock cam_clk -min -0.200 [all_outputs]}
    puts $constraints {set_output_delay -clock cam_clk -max 1.000 [all_outputs]}
}
close $constraints
read_verilog -sv [lsort [glob [file join $root src rtl *.sv]]]
if {$mode eq "registered"} {read_verilog -sv [file join $root flow camera_timing_shell.sv]}
read_xdc $xdc
if {$mode eq "ooc"} {
    synth_design -top camera_top -part $part -mode out_of_context
    set slices [lsort -dictionary [get_sites SLICE_X*]]
    set_property HD.PARTPIN_RANGE [lindex $slices 0]:[lindex $slices end] [get_ports {s_axi_* m_axi_* rst_n}]
} else {
    # Only clk is a physical port. Vivado inserts and places the clock tree.
    synth_design -top camera_timing_shell -part $part
}
opt_design
place_design
phys_opt_design -directive ExploreWithAggressiveHoldFix
route_design

# Try post-route delay insertion. Stop on closure, no progress or exhausted
# setup margin. Full design reports below are always made from the final run.
proc worst_slack {kind} {
    set p [get_timing_paths -max_paths 1 -delay_type $kind]
    if {![llength $p]} {error "No $kind timing paths"}
    return [get_property SLACK [lindex $p 0]]
}
set original_hold [worst_slack min]
set initial_routed [report_route_status -boolean_check ROUTED_FULLY]
set original_setup [worst_slack max]
set count 0
for {set i 0} {$i < 3} {incr i} {
    set before [worst_slack min]
    if {$before >= 0 || [worst_slack max] <= 0} {break}
    phys_opt_design -aggressive_hold_fix
    incr count
    if {![report_route_status -boolean_check ROUTED_FULLY]} {route_design}
    if {[worst_slack min] <= $before} {break}
}

report_timing_summary -delay_type min_max -max_paths 5 -report_unconstrained -check_timing_verbose -file [file join $out rtl_timing.rpt]
report_utilization -file [file join $out rtl_utilization.rpt]
report_route_status -ignore_cache -file [file join $out rtl_route.rpt]
check_timing -verbose -file [file join $out rtl_constraints.rpt]

# These are diagnostic queries only. No path is exempted from global STA.
proc describe {fp group sources sinks} {
    foreach kind {max min} {
        set paths {}
        if {[llength $sources] && [llength $sinks]} {
            set paths [get_timing_paths -quiet -from $sources -to $sinks -delay_type $kind -max_paths 1]
        }
        if {![llength $paths]} {
            puts $fp "$group\t$kind\tNA\t-\t-"
        } else {
            set p [lindex $paths 0]
            puts $fp [join [list $group $kind [get_property SLACK $p] [get_property STARTPOINT_PIN $p] [get_property ENDPOINT_PIN $p]] "\t"]
        }
    }
}
set fp [open [file join $out rtl_paths.tsv] w]
puts $fp "group\tdelay\tslack_ns\tsource\tdestination"
set regs [all_registers]
if {$mode eq "ooc"} {
    set data [get_ports -filter {DIRECTION == IN && NAME != clk}]
    describe $fp input $data $regs
    describe $fp internal $regs $regs
    describe $fp output $regs [all_outputs]
    describe $fp feedthrough $data [all_outputs]
} else {
    set launch [filter $regs {NAME =~ launch*}]
    set capture [filter $regs {NAME =~ capture*}]
    set core [filter $regs {NAME =~ dut/*}]
    describe $fp input $launch $core
    describe $fp internal $core $core
    describe $fp output $core $capture
    describe $fp feedthrough $launch $capture
}
close $fp
set origin [open [file join $out rtl_run.tsv] w]
puts $origin "tool\t[version -short]"
puts $origin "part\t$part"
puts $origin "context\t$mode"
puts $origin "period_ns\t[get_property PERIOD [get_clocks cam_clk]]"
puts $origin "before_postroute_routed\t$initial_routed"
puts $origin "fully_routed\t[report_route_status -boolean_check ROUTED_FULLY]"
puts $origin "route_errors\t[report_route_status -boolean_check ERRORS_IN_ROUTES]"
puts $origin "before_postroute_setup_ns\t$original_setup"
puts $origin "before_postroute_hold_ns\t$original_hold"
puts $origin "postroute_passes\t$count"
puts $origin "setup_slack_ns\t[worst_slack max]"
puts $origin "hold_slack_ns\t[worst_slack min]"
close $origin
exit
