# Out-of-context synthesis / implementation for the HW-PersianNorm front-end.
#
# Usage (from the hardware directory):
#   vivado -mode batch -source synth/synth_frontend.tcl -tclargs <period_ns> <run_impl>
#
#   period_ns : clock period in ns (e.g. 10.0)
#   run_impl  : 0 = synthesis only, 1 = also opt/place/route
#
# Reports are written to data/synth/p<period_ns>/.

set period_ns 10.0
set run_impl  0
if {[llength $argv] >= 1} {
    set period_ns [lindex $argv 0]
}
if {[llength $argv] >= 2} {
    set run_impl [lindex $argv 1]
}

set part "xc7a35tcsg324-1"
set root    [file normalize [file join [file dirname [info script]] ..]]
set outdir  [file join $root data synth "p${period_ns}"]
file mkdir $outdir

puts "INFO: period_ns=$period_ns run_impl=$run_impl part=$part"
puts "INFO: output=$outdir"

read_verilog -sv [list \
    [file join $root rtl utf8_decoder.sv] \
    [file join $root rtl persian_mapper.sv] \
    [file join $root rtl persian_tokenizer.sv] \
    [file join $root rtl text_frontend.sv] \
]

synth_design -top text_frontend -part $part -mode out_of_context -flatten_hierarchy rebuilt

create_clock -name clk -period $period_ns [get_ports clk]
set_clock_uncertainty 0.050 [get_clocks clk]

# Out-of-context designs have no BUFG; give the timer a clock-buffer site so
# that clock delay/skew can be estimated instead of assumed ideal.
if {[catch {set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]} msg]} {
    puts "WARNING: could not set HD.CLK_SRC: $msg"
}

write_checkpoint -force [file join $outdir post_synth.dcp]
report_utilization -file [file join $outdir utilization_synth.rpt]
report_timing_summary -file [file join $outdir timing_synth.rpt] \
    -max_paths 10 -warn_on_violation

if {$run_impl} {
    opt_design
    place_design
    route_design

    write_checkpoint -force [file join $outdir post_route.dcp]
    report_utilization -file [file join $outdir utilization_route.rpt]
    report_timing_summary -file [file join $outdir timing_route.rpt] \
        -max_paths 10 -warn_on_violation
    report_power -file [file join $outdir power_route.rpt]
} else {
    report_power -file [file join $outdir power_synth.rpt]
}

set wns "n/a"
set whs "n/a"
if {![catch {set path [get_timing_paths -delay_type max -max_paths 1 -nworst 1]}]} {
    if {[llength $path] > 0} {
        set wns [get_property SLACK [lindex $path 0]]
    }
}
if {![catch {set path [get_timing_paths -delay_type min -max_paths 1 -nworst 1]}]} {
    if {[llength $path] > 0} {
        set whs [get_property SLACK [lindex $path 0]]
    }
}

puts "RESULT period_ns=$period_ns wns_ns=$wns whs_ns=$whs run_impl=$run_impl"
