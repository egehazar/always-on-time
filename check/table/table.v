// formal/cost.vh as one block with one answer, to compare it with lean/Ontime/Instr.lean.
module table_v (input wire [31:0] c, output wire [56:0] answer);
`include "cost.vh"
wire        goes  = !jumps_by_register(c) && (always_jumps(c) || may_jump(c));
wire [31:0] where = goes ? distance(c) : 32'd0;
assign answer = supported(c) ? {accesses(c), where, may_jump(c) && backward(c), may_jump(c), always_jumps(c),
	divides(c), needs2(c), needs1(c), loads(c), 1'b1} : 57'd0;
endmodule
