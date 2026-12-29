#!/bin/sh
# What the instructions compute: the definitions in antt/src/Instr.antt and Meaning.antt, just as they
# stand there, against the simulated chip. First 100 programs of random instructions of every kind, and
# our own programs from their first instruction on; then every slightly wrong version of the definitions
# that check/meaning/follow.py can think of, which it has to notice. Runs in the container ontime-chip.
set -e
cd /b; rm -rf random; mkdir -p random/wrong; cd random
F="python3 -I /p/check/meaning/follow.py"; A="/p/antt/src/Instr.antt /p/antt/src/Meaning.antt"; export F A
seq 1 100 | xargs -P 8 -I{} sh -c 'python3 -I /p/check/meaning/random_program.py {} 20 {}.bin $A && /b/chip {}.bin 3000000 {}.txt {} 3 {}.bus || echo "program {} failed"'
/b/chip /b/guard-O2.bin 4300000 guard.trace 7 8:64 guard.bus > guard.out &
for o in O0 O2 Os; do /b/chip /b/monitor-$o.bin 60000 - 5 0 monitor-$o.bus 2> /dev/null || true & done; wait
for i in 0 1 2 3 4; do $F $A $(seq -f %g.bus $((20 * i + 1)) $((20 * i + 20))) > r$i.txt & done
$F $A guard.bus > guard.txt &     # this one takes longest
$F $A monitor-O0.bus monitor-O2.bus monitor-Os.bus > monitors.txt & wait
awk '/^the same in/ { n += $4; m += $7 } /DIFFERENT/ { print; bad = 1 } END { if (!bad) print "random programs: the same in " n " instructions, " m " numbers compared on the bus" }' r?.txt
tail -n 1 r0.txt; echo "monitors: $(head -1 monitors.txt)"; echo "the whole controller: $(cat guard.txt)"
n=$($F --change -1 $A)
seq 0 $((n - 1)) | xargs -P 10 -I{} sh -c '$F --change {} $A monitor-Os.bus $(seq -f %g.bus 1 30) > wrong/{}.txt 2>&1 || true'
cat wrong/*.txt > wrong.txt
echo "$n slightly wrong versions of the definitions: $(grep -c "^DIFFERENT" wrong.txt) noticed, $(grep -c "^not a change" wrong.txt) say the same of every instruction, $(grep -vc "^DIFFERENT\|^not a change" wrong.txt) not noticed"
grep -v "^DIFFERENT\|^not a change" wrong.txt | head -5 || true
