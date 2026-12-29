#!/bin/sh
# flow.sh <seconds>: FLOW, all claims together: search for a violation and proof at the same time.
t=$1; cd /b/f
sh /p/formal/make.sh flow -DCUT -DFLOW 2>&1 | tail -5
yosys-abc -c "read_aiger flow.aig; fold; strash; scorr -k 1; dc2; print_stats; write_aiger flow_red.aig" | grep "i/o"
rm -f flow.cex
(timeout $((t+10)) yosys-abc -c "read_aiger flow_red.aig; bmc3 -T $t -v; write_cex -a flow.cex" > flow.bmc; grep -E "asserted|No output" flow.bmc) &
(timeout $((t+10)) yosys-abc -c "read_aiger flow_red.aig; orpos; pdr -T $t -v; print_status" > flow.pdr; grep -E "proved|asserted|undecided|Verification|Invariant" flow.pdr; tail -2 flow.pdr | cut -c1-150) &
wait
[ -s flow.cex ] && python3 -I /p/formal/show.py flow_show.aig flow_show.map flow.map flow.cex | cut -c1-170
