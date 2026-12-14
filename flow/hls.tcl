# Example: HLS_STAGE=cosim vitis-run --mode hls --tcl ../../flow/hls.tcl
set root [file normalize [file join [file dirname [info script]] ..]]
proc setting {key fallback} {
    if {[info exists ::env($key)]} { return $::env($key) }
    return $fallback
}
set stage [setting HLS_STAGE csim]
if {$stage ni {csim synth cosim export}} {error "stage must be csim, synth, cosim or export"}
set part [setting PART xc7z020clg484-1]
set ns [setting PERIOD_NS 10.0]
set cases [file join $root build vectors]
set mode [setting COSIM_CASE noninteger]
set inc "-I$root/src/hls -I$root/tb -std=c++14"
file mkdir $root/build/vitis
cd $root/build/vitis
open_project -reset baseline
set_top camera_hls
add_files $root/src/hls/camera.cpp -cflags $inc
add_files -tb $root/tb/hls_tb.cpp -cflags $inc
open_solution -reset sol1 -flow_target vivado
set_part $part
create_clock -period $ns -name default
csim_design -argv "$cases all"
if {$stage ne "csim"} {
    csynth_design
    file mkdir $root/build/vendor
    foreach f [glob -nocomplain baseline/sol1/syn/report/camera_hls_csynth.*] {
        file copy -force $f $root/build/vendor/
    }
}
if {$stage eq "cosim"} {
    cosim_design -rtl verilog -trace_level none -argv "$cases $mode"
    foreach f [glob -nocomplain baseline/sol1/sim/report/*cosim.rpt] {
        file copy -force $f $root/build/vendor/
    }
}
if {$stage eq "export"} {export_design -format ip_catalog}
exit
