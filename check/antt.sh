#!/bin/sh
# The theorems in AnTT: the files in antt/src are what the tool writes, both checkers of AnTT accept
# them, and slightly wrong versions are refused. Needs build/lean/Proofs/*.antt (see check.sh).
cd "$(dirname "$0")/.."; r=0; umask 0; mkdir -p build
files="MonitorO0 MonitorO2 MonitorOs Guard"
for f in $files; do cmp -s build/lean/Proofs/$f.antt antt/src/$f.antt || { echo "antt/src/$f.antt is not what the tool writes"; r=1; }; done
rm -rf build/antt-second build/wrong; mkdir -p build/antt-second build/wrong
CACHE=antt-second CPUS=2 sh antt.sh check src > build/antt.txt 2>&1 || r=1
if grep -q "with holes" build/antt.txt && grep "with holes" build/antt.txt | grep -qv " 0 rejected, 0 with holes"; then r=1; fi
echo "First checker: $(tail -1 build/antt.txt | sed 's/.*together: //')"
safe="off_in_time stays_off every_setting stores_only loads_only"
for n in MonitorO0.on_time MonitorO2.on_time MonitorOs.on_time Guard.in_time $(for t in $safe; do echo GuardSafe.$t; done) Possible.runs_exist; do
	( CACHE=antt-second TOOL=antt-core CPUS=1 MEM=3g sh antt.sh --kernel proved -j 2 --allow-native-ext nat --show ontime.$n "/b/antt-second" > build/second-$n.txt 2>&1
	  echo "Second checker, $n: $(tail -1 build/second-$n.txt), $(grep -o 'axioms: .*' build/second-$n.txt)" ) & done > build/second.txt; wait; sort build/second.txt
[ "$(grep -c 'passed, axioms: none' build/second.txt)" = 10 ] || r=1
# One cycle less; a sensor read less often than is so; a device slower than the numbers allow for; and
# one of the instructions that set the pin left out.
change() { cp -r antt "build/wrong/$1"; sed "$2" antt/src/Guard.antt > "build/wrong/$1/src/Guard.antt"; cmp -s antt/src/Guard.antt "build/wrong/$1/src/Guard.antt" && { echo "$1: nothing was changed"; r=1; }; }
change total 's/sensor pin 439$/sensor pin 438/'
change reads 's/(λ pc c. sensor pc) 280$/(λ pc c. sensor pc) 279/; s/sensor pin 439$/sensor pin 438/; s/_ 280 159 _ reads/_ 279 159 _ reads/'
change slower 's/^slow pc = (cond (eqb pc \(0x[0-9a-f]*\)) 64 /slow pc = (cond (eqb pc \1) 65 /'
change pin 's/^pin pc = eqb pc 0x[0-9a-f]* || /pin pc = /'
for t in total reads slower pin; do ( if DIR="build/wrong/$t" CACHE="wrong/cache-$t" CPUS=1 MEM=3g sh antt.sh check src > "build/wrong/$t.txt" 2>&1; then echo "$t: ACCEPTED, and it must not be"
	elif grep -q "src/Guard.antt: .* declaration(s) admitted, [1-9]" "build/wrong/$t.txt"; then echo "$t: refused, as it must be"; else echo "$t: something else went wrong"; fi ) & done > build/wrong.txt; wait; sort build/wrong.txt | tr '\n' ';'; echo
[ "$(grep -c 'refused, as it must be' build/wrong.txt)" = 4 ] || r=1
# The controller with one small mistake, in five versions: still on time, but not what the rules demand.
# And two claims that are a little too bold: that it trips one count earlier, and is off one cycle earlier.
for t in late deaf button order forgets counts cycles; do cp -r antt build/wrong/$t; chmod -R a+rwX build/wrong/$t; done     # a container writes there
CPUS=1 sh run.sh python3 -I /p/check/spoil.py guard-O2.bin wrong || r=1
sh lean.sh sh -c 'for t in late deaf button order forgets; do .lake/build/bin/ontime react /b/wrong/$t.bin 0x20080000 0x20080000 439 0x400a0004 0xd0000010 Guard /b/wrong/$t/src/Guard.antt devices 8 0x400a0000 64 > /dev/null; done'
sed 's/ 547 || / 548 || /' antt/src/Claim.antt > build/wrong/counts/src/Claim.antt; sed 's/t + 439/t + 438/' antt/src/Claim.antt > build/wrong/cycles/src/Claim.antt
for t in late deaf button order forgets counts cycles; do
	cmp -s antt/src/Guard.antt build/wrong/$t/src/Guard.antt && cmp -s antt/src/Claim.antt build/wrong/$t/src/Claim.antt && { echo "$t: nothing was changed"; r=1; }
	( DIR="build/wrong/$t" CACHE="wrong/cache-$t" CPUS=1 MEM=3g sh antt.sh check src > "build/wrong/$t.txt" 2>&1
	  case $t in counts|cycles) f=GuardSafe;; *) f=GuardRight;; esac
	  if ! grep -q "src/Guard.antt: .* declaration(s) admitted, 0 rejected, 0 with holes" "build/wrong/$t.txt"; then echo "$t: not even on time"
	  elif grep -q "src/$f.antt: .* declaration(s) admitted, [1-9]" "build/wrong/$t.txt"; then echo "$t: on time, but refused, as it must be"; else echo "$t: ACCEPTED, and it must not be"; fi ) & done > build/wrong-safe.txt; wait; sort build/wrong-safe.txt | tr '\n' ';'; echo
[ "$(grep -c 'on time, but refused, as it must be' build/wrong-safe.txt)" = 7 ] || r=1
exit $r
