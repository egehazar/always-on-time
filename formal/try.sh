#!/bin/sh
# try.sh <name> <seconds> [defines]: builds the variant, searches for a violation, prints it if there is one.
n=$1; t=$2; shift 2
sh /p/formal/make.sh $n $* > /b/f/$n.made 2>&1 || { cat /b/f/$n.made;  exit 1; }
cd /b/f
# Merging equivalent logic makes the search many times faster; the inputs stay the same.
yosys-abc -c "read_aiger $n.aig; fold; strash; scorr -k 1; dc2; scorr -k 1; dc2; print_stats; write_aiger ${n}_red.aig" > ${n}_red.txt
rm -f $n.cex
yosys-abc -c "read_aiger ${n}_red.aig; bmc3 -T $t -v; write_cex -a $n.cex" > $n.bmc
grep -E "asserted|No output" $n.bmc || tail -5 $n.bmc | head -3
if [ -s $n.cex ]; then python3 -I /p/formal/show.py ${n}_show.aig ${n}_show.map $n.map $n.cex; fi
