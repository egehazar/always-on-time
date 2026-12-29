// The processor with everything outside it brought out as plain inputs, and the inner
// signals that the timing rule talks about brought out as plain outputs.
// The memory that holds the program answers in the next cycle, always (the chip's SRAM, seen from
// the core with priority). What a load or store asks for may keep the processor waiting, for as long
// as it likes: `d_wait` is free. Like on every such bus, it can do so only while there is an access.

`default_nettype none

module chip (
	input  wire        clk,
	input  wire        rst_n,

	input  wire [31:0] i_hrdata,    // the word that instruction memory returns
	input  wire [31:0] d_hrdata,    // the word that data memory, or a device, returns
	input  wire        d_wait,      // it is not ready yet
	input  wire [51:0] irq,
	input  wire        soft_irq,
	input  wire        timer_irq,

	output wire [31:0] i_haddr,
	output wire        i_fetch,
	output wire [31:0] d_haddr,
	output wire        d_access,
	output wire        d_hwrite,
	output wire [2:0]  d_hsize,
	output wire [31:0] d_hwdata,

	output wire        t_starved,   // no complete instruction in the execute stage
	output wire        t_stall,     // the instruction there has to wait
	output wire        t_trap,      // a trap or interrupt is being taken
	output wire [31:0] t_pc,
	output wire [31:0] t_code,
	output wire [1:0]  t_predicted, // per halfword: fetched as part of a predicted branch
	output wire        t_jump,      // the fetch stage is redirected in this cycle
	output wire [1:0]  t_cond,      // 0 no jump, 1 always, 2 if zero, 3 if not zero
	output wire [31:0] t_offset,
	output wire [4:0]  t_memop,
	output wire [5:0]  t_aluop,
	output wire [2:0]  t_mulop,
	output wire [4:0]  t_rs1,
	output wire [4:0]  t_rs2,
	output wire [4:0]  t_rd,
	output wire        t_special,   // CSR access, sleep or wake hint, fence.i
	output wire [1:0]  t_level,     // halfwords waiting at the execute stage
	output wire        t_btb_valid,
	output wire [31:0] t_btb_src,
	output wire        t_btb_wide,
	output wire [31:0] t_btb_target,
	output wire        t_match,     // the word being fetched holds the remembered branch
	output wire        t_second,    // or the second half of it
	output wire        t_btb_set,   // a taken backward branch is being remembered
	output wire [31:0] t_target,    // where the fetch stage is sent
	output wire [31:0] t_leads_to,  // where the jump at hand leads
	output wire        t_wait_load, // the reasons for waiting, one by one
	output wire        t_wait_div,
	output wire        t_trap_now,  // the trap is entered in this cycle
	output wire [31:0] t_trap_addr,
	output wire        t_debug,     // the debugger is in control, or writes the address
	output wire [31:0] t_fetch_addr,
	                                // what is on its way from memory to the execute stage, in
	                                // order: up to 3 halfwords there (t_code and t_buf_top), two
	                                // words waiting, one word arriving
	output wire [15:0] t_buf_top,
	output wire [2:0]  t_buf_marks,
	output wire [31:0] t_wait0,
	output wire [31:0] t_wait1,
	output wire [1:0]  t_wait0_valid,
	output wire [1:0]  t_wait1_valid,
	output wire [1:0]  t_wait0_marks,
	output wire [1:0]  t_wait1_marks,
	output wire        t_arriving,
	output wire [1:0]  t_arriving_valid,
	output wire [1:0]  t_arriving_marks,
	output wire        t_from_upper, // the next fetch only needs the upper half of its word
	output wire        t_no_upper,   // it does not need the upper half (never happens)
	output wire        t_locked,     // the instruction there has jumped but is not finished
	output wire [1:0]  t_ready,      // halfwords that the execute stage may look at: up to 2
	output wire [1:0]  t_pending,    // words asked for and not here yet
	output wire [1:0]  t_to_drop,    // of these, how many a jump has made useless
	output wire        t_hold,       // the memory has not taken the address yet
	output wire        t_holdoff,    // the first cycle after the reset
	output wire        t_m_stall,    // the memory stage has to wait
	output wire        t_data_late,  // because the bus keeps the access there waiting
	output wire        t_failed,     // the instruction there has failed
	output wire [31:0] t_rs1_value,  // the first operand of the instruction in the execute stage
	output wire [4:0]  t_expects,    // the register that it is taken from
	output wire [4:0]  t_reads,      // the one that the register file is asked for, for the next cycle
	output wire [31:0] t_read,       // what the register file has answered
	output wire [4:0]  t_filled,     // the register that was filled last
`ifdef ONE_REGISTER
	output wire [31:0] t_kept,       // what is in the one register that this model has
`endif
	output wire        t_bus_next,   // an access is under way in the next cycle, or on offer
	output wire        t_asleep,     // or because the processor sleeps
	output wire        t_bus_error   // the memory has reported an error (never happens here)
);

`include "rp2350_params.vh"
`include "taps.vh"
`ifdef ONE_REGISTER
(* hierconn *) wire [31:0] \cpu.core.regs.kept ;
assign t_kept = \cpu.core.regs.kept ;
`endif
`include "hazard3_ops.vh"
localparam W_ADDR = 32;
localparam W_DATA = 32;

wire       pwrup_req;
wire [1:0] i_htrans;
assign i_fetch = i_htrans[1];
wire [1:0] d_htrans;
assign d_access = d_htrans[1];

reg  d_busy;                        // an access has been accepted and is under way
wire d_hready = !(d_busy && d_wait);
always @ (posedge clk or negedge rst_n)
	if (!rst_n)        d_busy <= 1'b0;
	else if (d_hready) d_busy <= d_access;

hazard3_cpu_2port #(
`include "hazard3_config_inst.vh"
) cpu (
	.clk                        (clk),
	.clk_always_on              (clk),
	.rst_n                      (rst_n),
	.pwrup_req                  (pwrup_req),
	.pwrup_ack                  (pwrup_req),
	.clk_en                     (),
	.unblock_out                (),
	.unblock_in                 (1'b0),
	.i_haddr                    (i_haddr),
	.i_hwrite                   (),
	.i_htrans                   (i_htrans),
	.i_hsize                    (),
	.i_hburst                   (),
	.i_hprot                    (),
	.i_hmastlock                (),
	.i_hmaster                  (),
	.i_hready                   (1'b1),
	.i_hresp                    (1'b0),
	.i_hwdata                   (),
	.i_hrdata                   (i_hrdata),
	.d_haddr                    (d_haddr),
	.d_hexcl                    (),
	.d_hwrite                   (d_hwrite),
	.d_htrans                   (d_htrans),
	.d_hsize                    (d_hsize),
	.d_hburst                   (),
	.d_hprot                    (),
	.d_hmastlock                (),
	.d_hmaster                  (),
	.d_hready                   (d_hready),
	.d_hresp                    (1'b0),
	.d_hexokay                  (1'b1),
	.d_hwdata                   (d_hwdata),
	.d_hrdata                   (d_hrdata),
	.dbg_req_halt               (1'b0),
	.dbg_req_halt_on_reset      (1'b0),
	.dbg_req_resume             (1'b0),
	.dbg_halted                 (),
	.dbg_running                (),
	.dbg_data0_rdata            (32'h0),
	.dbg_data0_wdata            (),
	.dbg_data0_wen              (),
	.dbg_instr_data             (32'h0),
	.dbg_instr_data_vld         (1'b0),
	.dbg_instr_data_rdy         (),
	.dbg_instr_caught_exception (),
	.dbg_instr_caught_ebreak    (),
	.dbg_sbus_addr              (32'h0),
	.dbg_sbus_write             (1'b0),
	.dbg_sbus_size              (2'h0),
	.dbg_sbus_vld               (1'b0),
	.dbg_sbus_rdy               (),
	.dbg_sbus_err               (),
	.dbg_sbus_wdata             (32'h0),
	.dbg_sbus_rdata             (),
	.irq                        (irq),
	.soft_irq                   (soft_irq),
	.timer_irq                  (timer_irq)
);

assign t_starved    = \cpu.core.d_starved ;
assign t_stall      = \cpu.core.x_stall ;
assign t_trap       = \cpu.core.m_trap_enter_soon ;
assign t_pc         = \cpu.core.d_pc ;
assign t_code       = \cpu.core.fd_cir ;
assign t_predicted  = \cpu.core.fd_cir_predbranch ;
assign t_jump       = \cpu.core.f_jump_now ;
assign t_cond       = \cpu.core.d_branchcond ;
assign t_offset     = \cpu.core.d_addr_offs ;
assign t_memop      = \cpu.core.d_memop ;
assign t_aluop      = \cpu.core.d_aluop ;
assign t_mulop      = \cpu.core.d_mulop ;
assign t_rs1        = \cpu.core.d_rs1 ;
assign t_rs2        = \cpu.core.d_rs2 ;
assign t_rd         = \cpu.core.d_rd ;
assign t_special    = \cpu.core.d_csr_ren || \cpu.core.d_csr_wen || \cpu.core.d_sleep_wfi
                   || \cpu.core.d_sleep_block || \cpu.core.d_sleep_unblock || \cpu.core.d_fence_i ;
assign t_level      = \cpu.core.frontend.buf_level ;
assign t_btb_valid  = \cpu.core.frontend.btb_valid ;
assign t_btb_src    = \cpu.core.frontend.btb_src_addr ;
assign t_btb_wide   = \cpu.core.frontend.btb_src_size ;
assign t_match      = \cpu.core.frontend.btb_match_word ;
assign t_second     = \cpu.core.frontend.btb_prev_start_of_overhanging ;
assign t_btb_set    = \cpu.core.x_btb_set  && !\cpu.core.x_btb_clear ;
assign t_target     = \cpu.core.f_jump_target ;
assign t_leads_to   = \cpu.core.x_jump_target ;
assign t_wait_load  = \cpu.core.x_stall_on_raw ;
assign t_trap_now   = \cpu.core.m_trap_enter_vld ;
assign t_trap_addr  = \cpu.core.m_trap_addr ;
assign t_debug      = \cpu.core.debug_mode || \cpu.core.debug_dpc_wen ;
assign t_wait_div   = \cpu.core.x_stall_muldiv ;
assign t_btb_target = \cpu.core.frontend.btb_target_addr ;
assign t_fetch_addr = \cpu.core.frontend.fetch_addr ;
assign t_buf_top    = \cpu.core.frontend.hwbuf ;
assign t_buf_marks  = \cpu.core.frontend.cir_predbranch_reg ;
assign t_wait0      = \cpu.core.frontend.fifo_mem[0] ;
assign t_wait1      = \cpu.core.frontend.fifo_mem[1] ;
assign t_wait0_valid = \cpu.core.frontend.fifo_valid_hw[0] ;
assign t_wait1_valid = \cpu.core.frontend.fifo_valid_hw[1] ;
assign t_wait0_marks = \cpu.core.frontend.fifo_predbranch[0] ;
assign t_wait1_marks = \cpu.core.frontend.fifo_predbranch[1] ;
assign t_arriving   = \cpu.core.frontend.mem_data_vld ;
assign t_arriving_valid = \cpu.core.frontend.mem_data_hwvld ;
assign t_arriving_marks = \cpu.core.frontend.mem_data_predbranch ;
assign t_from_upper = !\cpu.core.frontend.mem_aph_hwvld [0];
assign t_no_upper   = !\cpu.core.frontend.mem_aph_hwvld [1];
assign t_locked     = \cpu.core.decode_u.cir_lock_prev ;
assign t_ready      = \cpu.core.fd_cir_vld ;
assign t_pending    = \cpu.core.frontend.pending_fetches ;
assign t_to_drop    = \cpu.core.frontend.ctr_flush_pending ;
assign t_hold       = \cpu.core.frontend.mem_addr_hold ;
assign t_holdoff    = \cpu.core.frontend.reset_holdoff ;
assign t_m_stall    = \cpu.core.m_stall ;
assign t_data_late  = \cpu.core.m_bus_stall ;
assign t_bus_next   = d_access || !d_hready;
assign t_rs1_value  = \cpu.core.x_rs1_bypass ;
assign t_expects    = \cpu.core.d_rs1_predecoded ;
assign t_reads      = \cpu.core.regs.raddr1 ;
assign t_read       = \cpu.core.x_rdata1 ;
assign t_filled     = \cpu.core.mw_rd ;
assign t_failed     = \cpu.core.xm_except  != EXCEPT_NONE;
assign t_bus_error  = |\cpu.core.frontend.cir_bus_err  || \cpu.core.frontend.fifo_err[0]  || \cpu.core.frontend.fifo_err[1] ;
assign t_asleep     = \cpu.core.xm_sleep_wfi  || \cpu.core.xm_sleep_block ;

endmodule

`default_nettype wire
