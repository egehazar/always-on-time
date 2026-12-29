#!/bin/sh
# make.sh <name> [defines]: chip.il + rule.v -> /b/f/<name>.aig (to prove) and <name>_show.aig (to read)
set -e
n=$1; shift
cd /b/f
chip=chip; case " $* " in *" -DCUT "*) chip=chip_cut;; *" -DABS "*) chip=chip_abs;; *" -DSTEADY "*) chip=chip_reg;; esac
one() { # <name> <defines...>
m=$1; shift
free=; case " $* " in *" -DSTEP "*) free="setattr -unset init w:* w:first w:zero %u %d";; esac
cat > $m.ys <<Y
read_rtlil $chip.il
read_verilog -formal $* -I/p/chip/hdl -I/p/formal /p/formal/rule.v
hierarchy -check -top rule
cd rule
proc
$free
chformal -lower
opt
techmap
opt
dffunmap
simplemap
aigmap
opt_clean
cd ..
flatten
setundef -undriven -anyseq
opt_clean
write_aiger -zinit -no-startoffset -map $m.map $m.aig
Y
yosys -q -l $m.log $m.ys > $m.out 2>&1 || { tail -5 $m.out; exit 1; }
# A signal that is not wired up would be free, and nobody would notice.
if grep "implicitly declared" $m.log; then exit 1; fi
head -c 80 $m.aig | head -1
}
case " $* " in *" -DSTEP "*) one ${n}_show -DSHOW $*; exit;; esac
one $n $* & a=$!
one ${n}_show -DSHOW $* & b=$!
wait $a || exit 1; wait $b
