#!/usr/bin/env python3
"""worst.py <entry> <trace>: over all calls in a run on the simulated chip, how many cycles passed from
the end of the jump to <entry> to the end of the return (the first `ret` that is carried out)."""
import sys, collections
entry = int(sys.argv[1], 16)
seen = collections.Counter(); start = None; before = None; ways = {}
for l in open(sys.argv[2]):
    w = l.split(); cyc, pc, code = int(w[0]), int(w[1], 16), int(w[2], 16)
    if pc == entry and start is None: start, path = before, []
    if start is not None:
        path.append(pc)
        if code & 0xffff == 0x8082 or code == 0x8067:
            seen[cyc - start] += 1; ways.setdefault(cyc - start, len(path)); start = None
    before = cyc
n = sum(seen.values())
print('%d calls, %d to %d cycles; the slowest happened %d times (%d instructions)'
      % (n, min(seen), max(seen), seen[max(seen)], ways[max(seen)]))
