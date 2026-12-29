// RP2350 datasheet, section 3.8.8, table 387: the values the chip was made with.
// Differences, none of which reaches the timing of ordinary instructions:
//  - RESET_VECTOR points at our program instead of the boot ROM.
//  - The PMP keeps its size (11 regions) but the fixed regions' addresses are left at 0:
//    they only decide permissions in user mode, and we stay in machine mode.
localparam RESET_VECTOR        = 32'h20080000;
localparam MTVEC_INIT          = 32'h20081000;
localparam EXTENSION_A         = 1;
localparam EXTENSION_C         = 1;
localparam EXTENSION_M         = 1;
localparam EXTENSION_ZBA       = 1;
localparam EXTENSION_ZBB       = 1;
localparam EXTENSION_ZBC       = 0;
localparam EXTENSION_ZBS       = 1;
localparam EXTENSION_ZCB       = 1;
localparam EXTENSION_ZCMP      = 1;
localparam EXTENSION_ZBKB      = 1;
localparam EXTENSION_ZIFENCEI  = 1;
localparam EXTENSION_XH3BEXTM  = 1;
localparam EXTENSION_XH3IRQ    = 1;
localparam EXTENSION_XH3PMPM   = 1;
localparam EXTENSION_XH3POWER  = 1;
localparam CSR_M_MANDATORY     = 1;
localparam CSR_M_TRAP          = 1;
localparam CSR_COUNTER         = 1;
localparam U_MODE              = 1;
localparam PMP_REGIONS         = 11;
localparam PMP_GRAIN           = 3;
localparam PMP_HARDWIRED       = 11'h700;
localparam PMP_HARDWIRED_ADDR  = {11{32'h0}};
localparam PMP_HARDWIRED_CFG   = {11{8'h00}};
localparam DEBUG_SUPPORT       = 1;
localparam BREAKPOINT_TRIGGERS = 4;
localparam NUM_IRQS            = 52;
localparam IRQ_PRIORITY_BITS   = 4;
localparam IRQ_INPUT_BYPASS    = {NUM_IRQS{1'b1}};
localparam MVENDORID_VAL       = 32'h00000493;
localparam MIMPID_VAL          = 32'h86fc4e3f;
localparam MHARTID_VAL         = 32'h0;
localparam MCONFIGPTR_VAL      = 32'h0;
localparam REDUCED_BYPASS      = 0;
localparam MULDIV_UNROLL       = 2;
localparam MUL_FAST            = 1;
localparam MUL_FASTER          = 1;
localparam MULH_FAST           = 1;
localparam FAST_BRANCHCMP      = 1;
localparam RESET_REGFILE       = 1;
localparam BRANCH_PREDICTOR    = 1;
localparam MTVEC_WMASK         = 32'hfffffffd;
