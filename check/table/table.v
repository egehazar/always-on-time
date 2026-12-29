// formal/cost.vh as one block with one answer, to compare it with lean/Ontime/Instr.lean and
// antt/src/Instr.antt.
module table_v (input wire [31:0] c, output wire [60:0] answer);
`include "cost.vh"
wire        goes  = !jumps_by_register(c) && (always_jumps(c) || may_jump(c));
wire [31:0] where = goes ? distance(c) : 32'd0;
wire        wide  = c[1:0] == 2'b11;     // as in formal/rule.v
assign answer = supported(c) ? {wide ? 3'd4 : 3'd2, jumps_by_register(c), accesses(c), where, may_jump(c) && backward(c),
	may_jump(c), always_jumps(c), divides(c), needs2(c), needs1(c), loads(c), 1'b1} : 61'd0;
endmodule
