// Stands in for the register file in one part of the proof (STEADY). It keeps a single register,
// any one of them, just as the chip does; whoever reads another one gets anything at all.

`default_nettype none

module hazard3_regfile_1w2r #(
	parameter RESET_REGS = 0,
	parameter N_REGS     = 32,
	parameter W_DATA     = 32,
	parameter W_ADDR     = $clog2(N_REGS)
) (
	input  wire              clk,
	input  wire              rst_n,
	input  wire [W_ADDR-1:0] raddr1,
	output reg  [W_DATA-1:0] rdata1,
	input  wire [W_ADDR-1:0] raddr2,
	output reg  [W_DATA-1:0] rdata2,
	input  wire [W_ADDR-1:0] waddr,
	input  wire [W_DATA-1:0] wdata,
	input  wire              wen
);

// Free: prep.sh turns these into inputs.
(* keep *) wire [W_ADDR-1:0] which;     // rule.v says that it never changes
(* keep *) wire [W_DATA-1:0] other1;
(* keep *) wire [W_DATA-1:0] other2;

reg [W_DATA-1:0] kept;
always @ (posedge clk or negedge rst_n)
	if (!rst_n) begin
		kept   <= {W_DATA{1'b0}};
		rdata1 <= {W_DATA{1'b0}};
		rdata2 <= {W_DATA{1'b0}};
	end else begin
		if (wen && waddr == which) kept <= wdata;
		rdata1 <= raddr1 == which ? kept : other1;
		rdata2 <= raddr2 == which ? kept : other2;
	end

endmodule

`default_nettype wire
