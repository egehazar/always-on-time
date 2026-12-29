// The timing rule, checked against the chip's own circuit.
//
// Everything outside the processor is left free: in each clock cycle the instruction memory
// may return any word, the registers may hold any numbers, the interrupt lines any values, and
// what a load or store asks for may take any time. So whatever is proved here holds for every
// program and every input.
//
// THE RULE. From a jump on, every instruction finishes at most this many cycles after the
// instruction before it:
//
//   1                       every instruction
//   + 1                     it uses the register that the instruction before it just loaded
//                           (the data of a store does not count, its address does)
//   + 1                     the instruction before it jumped, or is a branch that goes back
//                           (which may have been predicted, rightly or not)
//   + 1 more                and it is itself a 32-bit instruction at an odd halfword
//   + 18 (divu, remu)       a division (the RP2350 manual's table says one less)
//   + 19 (div, rem)
//   + the waiting           the instruction before it is a load or a store, and what it asks for
//                           keeps the processor waiting: that many cycles. (Never the chip's own
//                           memory, for the core with priority. Sensors and pins may.)
//
// cost.vh works all of this out from the bits of the two instructions.
//
// The rule stops applying when a trap or interrupt is taken, or when an instruction is
// reached that cost.vh does not cover: a CSR access, an atomic, a fence, wfi, cm.push ...
// It applies again from the next jump on.
//
// WHAT IS TAKEN FOR GRANTED
//   - the memory that holds the program answers in the next cycle (the RP2350's SRAM, for the
//     core with priority), also while a load or store waits for something slower
//   - the program does not change its own code, and never jumps into the middle of one of
//     its own instructions
//   - memory protection does not object to the code being run, and no breakpoint is set
//   - no debugger is attached
//
// THE PROOF is cut in parts, each with as little of the chip as it needs:
//   QUIET    on the whole chip: the debug logic stays quiet; a trap is always announced and goes
//            to an even address; and a failed instruction always leads to one, at once
//   IDLE     without addresses, given QUIET: nothing but a division waits for the divider
//   READY    on the chip without trap logic, given QUIET and IDLE: the fetch unit's bookkeeping
//            is in order, and only a load or store that waits ever holds anything up
//   STEADY   given READY: an instruction that has jumped, and still waits, finds the same value in
//            its register when it finishes
//   FLOW     the same, given READY and STEADY: the processor carries out what is in memory,
//            in the order that the program says; and what the chip marks as the remembered
//            branch is that branch, which goes back
//   DIVIDER  without addresses, given QUIET: only a division waits for the divider, and never
//            longer than its cost says
//   OTHERS   without addresses, given READY and FLOW: all other waiting stays within the
//            rest of the cost; and only a load or store ever waits for the bus
//   TOTAL    given DIVIDER and OTHERS: the rule
//
// lean/Ontime/Rule.lean says the same as a condition on a run (`Follows`), line by line:
//   code     is code_right     what is at hand is what is in memory at its address
//   way      is way_right      it is where the instruction before it leads
//   rule     is TOTAL          and it finishes in time
//   only     is waits_right    and only what follows a load or store waits for the bus
// each as long as every instruction since the jump at the start was a covered one. Every call,
// return or other jump without a condition is such a start (jumps_right), except when it is the
// first instruction after the processor was asleep or took a trap.

`default_nettype none

`ifdef ABS
`define CUT
`endif
`ifdef STEADY
`define CUT
`endif

module rule (
	input wire        clk,
	input wire [31:0] i_hrdata,
	input wire [31:0] d_hrdata,
	input wire        d_wait,
	input wire [31:0] rs1_value,
	input wire [31:0] rs2_value,
	input wire [51:0] irq,
	input wire        soft_irq,
	input wire        timer_irq,
	input wire        begin_here
`ifdef CUT
	// The answers of the trap, interrupt, protection and debug logic, left free as well.
	, input wire trap_now, input wire trap_soon, input wire trap_is_irq, input wire [31:0] trap_addr,
	input wire trap_mmode, input wire exec_mmode, input wire data_mmode, input wire trap_wfi,
	input wire data_denied, input wire trig_d,
	input wire csr_illegal, input wire [31:0] csr_value, input wire wake,
	input wire may_gate, input wire may_power_down, input wire may_sleep, input wire [31:0] return_addr
`endif
`ifdef ABS
	, input wire match
`endif
`ifdef STEADY
	, input wire [4:0] any_register
`endif
`ifdef FLOW
	, input wire [31:0] any_place, input wire [15:0] any_piece
`endif
`ifdef SHOW
	, output wire [31:0] s_pc, output wire [31:0] s_code, output wire s_here, output wire s_done,
	output wire s_trap, output wire s_jumps, output wire [1:0] s_predicted, output wire [5:0] s_cost,
	output wire s_on, output wire [2:0] s_credit, output wire [5:0] s_age, output wire s_late,
	output wire [1:0] s_level, output wire [31:0] s_fetch, output wire s_fetching,
	output wire s_btb, output wire [31:0] s_btb_src, output wire s_btb_wide, output wire [31:0] s_btb_target,
	output wire s_excluded, output wire s_wrong, output wire [15:0] s_claims,
	output wire x_bus, output wire x_woke, output wire x_late, output wire x_m_stall
`ifdef FLOW      // shown one by one under each cycle
	, output wire x_stretch, output wire x_locked, output wire x_keeping, output wire [31:0] x_kept_at,
	output wire [31:0] x_kept, output wire [31:0] x_fetch_addr, output wire x_from_upper, output wire x_second,
	output wire [8:0] x_there, output wire [8:0] x_mark, output wire [31:0] x_line_end, output wire [31:0] x_place,
	output wire [15:0] x_piece, output wire x_asking, output wire [31:0] x_asked, output wire x_arriving,
	output wire x_going, output wire x_go_on, output wire x_go_to, output wire [31:0] x_on_there,
	output wire [31:0] x_to_there, output wire x_low_first, output wire x_high_first, output wire x_low_second,
	output wire x_was_wide, output wire [31:0] x_target, output wire x_btb_set
`endif
`endif
);

`include "hazard3_ops.vh"
`include "cost.vh"


`ifdef STEP       // from any state in which the claims hold, one step (see step.sh)
wire rst_n = 1'b1;
reg first = 1'b1;
always @ (posedge clk) first <= 1'b0;
`else
reg rst_n = 1'b0;
always @ (posedge clk) rst_n <= 1'b1;
`endif

wire        starved, stall, trap, jumps, special, fetching, btb_valid, btb_wide, btb_set;
wire        t_match, second, t_trap_now, t_debug, wait_load, wait_div;
wire [31:0] pc, code, offset, btb_src, btb_target, fetch_addr, i_haddr, target, leads_to, t_trap_addr;
wire [1:0]  predicted, cond, level;
wire [4:0]  memop, rs1, rs2, rd;
wire [5:0]  aluop;
wire [2:0]  mulop;
wire [15:0] buf_top;
wire [31:0] wait0, wait1;
wire [2:0]  buf_marks;
wire [1:0]  wait0_valid, wait1_valid, wait0_marks, wait1_marks, arriving_valid, arriving_marks;
wire        arriving, from_upper, no_upper, locked, hold, holdoff, m_stall, data_late, asleep, bus_error, failed, bus_next;
wire [1:0]  ready, pending, to_drop;

`ifdef STEADY
wire [31:0] t_rs1, read, kept_there;
wire [4:0]  expects, reads, filled;
reg  [4:0]  any_register_was = 0;
reg         begun = 0;
always @ (posedge clk) begin any_register_was <= any_register; begun <= 1'b1; end
always @ (*) if (begun) assume (any_register == any_register_was);
chip_reg chip (
	.\cpu.core.regs.which.i (any_register), .t_rs1_value (t_rs1), .t_expects (expects), .t_reads (reads),
	.t_read (read), .t_filled (filled), .t_kept (kept_there),
`elsif ABS
chip_abs chip (
	.\cpu.core.frontend.btb_match_word.i (match),
`else
`ifdef CUT
chip_cut chip (
`else
chip chip (
`endif
	.i_haddr (i_haddr),
`endif
`ifdef CUT
	.\cpu.core.m_trap_enter_vld.i (trap_now), .\cpu.core.m_trap_enter_soon.i (trap_soon),
	.\cpu.core.m_trap_is_irq.i (trap_is_irq), .\cpu.core.m_trap_addr.i (trap_addr),
	.\cpu.core.m_mmode_trap_entry.i (trap_mmode), .\cpu.core.x_mmode_execution.i (exec_mmode),
	.\cpu.core.x_mmode_loadstore.i (data_mmode), .\cpu.core.x_trap_wfi.i (trap_wfi),
	.\cpu.core.x_exec_pmp_fail.i (1'b0), .\cpu.core.x_loadstore_pmp_fail.i (data_denied),
	.\cpu.core.x_trig_break.i (1'b0), .\cpu.core.x_trig_break_d_mode.i (trig_d),
	.\cpu.core.x_csr_illegal_access.i (csr_illegal), .\cpu.core.x_csr_rdata.i (csr_value),
	.\cpu.core.m_sleep_stall_release.i (wake), .\cpu.core.m_pwr_allow_clkgate.i (may_gate),
	.\cpu.core.m_pwr_allow_power_down.i (may_power_down), .\cpu.core.m_pwr_allow_sleep_on_block.i (may_sleep),
	.\cpu.core.m_exception_return_addr.i (return_addr),
	.\cpu.core.debug_mode.i (1'b0), .\cpu.core.debug_dpc_wen.i (1'b0), .\cpu.core.debug_dpc_wdata.i (32'h0),
`endif
	.clk (clk), .rst_n (rst_n),
	.i_hrdata (i_hrdata), .d_hrdata (d_hrdata), .d_wait (d_wait),
	.irq (irq), .soft_irq (soft_irq), .timer_irq (timer_irq),
`ifndef STEADY
	.\cpu.core.x_rs1_bypass.i (rs1_value), .\cpu.core.x_rs2_bypass.i (rs2_value),
`endif
	.i_fetch (fetching),
	.t_starved (starved), .t_stall (stall), .t_trap (trap), .t_pc (pc), .t_code (code),
	.t_predicted (predicted), .t_jump (jumps), .t_cond (cond), .t_offset (offset),
	.t_memop (memop), .t_aluop (aluop), .t_mulop (mulop),
	.t_rs1 (rs1), .t_rs2 (rs2), .t_rd (rd), .t_special (special), .t_level (level),
	.t_btb_valid (btb_valid), .t_btb_src (btb_src), .t_btb_wide (btb_wide), .t_btb_target (btb_target),
	.t_fetch_addr (fetch_addr), .t_btb_set (btb_set), .t_target (target), .t_leads_to (leads_to),
	.t_match (t_match), .t_second (second), .t_wait_load (wait_load), .t_wait_div (wait_div),
	.t_trap_now (t_trap_now), .t_trap_addr (t_trap_addr), .t_debug (t_debug),
	.t_buf_top (buf_top), .t_buf_marks (buf_marks), .t_wait0 (wait0), .t_wait1 (wait1),
	.t_wait0_valid (wait0_valid), .t_wait1_valid (wait1_valid),
	.t_wait0_marks (wait0_marks), .t_wait1_marks (wait1_marks),
	.t_arriving (arriving), .t_arriving_valid (arriving_valid), .t_arriving_marks (arriving_marks),
	.t_from_upper (from_upper), .t_no_upper (no_upper), .t_locked (locked), .t_ready (ready), .t_pending (pending),
	.t_to_drop (to_drop), .t_hold (hold), .t_holdoff (holdoff),
	.t_m_stall (m_stall), .t_data_late (data_late), .t_asleep (asleep), .t_bus_error (bus_error), .t_failed (failed),
	.t_bus_next (bus_next)
);

`ifdef SHOW
reg zero = 1'b0;     // the tool cannot write an output that is directly an input
always @ (posedge clk) zero <= zero && trap;
`endif

// ---- QUIET ----

`ifdef QUIET
always @ (*) if (rst_n) begin
	assert (!t_debug);
	assert (!(t_trap_now && !trap));
	assert (!(t_trap_now && t_trap_addr[0]));
	assert (!(failed && !t_trap_now));
end
`endif
`ifdef CAN_TRAP    // must be refuted: traps do happen here, so QUIET is not true for an empty reason
always @ (*) if (rst_n) assert (!(t_trap_now && trap && !t_trap_addr[0]));
`endif
`ifdef CUT
always @ (*) if (trap_now) begin
	assume (trap_soon);
	assume (!trap_addr[0]);
end
always @ (*) if (rst_n && failed) assume (trap_now);
`endif

// ---- the code does not change while it runs ----
//
// The only place where the processor remembers old code is the branch predictor: the last
// taken backward branch. So it is enough to say: whenever that place in memory is fetched
// again, the same branch is still there.

reg [31:0] kept = 0;       // that branch, as it was executed
reg [31:0] kept_at = 0;    // and its address
reg        keeping = 0;
always @ (posedge clk) if (btb_set) begin
	kept    <= code;
	kept_at <= pc;
	keeping <= 1'b1;
end
wire        kept_wide = kept[1:0] == 2'b11;
wire [31:0] kept_next = kept_at + 32'd2;   // where its second half is, if it has one

// By the chip's own marks: the first half of the word that comes back, or its second half,
// is where the remembered branch starts.
`ifdef ABS
wire marked = match;
`else
wire marked = t_match;
`endif
reg low_first = 0, high_first = 0, low_second = 0, was_wide = 0;
wire straight = fetching && !jumps;        // the word after the last one, not a jump's target
always @ (posedge clk) begin
	low_first  <= straight && marked && !btb_src[1];
	high_first <= straight && marked && btb_src[1];
	low_second <= straight && second;
	was_wide   <= btb_wide;
end
// If these marks are right, the same branch is still there. All that matters of it for the
// timing: how long it is, that it is a branch, and that it goes back.
function starts_branch(input [15:0] h, input w);
	starts_branch = w ? h[6:0] == 7'b1100011 : h[1:0] == 2'b01 && h[15:14] == 2'b11 && h[12];
endfunction
wire marks_right = !(marked && !btb_valid)
	&& !(low_first  && !starts_branch(i_hrdata[15:0], was_wide))
	&& !(low_first  && was_wide && !i_hrdata[31])
	&& !(high_first && !starts_branch(i_hrdata[31:16], was_wide))
	&& !(low_second && !i_hrdata[15]);
`ifdef ABS
`ifndef IDLE
always @ (*) assume (marks_right);
`endif
`else
reg [31:0] asked = 0;      // the address fetched in the previous cycle
reg        asking = 0;
always @ (posedge clk) begin
	asked  <= i_haddr;
	asking <= fetching;
end
always @ (*) if (asking && keeping) begin
	if (kept_at == asked)                          assume (i_hrdata[15:0]  == kept[15:0]);
	if (kept_at == (asked | 32'd2))                assume (i_hrdata[31:16] == kept[15:0]);
	if (kept_wide && kept_next == asked)           assume (i_hrdata[15:0]  == kept[31:16]);
	if (kept_wide && kept_next == (asked | 32'd2)) assume (i_hrdata[31:16] == kept[31:16]);
end
`endif

// ---- what the execute stage holds ----

wire here = !starved;             // a complete instruction is there
wire done = here && !stall;       // and it leaves in this cycle
wire wide = code[1:0] == 2'b11;

wire excluded = !supported(code);

// While the bus keeps a load or store waiting, the instruction after it cannot finish. If that is a
// jump, it jumps all the same: the fetch unit already goes on behind it, and it only stays. From
// then on the chip says `locked`. The exception is what comes right after the processor was asleep
// or took a trap: there the lock can be an old one, and so can an access that is still under way.
// So `woke` lasts until an instruction finishes with nothing left on the bus.
reg  woke = 0;
always @ (posedge clk) woke <= trap || ((asleep || woke) && (!done || bus_next));
wire leapt = locked && !woke && !(here && excluded);
wire leaps = jumps || leapt;      // for an instruction that finishes: it jumps, now or before

// A stretch: since a jump, only covered instructions and no trap. (Before the first jump, the
// proof does not know where the instructions come from, and an instruction that is no jump may look
// like one to the chip: that does not count.)
wire is_jump = always_jumps(code) || may_jump(code);
reg  stretch = 0;
always @ (posedge clk)
	stretch <= rst_n && !trap && !(here && excluded) && (stretch || (done && leaps && is_jump && !woke));

// If any part of what is executed carries the chip's mark for the remembered branch, then it is
// that branch, all of it.
wire any_mark = predicted[0] || (wide && predicted[1]);
wire lined_up = !(here && any_mark)
	|| (predicted[0] && (!wide || predicted[1]) && wide == btb_wide && may_jump(code) && backward(code));
`ifdef ABS
`ifndef IDLE
always @ (*) if (stretch) assume (lined_up);
`endif
`endif

// ---- READY ----

// In a stretch the processor is not asleep, and only the bus makes it wait.
wire awake = !(stretch && (asleep || woke)) && !(stretch && !trap && m_stall && !data_late);
// How the words on their way fill the buffers.
wire queue = !no_upper && !bus_error && !(|wait1_valid && !(|wait0_valid)) && !(arriving && |wait1_valid)
	&& !(arriving && arriving_valid == 0)
	&& ready == (level == 2'd3 ? 2'd2 : level) && !(holdoff && (level != 0 || |wait0_valid || arriving));
// Locked: an instruction has jumped already and still waits, for the bus. cm.popret does that by itself.
reg  was_late = 0;
always @ (posedge clk) was_late <= data_late;
wire lock_right = !locked || (!stretch && (woke || (here && excluded))) || (leapt && here && was_late);
`ifdef OTHERS
`define AFTER_READY
`endif
`ifdef STEADY
`define AFTER_READY
`endif
`ifdef AFTER_READY
always @ (*) if (rst_n) begin
	assume (awake);
	assume (queue);
	assume (lock_right);
end
`endif

// ---- STEADY ----
//
// A jump by a register that waits looks at the register again when it finishes. It still finds the
// same value.
// (With a mark on one half only, the chip does not carry it out: it fetches it once more.)
wire       by_register = here && !excluded && jumps_by_register(code) && !(wide && ^predicted);
wire       jumped_and_waits = by_register && !done && (jumps || locked) && !asleep && !woke && !trap;
reg        waited_so = 0;
reg [31:0] value_was = 0;
`ifdef STEADY
wire [31:0] value = t_rs1;
`elsif CUT
wire [31:0] value = rs1_value;
`endif
`ifdef CUT
always @ (posedge clk) begin
	waited_so <= rst_n && jumped_and_waits;
	value_was <= value;
end
`ifdef STEADY
// The register file in this model keeps one register, any one. So it is enough to look at that one.
reg [4:0] asked_for = 0;                   // the register that was asked for in the last cycle
always @ (posedge clk) asked_for <= rst_n ? reads : 5'd0;
wire       same_value = !(waited_so && rs1 == any_register && value != value_was);
// Four helper facts, so that every cycle hands all of this on to the next.
// What was read is what is there, unless the register was filled in that very cycle.
wire       read_right = !(asked_for == any_register && filled != any_register && read != kept_there);
// The right register was read.
wire       right_one  = !(by_register && (asked_for != rs1 || expects != rs1));
// It does not wait for a load to fill that register.
wire       not_loading = !(waited_so && wait_load);
// Whoever has jumped, and is still there, has waited like this in the last cycle.
wire       still_there = !(by_register && locked && !asleep && !woke && !trap && !waited_so);
wire [4:0] steady = {still_there, not_loading, right_one, read_right, same_value};
generate genvar s; for (s = 0; s < 5; s = s + 1) begin: steady_claim
`ifdef STEP
	always @ (*) if (first) assume (steady[s]); else assert (steady[s]);
`else
	always @ (*) if (rst_n) assert (steady[s]);
`endif
end endgenerate
`elsif READY
`else
always @ (*) if (waited_so) assume (value == value_was);
`endif
`endif

// ---- IDLE ----

wire idle = !(wait_div && !trap && !(here && divides(code) != 0));
`ifdef IDLE
always @ (*) if (rst_n) assert (idle);
`endif
`ifdef FLOW     // and READY
always @ (*) if (rst_n) assume (idle);
`endif

// ---- FLOW ----

`ifdef FLOW
// The program never jumps into the middle of one of its own instructions: whatever overlaps with
// the remembered branch is that branch.
wire overlaps  = keeping && (pc == kept_at || (kept_wide && pc == kept_next) || (wide && pc + 32'd2 == kept_at));
wire same_code = pc == kept_at && code[15:0] == kept[15:0] && (!wide || code[31:16] == kept[31:16]);
always @ (*) assume (!(here && overlaps && !same_code));

// Any place in memory, and the 16 bits that are there, always.
wire [31:0] place = {any_place[31:1], 1'b0};
wire [15:0] piece = any_piece;
reg  [31:0] place_was = 0;
reg  [15:0] piece_was = 0;
always @ (posedge clk) begin place_was <= place; piece_was <= piece; end
`ifdef STEP
always @ (*) if (!first) assume (place == place_was && piece == piece_was);
`else
always @ (*) if (rst_n) assume (place == place_was && piece == piece_was);
`endif
always @ (*) if (asking) begin
	if (place == asked)           assume (i_hrdata[15:0]  == piece);
	if (place == (asked | 32'd2)) assume (i_hrdata[31:16] == piece);
end

// Everything on its way from memory to the execute stage, in order. Each halfword has an
// address: the first one is at pc, and each following one comes 2 later, except after the
// remembered branch, where the chip goes straight to the branch's target, and after an instruction
// that has jumped and still waits, where it goes to that jump's target. So an address is written
// here as a count of halfwords from pc or from one of these targets.
wire [8:0]   is_there = {{2{arriving}} & arriving_valid, wait1_valid, wait0_valid,
                         level == 2'd3, level >= 2'd2, level != 2'd0};
wire [8:0]   mark = {arriving_marks, wait1_marks, wait0_marks, buf_marks};
wire [143:0] half = {i_hrdata, wait1, wait0, buf_top, code};

wire [31:0] next_fetch = {fetch_addr[31:2], from_upper, 1'b0};
wire [31:0] last_half  = btb_src + (btb_wide ? 32'd2 : 32'd0);
reg  [31:0] went_to = 0;     // where the last jump went
always @ (posedge clk) if (jumps) went_to <= target;

wire [31:0] pc_place = place - pc,      to_place = place - btb_target,      go_place = place - went_to;
wire [31:0] pc_src   = btb_src - pc,    to_src   = btb_src - btb_target,    go_src   = btb_src - went_to;
wire [31:0] pc_last  = last_half - pc,  to_last  = last_half - btb_target,  go_last  = last_half - went_to;
wire [31:0] pc_asked = asked - pc,      to_asked = asked - btb_target,      go_asked = asked - went_to;
wire [31:0] pc_next  = next_fetch - pc, to_next  = next_fetch - btb_target, go_next  = next_fetch - went_to;

reg [4:0] n;               // halfwords since pc, or since the target
reg       t, g;            // of the remembered branch, of the jump
reg       behind, known;   // behind the jump that waits; or in a stretch
reg       had, had_mark, was_src, was_last, is_src, is_last, upper;
reg       good, right_piece, in_step;
integer j;
always @ (*) begin
	n = 5'd0; t = 1'b0; g = 1'b0; behind = 1'b0; known = stretch;
	had = 1'b0; had_mark = 1'b0; was_src = 1'b0; was_last = 1'b0;
	is_src = 1'b0; is_last = 1'b0; upper = 1'b0;
	good = 1'b1; right_piece = 1'b1; in_step = 1'b1;
	for (j = 0; j < 9; j = j + 1) begin
	if (leapt && !behind && (j == 2 || (j == 1 && !wide))) begin      // here the line starts anew
		behind = 1'b1; known = 1'b1;
		n = 5'd0; t = 1'b0; g = 1'b1; had = 1'b0; had_mark = 1'b0; was_src = 1'b0; was_last = 1'b0;
	end
	if (is_there[j] && known) begin
		is_src  = (t ? to_src : g ? go_src : pc_src) == {26'd0, n, 1'b0};
		is_last = (t ? to_last : g ? go_last : pc_last) == {26'd0, n, 1'b0};
		upper   = (t ? btb_target[1] : g ? went_to[1] : pc[1]) ^ n[0];
		if ((t ? to_place : g ? go_place : pc_place) == {26'd0, n, 1'b0} && half[16*j +: 16] != piece) right_piece = 1'b0;
		if (j >= 3 && upper != (j == 4 || j == 6 || j == 8)) in_step = 1'b0;      // which half of its word
		if (j == 7 && (t ? to_asked : g ? go_asked : pc_asked) != {26'd0, n, 1'b0}) in_step = 1'b0;
		if (j == 8 && (t ? to_asked : g ? go_asked : pc_asked) + 32'd2 != {26'd0, n, 1'b0}) in_step = 1'b0;
		// a mark: this is the remembered branch
		if (mark[j] && !(keeping && (is_src || is_last))) good = 1'b0;
		// both halves of it, or none
		if (had && btb_wide && was_src && is_last && mark[j] != had_mark) good = 1'b0;
		// a word arrives whole: its upper half alone only where the line starts anew, its lower
		// half alone only where the line leaves it
		if ((j == 4 || j == 6 || j == 8) && !is_there[j-1] && had && !(had_mark && was_last)) good = 1'b0;
		if ((j == 3 || j == 5 || j == 7) && !is_there[j+1] && !(mark[j] && is_last)) good = 1'b0;
		had = 1'b1; had_mark = mark[j]; was_src = is_src; was_last = is_last;
		if (mark[j] && is_last) begin n = 5'd0; t = 1'b1; end
		else n = n + 5'd1;
	end
	end
	// and the next one to be fetched continues the line
	if (known) begin
		if ((t ? to_next : g ? go_next : pc_next) != {26'd0, n, 1'b0}) in_step = 1'b0;
		if (had && btb_wide && was_src && had_mark != second) good = 1'b0;
		if (second && !(keeping && btb_wide && (t ? to_last : g ? go_last : pc_last) == {26'd0, n, 1'b0})) good = 1'b0;
		if (from_upper && had && !(had_mark && was_last)) good = 1'b0;
	end
end

// The remembered branch. (The chip may forget it while its mark is still on the way, so this
// must not depend on whether it is still valid.)
wire memory_right = (!btb_valid || keeping) && (!keeping || (btb_src == kept_at && btb_wide == kept_wide
	&& btb_target == kept_at + distance(kept) && may_jump(kept) && backward(kept)));

// The way that the program goes: after an instruction, where may the next one be?
reg        going = 0, may_go_on = 0, may_go_to = 0, anywhere = 0;
reg [31:0] on_there = 0, to_there = 0;
always @ (posedge clk) begin
	if (done || trap || !rst_n) going <= rst_n && stretch && done && !trap && !excluded;
	if (done) begin
		on_there  <= pc + (wide ? 32'd4 : 32'd2);
		to_there  <= pc + distance(code);
		anywhere  <= jumps_by_register(code);
		may_go_to <= always_jumps(code) || (may_jump(code) && (backward(code) || leaps));
		may_go_on <= !always_jumps(code) && !(may_jump(code) && !backward(code) && leaps);
	end
end
wire way_right = !going || anywhere || (may_go_on && pc == on_there) || (may_go_to && pc == to_there);

// A jump takes place in the cycle in which its instruction finishes, or has taken place before, so
// that a stretch starts there. The exception: the first instruction after a sleep or a trap.
wire jumps_right = !(done && !trap && !excluded)
	|| (always_jumps(code) ? leaps || (woke && !stretch) : may_jump(code) || !leaps || !stretch);
// And a jump that waits still leads to where it went.
wire leap_right = !leapt || (is_jump ? went_to == leads_to : !stretch);

// The marks as the other parts use them.
wire marks_known = !(low_first && !(keeping && asking && asked == {kept_at[31:2], 2'b00} && !kept_at[1] && was_wide == kept_wide))
	&& !(high_first && !(keeping && asking && asked == {kept_at[31:2], 2'b00} && kept_at[1] && was_wide == kept_wide))
	&& !(low_second && !(keeping && asking && kept_wide && asked == kept_next));

// What this gives: the instruction at hand is the one at pc, and all the rest follows from it.
wire code_right = !here || !(pc == place && code[15:0] != piece
                                       || wide && pc + 32'd2 == place && code[31:16] != piece);
// Helper facts, without which the others do not follow from one cycle to the next.
wire even = !pc[0] && fetch_addr[1:0] == 0 && !kept_at[0] && !on_there[0] && !to_there[0] && !went_to[0];
wire asks = arriving == asking && asked[1:0] == 0 && pending == {1'b0, arriving} && to_drop == 0 && !hold;
wire second_known = !second || (keeping && kept_wide && fetch_addr == kept_next && !from_upper);
wire [3:0] ready_claims = {awake, queue, asks, lock_right};
`ifdef COVER      // must be refuted: in a stretch, the remembered branch is at hand, marked, and what
                  // follows it in the buffer already comes from its target
always @ (*) if (rst_n) begin
	assume (&ready_claims);
	assert (!(stretch && going && here && predicted[0] && t && level == 2'd3));
end
wire [12:0] claims = 13'h1fff;
`else
`ifdef READY
generate genvar k; for (k = 0; k < 4; k = k + 1) begin: claim
	always @ (*) if (rst_n) assert (ready_claims[k]);
end endgenerate
wire [12:0] claims = 13'h1fff;
`else
always @ (*) if (rst_n) assume (&ready_claims);
wire [12:0] claims = {leap_right, second_known, even, marks_right, lined_up || !stretch, jumps_right,
	way_right || !stretch, code_right || !stretch, good, in_step, right_piece, marks_known, memory_right};
generate genvar k; for (k = 0; k < 13; k = k + 1) begin: claim
`ifdef STEP
	always @ (*) if (first) assume (claims[k]); else assert (claims[k]);
`else
	always @ (*) if (rst_n) assert (claims[k]);
`endif
end endgenerate
`endif
`endif
`ifdef SHOW
assign s_claims = {3'd0, ~claims & {13{rst_n}}};
assign x_stretch = stretch; assign x_locked = locked; assign x_keeping = keeping; assign x_kept_at = kept_at;
assign x_kept = kept; assign x_fetch_addr = fetch_addr; assign x_from_upper = from_upper; assign x_second = second;
assign x_there = is_there; assign x_mark = mark; assign x_line_end = (t ? btb_target : g ? went_to : pc) + {26'd0, n, 1'b0}; assign x_place = place ^ {32{zero}};
assign x_piece = piece ^ {16{zero}}; assign x_asking = asking; assign x_asked = asked; assign x_arriving = arriving;
assign x_going = going; assign x_go_on = may_go_on; assign x_go_to = may_go_to; assign x_on_there = on_there;
assign x_to_there = to_there; assign x_low_first = low_first; assign x_high_first = high_first;
assign x_low_second = low_second; assign x_was_wide = was_wide; assign x_target = target; assign x_btb_set = btb_set;
`endif
`endif

// ---- what the previous instruction was ----

reg [31:0] before = 0;     // its bits
reg        jumped = 0;     // and whether it jumped

wire uses   = loads(before) != 0 && (loads(before) == needs1(code) || loads(before) == needs2(code));
wire turned = always_jumps(before) || (may_jump(before) && (jumped || backward(before)));

wire [2:0] base = 3'd1
`ifndef NO_LOAD_USE
	+ (uses ? 3'd1 : 3'd0)
`endif
`ifndef NO_TURN
	+ (turned ? 3'd1 : 3'd0)
`endif
`ifndef NO_ODD
	+ (turned && wide && pc[1] ? 3'd1 : 3'd0)
`endif
	;
`ifdef MANUAL   // what the RP2350's manual says
wire [4:0] extra = here && |divides(code) ? divides(code) - 5'd1 : 5'd0;
`else
wire [4:0] extra = here ? divides(code) : 5'd0;
`endif
wire [5:0] cost  = {3'd0, base} + {1'b0, extra};

// ---- the watcher ----

// Cycles in which the bus keeps the processor waiting are not counted here.

`ifdef NO_WAIT
wire      late = 1'b0;
`else
wire      late = data_late;
`endif
reg       on = 0;        // a stretch is being followed
reg [5:0] age = 1;       // cycles since the last finished instruction, this one included
reg [2:0] other = 1;     // of these: not waiting for the divider
reg [4:0] dividing = 0;  // of these before this one: waiting for the divider

wire       live = on && !trap && !(here && excluded);
wire [2:0] other_now    = other - (wait_div ? 3'd1 : 3'd0);
wire [5:0] dividing_now = {1'b0, dividing} + (wait_div ? 6'd1 : 6'd0);

always @ (posedge clk) begin
	if (rst_n) begin
		if (done) begin
			before <= code;
			jumped <= leaps;
		end
		if (done || !live) begin
			age      <= 6'd1;
			other    <= 3'd1;
			dividing <= 5'd0;
		end else if (!late) begin
			if (age != 6'h3f) age <= age + 6'd1;
			if (!wait_div && other != 3'd7) other <= other + 3'd1;
			if (wait_div && dividing != 5'h1f) dividing <= dividing + 5'd1;
		end
		if (!live) on <= begin_here && done && leaps && is_jump && !woke && !trap && !excluded;
	end
end

// The most that can still be needed while no instruction is there yet: 4 cycles.
wire wrong_other   = rst_n && live && !late && (done ? other > base : other_now > 3'd3);
wire wrong_divider = rst_n && live && !late && dividing_now > {1'b0, extra};
wire wrong_total   = rst_n && live && !late && (done ? age > cost : age > 6'd22);

// Whatever waits for the bus follows a load or a store.
wire waits_right = !(rst_n && live && late && !accesses(before));
// Every cycle is counted once.
wire adds_up = !(rst_n && live) || age == {3'd0, other} + {1'b0, dividing};

`ifdef SHOW
assign s_pc = pc; assign s_code = code; assign s_here = here; assign s_done = done;
assign s_trap = trap ^ zero; assign s_jumps = jumps; assign s_predicted = predicted; assign s_cost = cost;
assign s_on = on; assign s_credit = other; assign s_age = age; assign s_late = wait_div;
assign s_level = level; assign s_fetching = fetching;
`ifdef ABS
assign s_fetch = fetch_addr;
`else
assign s_fetch = i_haddr;
`endif
`ifndef FLOW
assign s_claims = 16'd0;
`endif
assign s_btb = btb_valid; assign s_btb_src = btb_src; assign s_btb_wide = btb_wide; assign s_btb_target = btb_target;
assign x_bus = bus_next; assign x_woke = woke; assign x_late = data_late; assign x_m_stall = m_stall;
assign s_excluded = here && excluded; assign s_wrong = wrong_other || wrong_divider || wrong_total;
`else
`ifdef DIVIDER
always @ (*) assert (!wrong_divider);
`endif
`ifdef OTHERS
always @ (*) begin
	assert (!wrong_other);
	assert (waits_right);
end
`endif
`ifdef TOTAL
always @ (*) begin
	assume (!wrong_divider);
	assume (!wrong_other);
	assert (adds_up);
	assert (!wrong_total);
end
`endif
`ifdef WHOLE   // everything at once, for the search for violations
`ifdef AT_ONCE // a shorter search: no device makes it wait
always @ (*) assume (!d_wait);
`endif
always @ (*) begin
	assert (!wrong_divider);
	assert (!wrong_other);
	assert (!wrong_total);
end
`endif
`endif

endmodule

`default_nettype wire
