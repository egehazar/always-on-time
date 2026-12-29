#!/usr/bin/env python3
"""strip.py <in.aig> <out.aig>: drops the readable outputs of a proof problem and keeps its claims and
assumptions, so that a counterexample found for the second file fits the first one bit by bit."""
import sys
b = open(sys.argv[1], 'rb').read()
e = b.index(b'\n'); h = [int(x) for x in b[4:e].split()]
M, I, L, O, A = h[:5]; B, C = (h[5:7] + [0, 0])[:2]
pos = e + 1; lines = []
for _ in range(L + O + B + C):
    q = b.index(b'\n', pos); lines.append(b[pos:q + 1]); pos = q + 1
open(sys.argv[2], 'wb').write(b'aig %d %d %d 0 %d %d %d\n' % (M, I, L, A, B, C) + b''.join(lines[:L] + lines[L + O:]) + b[pos:])
