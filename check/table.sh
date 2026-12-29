#!/bin/sh
# Compares the three descriptions of the instructions, formal/cost.vh (used in the proof about the
# circuit), lean/Ontime/Instr.lean and antt/src/Instr.antt (used in the theorems about programs), on
# every instruction there is: all 2^30 with 32 bits and all 3 * 2^14 with 16 bits.
cd "$(dirname "$0")/.."; umask 0; mkdir -p build/table; rm -f build/table/*.txt
CPUS=1 MEM=2g sh run.sh sh -c 'python3 -I /p/check/table/cpp.py /p/antt/src/Instr.antt > /b/table/instr.h || exit 1
  rm -rf /tmp/t; verilator --cc --exe --build -O3 --top-module table_v -Wno-fatal -Wno-lint -CFLAGS "-O2" \
  -I/p/formal -Mdir /tmp/t /p/check/table/table.v /p/check/table/table.cpp > /b/table/build.log 2>&1; cp /tmp/t/Vtable_v /b/table/verilog' || exit 1
sh lean.sh lake build ontime > build/table/lean.log 2>&1 || exit 1
( CPUS=2 MEM=2g sh run.sh sh -c 'seq 0 63 | xargs -P 2 -I{} sh -c "/b/table/verilog {} > /b/table/v-{}.txt"' ) & a=$!
( CPUS=3 MEM=2g sh lean.sh sh -c 'seq 0 63 | xargs -P 3 -I{} sh -c ".lake/build/bin/ontime table {} > /b/table/l-{}.txt"' ) & b=$!
wait $a; wait $b
cat build/table/v-*.txt | sort > build/table/verilog.txt; cat build/table/l-*.txt | sort > build/table/lean.txt
n=$(wc -l < build/table/verilog.txt)
if [ "$n" = 49408 ] && cmp -s build/table/verilog.txt build/table/lean.txt; then echo "the three agree on every instruction ($n lines)"
else echo "THEY DIFFER"; diff build/table/verilog.txt build/table/lean.txt | head -10; exit 1; fi
