#!/bin/bash
# Times every division of programs/divide.S on the simulated chip.
cd /b
riscv64-unknown-elf-gcc -march=rv32imac_zicsr -mabi=ilp32 -nostdlib -Wl,-Ttext=0x20080000 /p/programs/divide.S -o divide.elf
riscv64-unknown-elf-objcopy -O binary divide.elf divide.bin
./chip divide.bin 2000 divide.txt
riscv64-unknown-elf-objdump -d divide.elf | awk -F'\t' '/^20/{split($1,a,":"); n[a[1]]=$3" "$4} END{while((getline l < "divide.txt")>0){split(l,w," "); c=w[1]-p; p=w[1]; if(n[w[2]] ~ /^(div|rem|mul)/) print c" cycles  "n[w[2]]}}'
