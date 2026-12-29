.section .text.start, "ax"
.globl _start
.option norelax
_start:
	la   sp, _stack_top
	jal  main
1:	j 1b
