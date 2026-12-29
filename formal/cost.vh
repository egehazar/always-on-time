// What the timing rule needs to know about an instruction, from its bits alone.
// lean/Ontime/Instr.lean says the same in Lean; check/table.sh compares the two.

// Is it one of the instructions that the rule covers? (RV32I, M, C, Zba, Zbb, Zbkb, Zbs, Zcb, and the core's
// own h3.bextm and h3.bextmi; not: CSR access, atomics, fence, ecall, ebreak, mret, wfi, Zcmp, its other extras)
function supported(input [31:0] c);
	casez (c[15:0])
	16'b000???????????00: supported = |c[12:5];                              // c.addi4spn
	16'b010???????????00: supported = 1'b1;                                  // c.lw
	16'b110???????????00: supported = 1'b1;                                  // c.sw
	16'b100000????????00: supported = 1'b1;                                  // c.lbu
	16'b100001????????00: supported = 1'b1;                                  // c.lhu c.lh
	16'b100010????????00: supported = 1'b1;                                  // c.sb
	16'b100011???0????00: supported = 1'b1;                                  // c.sh
	16'b000???????????01: supported = 1'b1;                                  // c.addi c.nop
	16'b001???????????01: supported = 1'b1;                                  // c.jal
	16'b010???????????01: supported = 1'b1;                                  // c.li
	16'b011???????????01: supported = |{c[12], c[6:2]};                      // c.lui c.addi16sp
	16'b1000??????????01: supported = 1'b1;                                  // c.srli c.srai c.andi, c.sub c.xor c.or c.and
	16'b100100????????01: supported = 1'b0;
	16'b100101????????01: supported = 1'b0;
	16'b100110????????01: supported = 1'b1;                                  // c.andi with a negative number
	16'b100111???10???01: supported = 1'b1;                                  // c.mul
	16'b100111???11???01: supported = c[4:2] <= 3'd5 && c[4:2] != 3'd4;      // c.zext.b c.sext.b c.zext.h c.sext.h c.not
	16'b101???????????01: supported = 1'b1;                                  // c.j
	16'b11????????????01: supported = 1'b1;                                  // c.beqz c.bnez
	16'b0000??????????10: supported = 1'b1;                                  // c.slli
	16'b010???????????10: supported = |c[11:7];                              // c.lwsp
	16'b1000??????????10: supported = |c[11:7] || |c[6:2];                   // c.jr c.mv
	16'b1001??????????10: supported = |c[11:7];                              // c.jalr c.add
	16'b110???????????10: supported = 1'b1;                                  // c.swsp
	16'b?????????0110111: supported = 1'b1;                                  // lui
	16'b?????????0010111: supported = 1'b1;                                  // auipc
	16'b?????????1101111: supported = 1'b1;                                  // jal
	16'b?000?????1100111: supported = 1'b1;                                  // jalr
	16'b?00??????1100011: supported = 1'b1;                                  // beq bne
	16'b?1???????1100011: supported = 1'b1;                                  // blt bge bltu bgeu
	16'b?00??????0000011: supported = 1'b1;                                  // lb lh
	16'b?010?????0000011: supported = 1'b1;                                  // lw
	16'b?10??????0000011: supported = 1'b1;                                  // lbu lhu
	16'b?00??????0100011: supported = 1'b1;                                  // sb sh
	16'b?010?????0100011: supported = 1'b1;                                  // sw
	16'b?????????0010011: supported = 1'b1;                                  // addi and the like
	16'b?????????0110011: supported = !(c[14:12] == 3'b010 && c[11:7] == 0   // add and the like, mul, div;
	                                   && c[19:15] == 0);                    // slt x0,x0,.. puts this chip to sleep
	16'b??00?????0001011: supported = 1'b1;                                  // h3.bextm h3.bextmi
	default:              supported = 1'b0;
	endcase
endfunction

// The register that a load fills; 0 for everything else.
function [4:0] loads(input [31:0] c);
	casez (c[15:0])
	16'b?????????0000011: loads = c[11:7];
	16'b010???????????00: loads = {2'b01, c[4:2]};
	16'b10000?????????00: loads = {2'b01, c[4:2]};
	16'b010???????????10: loads = c[11:7];
	default:              loads = 5'd0;
	endcase
endfunction

// Is it a load or a store? Only these ask the bus for something.
function accesses(input [31:0] c);
	casez (c[15:0])
	16'b?????????0?00011: accesses = 1'b1;                                   // lb lh lw lbu lhu, sb sh sw
	16'b000???????????00: accesses = 1'b0;                                   // c.addi4spn
	16'b??????????????00: accesses = 1'b1;                                   // c.lw c.sw, c.lbu c.lhu c.lh, c.sb c.sh
	16'b?10???????????10: accesses = 1'b1;                                   // c.lwsp c.swsp
	default:              accesses = 1'b0;
	endcase
endfunction

// The registers that must be ready when it starts; 0 if there is none. The data of a store
// is not among them: it is needed one cycle later.
function [4:0] needs1(input [31:0] c);
	casez (c[15:0])
	16'b?????????0?10111: needs1 = 5'd0;                                     // lui auipc
	16'b?????????1101111: needs1 = 5'd0;                                     // jal
	16'b??????????????11: needs1 = c[19:15];
	16'b000???????????00: needs1 = 5'd2;
	16'b??????????????00: needs1 = {2'b01, c[9:7]};
	16'b000???????????01: needs1 = c[11:7];
	16'b011???????????01: needs1 = c[11:7] == 5'd2 ? 5'd2 : 5'd0;
	16'b100???????????01: needs1 = {2'b01, c[9:7]};
	16'b11????????????01: needs1 = {2'b01, c[9:7]};
	16'b??????????????01: needs1 = 5'd0;                                     // c.li c.j c.jal
	16'b000???????????10: needs1 = c[11:7];
	16'b1000??????????10: needs1 = |c[6:2] ? 5'd0 : c[11:7];                 // c.mv, c.jr
	16'b1001??????????10: needs1 = c[11:7];
	default:              needs1 = 5'd2;                                     // c.lwsp c.swsp
	endcase
endfunction

function [4:0] needs2(input [31:0] c);
	casez (c[15:0])
	16'b?????????1100011: needs2 = c[24:20];
	16'b?????????0110011: needs2 = c[24:20];
	16'b?000?????0001011: needs2 = c[24:20];                                 // h3.bextm
	16'b100011????????01: needs2 = {2'b01, c[4:2]};
	16'b100111???10???01: needs2 = {2'b01, c[4:2]};
	16'b100???????????10: needs2 = c[6:2];
	default:              needs2 = 5'd0;
	endcase
endfunction

// The additional cycles of a division.
function [4:0] divides(input [31:0] c);
	divides = c[6:0] == 7'b0110011 && c[31:25] == 7'd1 && c[14] ? (c[12] ? 5'd18 : 5'd19) : 5'd0;
endfunction

// Jumps to wherever a register says: jalr c.jr c.jalr
function jumps_by_register(input [31:0] c);
	jumps_by_register = c[6:0] == 7'b1100111 || (c[15:13] == 3'b100 && c[6:0] == 7'b0000010);
endfunction

// Always jumps: those, and jal c.j c.jal
function always_jumps(input [31:0] c);
	casez (c[15:0])
	16'b?????????110?111: always_jumps = 1'b1;
	16'b?01???????????01: always_jumps = 1'b1;
	16'b100??????0000010: always_jumps = 1'b1;
	default:              always_jumps = 1'b0;
	endcase
endfunction

// Jumps on a condition.
function may_jump(input [31:0] c);
	may_jump = c[6:0] == 7'b1100011 || (c[1:0] == 2'b01 && c[15:14] == 2'b11);
endfunction

// And if it does, it goes back.
function backward(input [31:0] c);
	backward = c[1:0] == 2'b11 ? c[31] : c[12];
endfunction

// How far a jump goes, for those that do not ask a register.
function [31:0] distance(input [31:0] c);
	casez (c[15:0])
	16'b?????????1101111: distance = {{12{c[31]}}, c[19:12], c[20], c[30:21], 1'b0};
	16'b?????????1100011: distance = {{20{c[31]}}, c[7], c[30:25], c[11:8], 1'b0};
	16'b11????????????01: distance = {{24{c[12]}}, c[6:5], c[2], c[11:10], c[4:3], 1'b0};
	default:              distance = {{21{c[12]}}, c[8], c[10:9], c[6], c[7], c[2], c[11], c[5:3], 1'b0};
	endcase
endfunction
