#!/bin/sh
# Builds the programs and runs them on the simulated chip. A run is a list of finished
# instructions with their clock cycles; worst.py picks the fastest and the slowest call.
# guard.c is a whole program with a motor around it: there the simulator says itself how long the
# slowest reaction took.
set -e
sh /p/sim/build.sh > /dev/null; cd /b; mkdir -p rare
for o in O2 Os; do sh /p/programs/build.sh monitor -$o -DROUNDS=5000 -DRARE; mv monitor-$o.* rare/; done
for o in O0 O2 Os; do sh /p/programs/build.sh monitor -$o -DROUNDS=20000; done
sh /p/programs/build.sh guard -O2
riscv64-unknown-elf-gcc -march=rv32imac_zicsr -mabi=ilp32 -nostdlib -Wl,-Ttext=0x20080000 /p/programs/divide.S -o divide.elf
riscv64-unknown-elf-objcopy -O binary divide.elf divide.bin
./chip divide.bin 2000 divide.txt > /dev/null
for p in monitor-O0 monitor-O2 monitor-Os rare/monitor-O2 rare/monitor-Os; do
	( ./chip $p.bin 6000000 $p.txt > $p.out; e=$(grep "<step>:" $p.dis | cut -c1-8)
	  echo "$p: $(python3 -I /p/check/worst.py $e $p.txt)" ) & done; wait
for w in 0:0 3:26 8:64; do
	( n=guard-$(echo ${w#0:} | tr : -); ./chip guard-O2.bin 4000000 $n.txt 3 $w > $n.out
	  echo "guard, the sensor makes it wait up to ${w#*:} cycles, another device up to ${w%:*}: $(cat $n.out)" ) & done; wait
