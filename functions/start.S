# The tests begin at 0x20070000: find/measure.py puts there what calls the functions.
	.section .start, "ax"
	.globl _start
_start:	lui	t0, 0x20070
	jr	t0
