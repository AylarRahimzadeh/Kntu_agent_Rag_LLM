# Export a functional simulation netlist from the post-route checkpoint.
#
# Usage:
#   vivado -mode batch -source synth/export_funcsim.tcl -nojournal

open_checkpoint "data/synth/p13.0/post_route.dcp"
write_verilog -mode funcsim -force "data/synth/p13.0/text_frontend_funcsim.v"
exit
