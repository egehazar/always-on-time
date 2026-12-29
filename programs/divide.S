# Divisions with every sign combination, far from anything that could add a wait.
	.globl _start
	.option norvc
_start:
	li   a0, 1000
	li   a1, 7
	li   a2, -1000
	li   a3, -7
	j    go              # the rule applies from the first jump on
go:	nop
	nop
	nop
	divu t0, a0, a1      # unsigned
	nop
	divu t0, a2, a3
	nop
	remu t0, a0, a1
	nop
	divu t0, a0, zero    # by zero
	nop
	div  t0, a0, a1      # + / +
	nop
	div  t0, a2, a1      # - / +
	nop
	div  t0, a0, a3      # + / -
	nop
	div  t0, a2, a3      # - / -
	nop
	rem  t0, a2, a3
	nop
	div  t0, a0, zero
	nop
	div  t0, a2, zero
	nop
	mul  t0, a0, a1
	nop
	mulh t0, a2, a3
	nop
	li   t1, 0xd0000000
	sw   zero, 0(t1)
1:	j 1b
