#!/usr/bin/env python3
"""replay.py <proof.aig> <cex>: runs a counterexample through the problem file itself and
prints, per cycle, which claims fail and which assumptions are broken."""
import sys
b = open(sys.argv[1], 'rb').read()
e = b.index(b'\n'); h = [int(x) for x in b[4:e].split()] + [0] * 4
M, I, L, O, A, B, C = h[:7]
pos = e + 1
def line():
    global pos
    q = b.index(b'\n', pos); s = b[pos:q]; pos = q + 1
    return s
lat = [[int(x) for x in line().split()] for _ in range(L)]
out = [int(line()) for _ in range(O)]; bad = [int(line()) for _ in range(B)]; con = [int(line()) for _ in range(C)]
def num():
    global pos
    x = s = 0
    while True:
        c = b[pos]; pos += 1
        x |= (c & 0x7f) << s
        if not c & 0x80: return x
        s += 7
ands = []
for i in range(A):
    l = 2 * (I + L + i + 1); r0 = l - num(); ands.append((r0, r0 - num()))
bits = ''.join(c for l in open(sys.argv[2]) if set(l.strip()) <= set('01x') for c in l.strip())
fr = len(bits) // I; bits = bits[-fr * I:]
print('inputs', I, 'state bits', L, 'claims', B, 'assumptions', C, 'cycles', fr, 'start values other than 0:', sum(1 for l in lat if len(l) > 1 and l[1] != 0))
st = [l[1] if len(l) > 1 and l[1] < 2 else 0 for l in lat]
for f in range(fr):
    v = [0] * (I + L + 1 + A)
    for i in range(I): v[i + 1] = bits[f * I + i] == '1'
    for i in range(L): v[I + 1 + i] = st[i]
    g = lambda l: int(v[l >> 1]) ^ (l & 1)
    for i, (x, y) in enumerate(ands): v[I + L + 1 + i] = g(x) & g(y)
    print(f, 'claims failing', [i for i, o in enumerate(bad) if g(o)], 'assumptions broken', [i for i, o in enumerate(con) if not g(o)])
    st = [g(l[0]) for l in lat]
