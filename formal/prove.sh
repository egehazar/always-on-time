#!/bin/sh
# prove.sh <name> <seconds> <defines>: builds the variant and tries to prove it for all time.
n=$1; t=$2; shift 2
sh /p/formal/make.sh $n $* > /b/f/$n.made 2>&1 || { cat /b/f/$n.made; exit 1; }
cd /b/f
yosys-abc -c "read_aiger $n.aig; fold; strash; scorr -k 1; dc2; scorr -k 1; dc2; scorr -k 2; print_stats; write_aiger ${n}_red.aig" > ${n}_red.txt
echo "$n: $(grep 'lat =' ${n}_red.txt | tail -1 | sed 's/.*lat/state bits/')"
rm -f $n.cex $n.pdr
# Nothing left but claims that are the constant "never violated": the simplifier has settled it.
if head -1 ${n}_red.aig | awk '{exit !($4 == 0 && $6 == 0)}' && ! sed -n "2,$(($(head -1 ${n}_red.aig | cut -d' ' -f5)+1))p" ${n}_red.aig | grep -qv '^0$'
then echo "Property proved by the simplifier. $(grep -o 'Time = *[0-9.]*' ${n}_red.txt | tail -1)"; exit 0; fi
timeout $((t+20)) yosys-abc -c "read_aiger ${n}_red.aig; pdr -T $t -v; print_status; write_cex -a $n.cex" > $n.pdr 2>&1
grep -E "proved|asserted|undecided|Verification|Invariant" $n.pdr | tail -4
if [ -s $n.cex ]; then python3 -I /p/formal/show.py ${n}_show.aig ${n}_show.map $n.map $n.cex; fi
