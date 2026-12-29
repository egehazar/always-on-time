#!/usr/bin/env python3
"""pick.py <in.aig> <out.aig> <k>: keeps only claim number k of a problem whose assumptions are already
folded into its claims."""
import sys
b = open(sys.argv[1], 'rb').read(); k = int(sys.argv[3])
e = b.index(b'\n'); M, I, L, O, A = [int(x) for x in b[4:e].split()][:5]
pos = e + 1; lines = []
for _ in range(L + O):
    q = b.index(b'\n', pos); lines.append(b[pos:q + 1]); pos = q + 1
open(sys.argv[2], 'wb').write(b'aig %d %d %d 1 %d\n' % (M, I, L, A) + b''.join(lines[:L]) + lines[L + k] + b[pos:])
