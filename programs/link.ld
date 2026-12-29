/* Code in SRAM8 and data in SRAM9, constants too: two banks that only this core uses, so its two
   ports (one fetches code, one loads and stores) never meet. RP2350 datasheet 2.1.1 and 2.2.3. */
ENTRY(_start)
MEMORY {
  CODE (rwx) : ORIGIN = 0x20080000, LENGTH = 4K
  DATA (rw)  : ORIGIN = 0x20081000, LENGTH = 4K
}
SECTIONS {
  .text   : { KEEP(*(.text.start)) *(.text .text.*) } > CODE
  .data   : { *(.rodata .rodata.* .srodata .srodata.*) *(.data .data.* .sdata .sdata.*) } > DATA
  .bss (NOLOAD) : { *(.bss .bss.* .sbss .sbss.* COMMON) } > DATA
  _stack_top = 0x20082000;
}
