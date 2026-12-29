#!/bin/sh
# check.sh: everything about the functions in list.txt, once: compiles them, has the finder look for their limits and write the
# proofs, compares both with what is here, calls them on the simulated chip, has both checkers of AnTT check the proofs, and
# refuse wrong ones. check.sh update: puts the new proofs and the new table here. Needs get.sh once, and the simulated chip.
cd "$(dirname "$0")/.."; r=0; umask 0; mkdir -p build/functions; B=build/functions; n=${AT_ONCE:-4}
[ -f build/source/curl.txt ] || sh functions/get.sh || { echo "the programs could not be downloaded"; exit 1; }
CPUS=$n sh run.sh sh /p/functions/build.sh || { echo "the programs could not be compiled"; exit 1; }
rm -rf $B/src $B/wrong $B/cache
CPUS=$n sh run.sh python3 /p/functions/find_all.py "$n" > $B/found.txt 2>&1 || r=1
grep -E "NO ANSWER|TOO SLOW|NOT WRONG|Error" $B/found.txt; tail -1 $B/found.txt
if [ "$1" = update ]; then mkdir -p functions/src; rm -f functions/src/*.antt; cp $B/src/*.antt functions/src/; cp $B/table.md functions/table.md; fi
for f in $B/src/*.antt; do cmp -s "$f" "functions/src/${f##*/}" || { echo "functions/src/${f##*/} is not what the finder writes"; r=1; }; done
cmp -s $B/table.md functions/table.md || { echo "functions/table.md is not what comes out"; r=1; }
DIR=functions CACHE=functions/cache CPUS=$n sh antt.sh check src > $B/antt.txt 2>&1 || r=1
grep "with holes" $B/antt.txt | grep -qv " 0 rejected, 0 with holes" && r=1
echo "First checker: $(tail -1 $B/antt.txt | sed 's/.*together: //')"
all=$(for f in functions/src/*.antt; do m=${f##*/}; sed -n "s/^pub \([A-Za-z0-9_]*_on_time\) :.*/--show functions.${m%.antt}.\1/p" "$f"; done)
CACHE=functions/cache TOOL=antt-core CPUS=2 sh antt.sh --kernel proved -j 2 --allow-native-ext nat $all /b/functions/cache > $B/second.txt 2>&1 || r=1
good=$(echo "$all" | wc -l); no=$(grep -c "axioms: none" $B/second.txt)
echo "Second checker: $(tail -1 $B/second.txt), $no of $good theorems without axioms"; [ "$no" = "$good" ] || r=1
DIR=$B/wrong CACHE=functions/wrong/cache CPUS=$n sh antt.sh check src > $B/wrong.txt 2>&1 && { echo "the wrong proofs are ACCEPTED, and must not be"; r=1; }
good=$(grep -h "^pub [A-Za-z0-9_]*_on_time :" $B/wrong/src/*.antt | wc -l); no=$(grep -oE 'in `[A-Za-z0-9_]+_(solved|these)`' $B/wrong.txt | sort -u | wc -l)
echo "Wrong ones (one cycle less, or an instruction that takes longer): $no of $good refused"; [ "$no" = "$good" ] || r=1
exit $r
