#!/bin/sh
# build.sh <name> <opt> [more gcc flags]: C to image and listing, for the RP2350's processor.
set -e
n=$1; o=$2; shift 2
A="-march=rv32imac_zicsr_zifencei_zba_zbb_zbkb_zbs_zcb -mabi=ilp32"
riscv64-unknown-elf-gcc $A $o "$@" -ffreestanding -nostdlib -nostartfiles -fno-builtin -Wall \
  -T /p/programs/link.ld -Wl,--no-warn-rwx-segments /p/programs/start.S /p/programs/$n.c -lgcc -o /b/$n$o.elf
riscv64-unknown-elf-objcopy -O binary -j .text -j .data /b/$n$o.elf /b/$n$o.bin
riscv64-unknown-elf-objdump -d -M no-aliases /b/$n$o.elf > /b/$n$o.dis
