#!/bin/sh
# check.sh: everything once, from the chip's published circuit to the finished theorems.
# About a quarter of an hour on ten processors. Needs Docker, and what docker/setup.sh gets once.
cd "$(dirname "$0")"; umask 0; mkdir -p build
wrong=0; bad() { echo "WRONG: $1"; wrong=1; }
date +%T
half=$(($(docker info --format "{{.NCPU}}") / 2)); [ $half -gt 5 ] && half=5     # processors for each of two parts

# The proof about the circuit takes longest. It goes on while the programs run on the simulated chip.
sh check/table.sh > build/table.txt 2>&1 & table=$!
CPUS=1 MEM=2g sh run.sh sh /p/check/crossing/crossing.sh > build/crossing.txt 2>&1 & crossing=$!
CPUS=$half MEM=7g sh run.sh sh /p/formal/prep.sh > build/prep.txt 2>&1 || bad "preparing the circuit"
CPUS=$half MEM=7g sh run.sh sh /p/formal/all.sh > build/rule.txt 2>&1 & rule=$!
wait $table
CPUS=$half MEM=5g sh run.sh sh /p/programs/all.sh > build/programs.txt 2>&1 || bad "building or running the programs"
CPUS=$half MEM=5g sh run.sh sh /p/check/meaning.sh > build/meaning.txt 2>&1 & meaning=$!

echo "1. The timing rule, proved from the circuit"
wait $rule; cat build/rule.txt
[ "$(grep -c 'proved in' build/rule.txt)" = 8 ] && [ "$(grep -c 'refuted, as it must be' build/rule.txt)" = 7 ] || bad "the rule"

echo; echo "2. The instructions: the description used for the circuit against the ones used in Lean and AnTT"
cat build/table.txt; grep -q "agree on every instruction" build/table.txt || bad "the instructions"

echo; echo "3. The programs on the simulated chip (the same circuit), against the rule"
cat build/programs.txt; wait $crossing; cat build/crossing.txt
grep -q ": 20 to 23 cycles for each" build/crossing.txt || bad "how long the sensor makes it wait"
sh lean.sh sh -c 'lake build > /b/lean.txt 2>&1 || { tail -20 /b/lean.txt; exit 1; }
  for t in divide monitor-O0 monitor-O2 monitor-Os rare/monitor-O2 rare/monitor-Os guard-0 guard-3-26 guard-8-64; do ( echo "$t: $(.lake/build/bin/ontime compare /b/$t.txt)" ) & done; wait' > build/compare.txt; sort build/compare.txt
[ "$(grep -c 'none later' build/compare.txt)" = 9 ] || bad "the rule against the runs"
AT_ONCE=$half MEM=3g sh functions/check.sh > build/functions.txt 2>&1 & functions=$!     # it goes on during the next parts

echo; echo "4. The slowest way through each program, and the theorems in Lean"
sh lean.sh sh -c 'rm -rf Proofs; mkdir -p Proofs; O=.lake/build/bin/ontime
  step() { e=0x$(grep "<step>:" /b/$1.dis | cut -c1-8); echo "$1: $($O prove /b/$1.bin 0x20080000 $e $2 ret $3 $4 | head -1)"; }
  guard() { echo "guard: $($O react /b/guard-O2.bin 0x20080000 0x20080000 $1 0x400a0004 0xd0000010 $2 $3 devices 8 0x400a0000 64 | grep -E "ACCEPTED|REFUSED|NO ANSWER|does not")"; }
  step monitor-O2 66 MonitorO2 Proofs/MonitorO2.lean; step monitor-Os 75 MonitorOs Proofs/MonitorOs.lean; step monitor-O0 207 MonitorO0 Proofs/MonitorO0.lean
  guard 439 Guard Proofs/Guard.lean; guard 438
  step rare/monitor-O2 80; step rare/monitor-Os 80
  step monitor-O2 66 MonitorO2 Proofs/MonitorO2.antt > /dev/null; step monitor-Os 75 MonitorOs Proofs/MonitorOs.antt > /dev/null
  step monitor-O0 207 MonitorO0 Proofs/MonitorO0.antt > /dev/null; guard 439 Guard Proofs/Guard.antt > /dev/null
  for n in MonitorO0.on_time MonitorO2.on_time MonitorOs.on_time Guard.in_time; do f=${n%.*}; echo "#print axioms Ontime.$n" >> Proofs/$f.lean
    ( lake env lean -Dlinter.all=false Proofs/$f.lean > /b/theorem-$f.txt 2>&1 && echo "Lean accepts $n. $(tr "\n" " " < /b/theorem-$f.txt)" || echo "Lean REJECTS $n" ) & done; wait' > build/theorems.txt; cat build/theorems.txt
[ "$(grep -c ACCEPTED build/theorems.txt)" = 4 ] && [ "$(grep -c 'REFUSED' build/theorems.txt)" = 3 ] && [ "$(grep -c 'Lean accepts' build/theorems.txt)" = 4 ] \
  && [ "$(grep -c 'propext, Classical.choice, Quot.sound\]' build/theorems.txt)" = 4 ] || bad "the theorems in Lean"

echo; echo "5. What the instructions compute: the definitions in AnTT against the simulated chip"
wait $meaning; cat build/meaning.txt
[ "$(grep -c 'the same in' build/meaning.txt)" = 3 ] && grep -q ' 0 not noticed$' build/meaning.txt || bad "what the instructions compute"
sh lean.sh sh -c 'for t in $(seq 1 100); do .lake/build/bin/ontime compare /b/random/$t.txt; done' > build/random-rule.txt
echo "The timing rule in the random programs: $(awk '/none later/ { k++; n += $1 } END { print n " instructions in " k " programs, none later than allowed" }' build/random-rule.txt)"
[ "$(grep -c 'none later' build/random-rule.txt)" = 100 ] || bad "the rule in the random programs"

echo; echo "6. The theorems in AnTT, the proof language of Rattle; what the controller does only here"
sh check/antt.sh || bad "the theorems in AnTT"

echo; echo "7. The functions: their limits are found again, compared with calls on the simulated chip, and proved in AnTT"
wait $functions || bad "the functions"; cat build/functions.txt

echo; echo "8. The page: it runs the same machine code, and does what the simulated chip does"
CPUS=1 sh run.sh sh -c 'python3 -I /p/page/program.py guard-O2.bin wrong page.js > /dev/null && cmp page.js /p/page/program.js' && echo "its program is the one that was proved, and the five with a mistake" || bad "the page's program"
if command -v node > /dev/null; then node page/compare.mjs build/random/guard.bus build/random/guard.trace || bad "the page"; else echo "not compared: that needs node"; fi

echo; echo "9. The tool as a visitor uses it: the first example in README.md"
sh find.sh functions/small.c 'crc16: buffer(a0, a1); a1 <= 200' > build/visitor.txt 2>&1; cat build/visitor.txt
sed -n '/^    \$ sh find.sh /,/^    AnTT accepts/p' README.md | sed '1d; s/^    //' | cmp - build/visitor.txt || bad "the first example"

echo; date +%T; [ $wrong = 0 ] && echo "All of it holds." || { echo "NOT all of it holds."; exit 1; }
