#!/bin/sh
# all.sh: every part of the proof about the chip, and the checks that have to fail.
# Needs prep.sh to have run. About eight minutes on five processors. (The numbers of seconds below are only
# there so that nothing runs forever.)
cd /b/f; rm -f sum_*.txt
say() { printf '%-9s %-62s %s\n' "$1" "$2" "$3"; }
now() { date +%s; }

part() { # <name> <text> <defines>: for all time, by ABC's pdr, which also checks the invariant that it found
	n=$1; x=$2; shift 2; l=$(echo $n | tr A-Z a-z); s=$(now)
	sh /p/formal/prove.sh $l 6000 $* > $l.txt 2>&1
	if grep -q "Property proved by the simplifier" $l.txt ||
	   { grep -q "Property proved" $l.txt && grep -q "Verification of invariant.*successful" $l.txt; }
	then say $n "$x" "proved in $(($(now)-s)) s"; else say $n "$x" "NOT PROVED"; fi; }
quiet() { # the simplifier alone settles it: afterwards each claim is the constant "never violated"
	s=$(now); sh /p/formal/make.sh quiet -DQUIET > quiet.made 2>&1
	yosys-abc -c "read_aiger quiet.aig; fold; strash; scorr -k 1; write_aiger quiet_red.aig" > quiet.txt
	if [ "$(head -1 quiet_red.aig | cut -d' ' -f4-6)" = "0 4 0" ] && [ "$(sed -n 2,5p quiet_red.aig | tr -d '\n')" = 0000 ]
	then say QUIET "$1" "proved in $(($(now)-s)) s"; else say QUIET "$1" "NOT PROVED"; fi; }
steps() { # <name> <text> <claims> <defines>: induction by hand: the claims hold in the first cycles, and every
	# cycle hands them on to the next
	n=$1; x=$2; k=$3; shift 3; l=$(echo $n | tr A-Z a-z); s=$(now)
	sh /p/formal/make.sh $l $* > $l.made 2>&1
	yosys-abc -c "read_aiger $l.aig; fold; strash; bmc3 -F 4" > $l.txt
	sh /p/formal/steps.sh ${l}_step 3000 2 $* > ${l}_steps.txt 2>&1
	if grep -q "No output asserted in 4 frames" $l.txt && [ "$(grep -c 'No output asserted in 2 frames' ${l}_steps.txt)" = $k ]
	then say $n "$x" "proved in $(($(now)-s)) s"; else say $n "$x" "NOT PROVED"; fi; }
wrong() { # <name> <text> <defines>: must be refuted
	n=$1; x=$2; shift 2
	sh /p/formal/try.sh $n 1200 $* > $n.txt 2>&1
	if grep -q "was asserted" $n.txt; then say "$n" "$x" "refuted, as it must be"; else say "$n" "$x" "NOT REFUTED"; fi; }

date +%T
( quiet "debug logic quiet, and a trap is always announced" > sum_1.txt
  part READY "the fetch unit is in order, only a load or store holds any up" -DCUT -DFLOW -DREADY > sum_3.txt
  part IDLE "only a division waits for the divider" -DABS -DIDLE > sum_2.txt
  part DIVIDER "and never longer than its cost says" -DABS -DDIVIDER > sum_6.txt ) &
part OTHERS "all other waiting stays within the rest of the cost" -DABS -DOTHERS > sum_7.txt &
( part TOTAL "given these two: the timing rule" -DABS -DTOTAL > sum_8.txt
  steps STEADY "a jump that waits still finds the same address" 5 -DSTEADY > sum_4.txt
  wrong no-load "without the cost for using a loaded register at once" -DABS -DWHOLE -DNO_LOAD_USE > sum_a.txt
  wrong no-wait "without the cycles that a device makes it wait" -DABS -DWHOLE -DNO_WAIT > sum_g.txt ) &
( steps FLOW "what is in memory is carried out, in the program's order" 13 -DCUT -DFLOW > sum_5.txt
  wrong no-turn "without the cost after a jump" -DABS -DWHOLE -DNO_TURN > sum_b.txt
  wrong no-odd "without the cost for 32 bits at an odd halfword" -DABS -DWHOLE -DNO_ODD > sum_c.txt
  wrong manual "with the division times of the RP2350's manual" -DABS -DWHOLE -DMANUAL -DAT_ONCE > sum_d.txt
  wrong cantrap "that there are no traps at all" -DCAN_TRAP > sum_e.txt
  wrong cover "that the remembered branch is never met in a stretch" -DCUT -DFLOW -DCOVER > sum_f.txt ) &
wait
cat sum_*.txt; date +%T
