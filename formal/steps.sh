#!/bin/sh
# steps.sh <name> <seconds> <jobs> <defines>: starts in any state at all in which all claims of FLOW (or
# STEADY) hold, and looks, for each claim on its own, for a step that breaks it. If there is none, then
# they hold for all time (they hold at the start). A found one shows an impossible state that the
# claims do not exclude yet.
n=$1; t=$2; jobs=$3; shift 3; cd /b/f
sh /p/formal/make.sh $n -DSTEP $* 2>&1 | grep -v "^aig"
python3 -I /p/formal/strip.py ${n}_show.aig $n.aig; rm -f ${n}_*.cex
yosys-abc -c "read_aiger $n.aig; fold; strash; dc2; print_stats; write_aiger ${n}_red.aig" | grep "i/o"
last=$(($(head -1 $n.aig | cut -d' ' -f7)-1))
seq 0 $last | xargs -P $jobs -I{} sh -c "python3 -I /p/formal/pick.py ${n}_red.aig ${n}_{}.aig {}; timeout $((t+15)) yosys-abc -c 'read_aiger ${n}_{}.aig; scleanup; strash; dc2; bmc3 -F 2 -T $t; write_cex -a ${n}_{}.cex' > ${n}_{}.bmc 2>&1; echo \"claim {}: \$(grep -E 'asserted|No output' ${n}_{}.bmc | cut -c1-110)\""
for k in $(seq 0 $last); do [ -s ${n}_$k.cex ] && { python3 -I /p/formal/show.py ${n}_show.aig ${n}_show.map ${n}_show.map ${n}_$k.cex; exit 1; }; done; exit 0
