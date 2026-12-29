/* Code in SRAM4 to 7 and numbers in SRAM0 to 3: so neither ever has to wait for the other. */
ENTRY(_start)
MEMORY { CODE (rwx) : ORIGIN = 0x20040000, LENGTH = 192K
         DATA (rw)  : ORIGIN = 0x20000000, LENGTH = 256K }
SECTIONS { .text : { *(.start) *(.text .text.*) } > CODE
           .rodata : { *(.rodata .rodata.* .srodata .srodata.*) } > DATA
           .data : { *(.data .data.* .sdata .sdata.*) *(.bss .bss.* .sbss .sbss.* COMMON) } > DATA }
