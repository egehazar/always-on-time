/* Where things are in a normal program for the Pico 2, in short. */
MEMORY {
	FLASH (rx) : ORIGIN = 0x10000000, LENGTH = 4096k
	RAM (rwx) : ORIGIN = 0x20000000, LENGTH = 512k
	SCRATCH_X (rwx) : ORIGIN = 0x20080000, LENGTH = 4k
}
ENTRY(main)
SECTIONS {
	.text : { *(.text*) *(.rodata*) } > FLASH
	.data : { *(.data*) *(.sdata*) } > RAM AT > FLASH
	.bss (NOLOAD) : { *(.bss*) *(.sbss*) *(COMMON) } > RAM
	.scratch_x : { *(.scratch_x.*) } > SCRATCH_X AT > FLASH
}
