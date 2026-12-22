# Run by scripts/build.ps1 in a dedicated, Windows-local output directory.
proc build_projectfpga1 {argv} {
    if {[llength $argv] != 3} {error "Usage: build.tcl -tclargs jc|legacy-ja synth|bitstream jobs"}
    lassign $argv wiring stage jobs
    if {$wiring ni {jc legacy-ja} || $stage ni {synth bitstream} ||
        ![string is integer -strict $jobs] || $jobs < 1 || $jobs > 32} {
        error "Invalid wiring, stage, or jobs argument."
    }

    set root [file dirname [file dirname [file normalize [info script]]]]
    set rtl [file join $root fpga]
    set out [pwd]
    set part xc7a35tcpg236-1
    set sources [lsort [glob -nocomplain -directory $rtl -- *.v *.sv]]
    set benches [lsort [glob -nocomplain -directory [file join $rtl tb] -- tb_*.sv]]
    if {![llength $sources]} {error "No RTL in $rtl"}
    if {![llength [get_parts -quiet $part]]} {error "Vivado Artix-7 support missing: $part"}

    create_project project_projectfpga1_1 [file join $out project] -part $part -force
    set_property target_language Verilog [current_project]
    add_files -norecurse -fileset sources_1 $sources
    set xdc [expr {$wiring eq "jc" ? "basys3.xdc" : "basys3_legacy_ja.xdc"}]
    add_files -norecurse -fileset constrs_1 [file join $rtl $xdc]
    if {[llength $benches]} {
        add_files -norecurse -fileset sim_1 $benches
        set_property top [file rootname [file tail [lindex $benches 0]]] [get_filesets sim_1]
    }
    set_property top top [get_filesets sources_1]
    update_compile_order -fileset sources_1

    launch_runs synth_1 -jobs $jobs
    wait_on_run synth_1
    set synth_status [get_property STATUS [get_runs synth_1]]
    if {![string match "*Complete*" $synth_status]} {error "Synthesis failed: $synth_status"}
    open_run synth_1
    report_utilization -file [file join $out utilization_synth.rpt]
    write_checkpoint -force [file join $out synth.dcp]
    if {$stage eq "synth"} {return}
    close_design

    launch_runs impl_1 -to_step route_design -jobs $jobs
    wait_on_run impl_1
    set impl_status [get_property STATUS [get_runs impl_1]]
    if {![string match "*Complete*" $impl_status]} {error "Implementation failed: $impl_status"}
    open_run impl_1
    report_utilization -file [file join $out utilization_impl.rpt]
    report_drc -file [file join $out drc.rpt]
    report_timing_summary -report_unconstrained -check_timing_verbose -file [file join $out timing.rpt]
    foreach kind {max min} {
        set path [get_timing_paths -quiet -delay_type $kind -max_paths 1]
        if {![llength $path]} {error "No constrained $kind timing path found. See timing.rpt."}
        set slack [get_property SLACK $path]
        puts "PROJECTFPGA1 $kind worst slack: $slack ns"
        if {$slack < 0} {error "Negative $kind slack ($slack ns). See timing.rpt."}
    }
    write_bitstream -force [file join $out projectfpga1-${wiring}.bit]
}

if {[catch {build_projectfpga1 $argv} message details]} {
    puts stderr [dict get $details -errorinfo]
    exit 1
}
exit 0
