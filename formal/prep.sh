#!/bin/sh
# prep.sh: turns the chip's Verilog into one flat block. Done once.
#   /b/f/chip.il      for proofs: plain gates; the two operand values of the execute stage
#                     are cut and become free inputs, so that whatever is proved holds for
#                     any numbers in the registers
#   /b/f/chip_cut.il  the same with the trap, interrupt, protection and debug logic cut away too:
#                     its answers become free inputs, which only allows more behaviour
#   /b/f/chip_abs.il  the same once more, without addresses: whether a fetched word holds the
#                     remembered branch becomes a free input
#   /b/f/chip_reg.il  like chip_cut, but with the operand values left in and the results of the
#                     arithmetic cut instead; it keeps one register, any one (one_register.v)
#   /b/f/chip_flat.v  for simulation: the same block, uncut, as one Verilog module
set -e
mkdir -p /b/f; cd /b/f
if [ -z "$1" ]; then rm -f whole*.il one_reg.il chip*.il chip_flat.v; fi     # with a name: make only that one, for trying things out
SRC="$(sed -n 's/^file //p' /p/chip/hdl/hazard3.f | grep -v 1port | sed 's#^#/p/chip/hdl/#' | tr '\n' ' ')"
echo "read_verilog -formal -I/p/chip -I/p/chip/hdl /p/formal/chip.v $SRC
hierarchy -check -top chip
proc
flatten
write_rtlil whole.il" > whole.ys
echo "read_verilog -formal -DONE_REGISTER -I/p/chip -I/p/chip/hdl /p/formal/chip.v $(echo "$SRC" | sed 's#[^ ]*hazard3_regfile_1w2r.v#/p/formal/one_register.v#')
hierarchy -check -top chip
proc
flatten
write_rtlil one_reg.il" > one_reg.ys
echo "read_rtlil whole.il
opt -full
memory_map
opt -full
clean -purge
write_verilog -noattr -simple-lhs chip_flat.v" > flat.ys
gates='async2sync
opt -full
memory_map
opt -full
clean
techmap
opt -full
dffunmap
simplemap
aigmap
opt -full
clean'
outs='o:d_haddr o:d_access o:d_hwrite o:d_hsize o:d_hwdata'
values='w:cpu.core.x_rs1_bypass w:cpu.core.x_rs2_bypass'
rest='w:cpu.core.m_trap_enter_vld w:cpu.core.m_trap_enter_soon w:cpu.core.m_trap_is_irq w:cpu.core.m_trap_addr
w:cpu.core.m_mmode_trap_entry w:cpu.core.x_mmode_execution w:cpu.core.x_mmode_loadstore w:cpu.core.x_trap_wfi
w:cpu.core.x_exec_pmp_fail w:cpu.core.x_loadstore_pmp_fail w:cpu.core.x_trig_break w:cpu.core.x_trig_break_d_mode
w:cpu.core.x_csr_illegal_access w:cpu.core.x_csr_rdata w:cpu.core.m_sleep_stall_release w:cpu.core.debug_mode
w:cpu.core.debug_dpc_wen w:cpu.core.debug_dpc_wdata w:cpu.core.m_pwr_allow_clkgate w:cpu.core.m_pwr_allow_power_down
w:cpu.core.m_pwr_allow_sleep_on_block w:cpu.core.m_exception_return_addr'
echo "read_rtlil whole.il
expose -cut $values
delete -output o:*x_rs?_bypass* $outs
$gates
write_rtlil chip.il" > chip.ys
echo "read_rtlil whole.il
expose -cut $values $(echo $rest)
delete -output o:cpu.core.* $outs
$gates
rename chip chip_cut
write_rtlil chip_cut.il" > chip_cut.ys
echo "read_rtlil whole.il
expose -cut $values $(echo $rest) w:cpu.core.frontend.btb_match_word
delete -output o:cpu.core.* $outs o:i_haddr
$gates
rename chip chip_abs
write_rtlil chip_abs.il" > chip_abs.ys
echo "read_rtlil one_reg.il
expose -cut $(echo $rest) w:cpu.core.regs.which w:cpu.core.regs.other1 w:cpu.core.regs.other2
expose -cut w:cpu.core.x_alu_result w:cpu.core.x_muldiv_result w:cpu.core.m_fast_mul_result
delete -output o:cpu.core.* $outs
$gates
rename chip chip_reg
write_rtlil chip_reg.il" > chip_reg.ys
go() { yosys -q -l $1.log $1.ys > $1.out 2>&1 || { echo "$1 failed"; tail -5 $1.out; exit 1; }; }
[ whole.il -nt /p/formal/chip.v ] && [ whole.il -nt /p/chip/taps.vh ] || go whole
[ one_reg.il -nt /p/formal/chip.v ] && [ one_reg.il -nt /p/chip/taps.vh ] && [ one_reg.il -nt /p/formal/one_register.v ] || go one_reg
if [ -n "$1" ]; then go "$1"; exit; fi
go flat & a=$!
go chip & b=$!
go chip_cut & c=$!
go chip_abs & d=$!
go chip_reg & e=$!
wait $a && wait $b && wait $c && wait $d && wait $e || exit 1
grep -c _DFF chip.il chip_cut.il chip_abs.il chip_reg.il
