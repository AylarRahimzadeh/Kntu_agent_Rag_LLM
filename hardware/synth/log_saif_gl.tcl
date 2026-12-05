# Capture SAIF from the gate-level (functional netlist) simulation.
#
# Usage:
#   xsim sim_frontend_gl -tclbatch synth/log_saif_gl.tcl
#
# The netlist names match the post-route checkpoint exactly, so read_saif can
# annotate almost every net.

open_saif "data/saif/frontend_gl.saif"
log_saif [get_objects -r /tb_text_frontend/dut/*]
run all
close_saif
quit
