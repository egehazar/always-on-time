#!/usr/bin/env python3
"""show.py <show.aig> <show.map> <proof.map> <cex>: prints a counterexample cycle by cycle.
With <show.map> twice, the counterexample was found for the same problem (see strip.py).

The counterexample holds one bit per input of the proof problem and cycle; the same
inputs are looked up by name in the second problem, which has the readable outputs."""
import subprocess, sys, tempfile, os

def read_map(p):
    ins, outs, inits = {}, {}, {}
    for l in open(p):
        w = l.split()
        if not w: continue
        if w[0] == 'input': ins[int(w[1])] = (w[3], int(w[2]))
        elif w[0] == 'output': outs.setdefault(int(w[1]), []).append((w[3], int(w[2])))
        elif w[0] == 'init': inits[int(w[1])] = (w[3], int(w[2]))
    return ins, outs, inits

def read_aig(p):
    b = open(p, 'rb').read()
    e = b.index(b'\n'); h = [int(x) for x in b[4:e].split()]
    M, I, L, O, A = h[:5]; B = h[5] if len(h) > 5 else 0; C = h[6] if len(h) > 6 else 0
    pos = e + 1
    def line():
        nonlocal pos
        q = b.index(b'\n', pos); s = b[pos:q]; pos = q + 1
        return s
    latches = [[int(x) for x in line().split()] for _ in range(L)]
    outs = [int(line()) for _ in range(O)]
    bads = [int(line()) for _ in range(B)]
    for _ in range(C): line()
    def num():
        nonlocal pos
        x = s = 0
        while True:
            c = b[pos]; pos += 1
            x |= (c & 0x7f) << s
            if not c & 0x80: return x
            s += 7
    ands = []
    for i in range(A):
        lhs = 2 * (I + L + i + 1)
        r0 = lhs - num(); r1 = r0 - num()
        assert 0 <= r1 <= r0 < lhs
        ands.append((r0, r1))
    assert pos <= len(b)
    return I, L, latches, outs, bads, ands

show_aig, show_map, proof_map, cex = sys.argv[1:5]
I, L, latches, outs, bads, ands = read_aig(show_aig)
ins, onames, inits = read_map(show_map)
pins, _, pinits = read_map(proof_map)

# The file is the plain 0/1 text that ABC writes with write_cex -a: first the start values of
# all state bits, then the input bits of each cycle. Inputs without a name (start values of
# flip-flops, which the reset overwrites) are left at 0.
h = [int(x) for x in open(proof_map.replace('.map', '.aig'), 'rb').readline().split()[1:]]
nI, nL = h[1], h[2]
bits = ''.join(c for l in open(cex) if set(l.strip()) <= set('01x') for c in l.strip())
if (len(bits) - nL) % nI: bits = bits[-((len(bits) // nI) * nI):]
else: bits = bits[nL:]
frames = len(bits) // nI
frames_values = [{pins[i]: int(bits[f * nI + i] == '1') for i in pins} for f in range(frames)]

state = [0] * L
rows = []
for f in range(frames):
    v = [0] * (I + L + len(ands) + 1)
    d = frames_values[f]
    for i in range(I):
        v[i + 1] = int(bits[f * nI + i] == '1') if show_map == proof_map else d.get(ins.get(i), 0)
    for i in range(L): v[I + 1 + i] = state[i]
    g = lambda l: v[l >> 1] ^ (l & 1)
    base = I + L + 1
    for i, (a, c) in enumerate(ands):
        v[base + i] = g(a) & g(c)
    row = {}
    for i, o in enumerate(outs):
        for n, k in onames.get(i, []):
            row[n] = row.get(n, 0) | (g(o) << k)
    row['i_hrdata'] = sum(d.get(('i_hrdata', k), 0) << k for k in range(32))
    rows.append(row)
    state = [g(l[0]) for l in latches]

OBJ = 'riscv64-unknown-elf-objdump'
def dis(codes):
    with tempfile.TemporaryDirectory() as t:
        out = {}
        for c in sorted(set(codes)):
            w = c & 3 == 3
            p = os.path.join(t, 'x'); open(p, 'wb').write(c.to_bytes(4, 'little') if w else (c & 0xffff).to_bytes(2, 'little'))
            r = subprocess.run([OBJ, '-b', 'binary', '-m', 'riscv:rv32', '-M', 'no-aliases', '-D', p], capture_output=True, text=True).stdout.strip().splitlines()
            out[c] = ' '.join(r[-1].split('\t')[2:]) if r else '?'
        return out
D = dis([r['s_code'] for r in rows if r['s_here']])
print('cyc  pc       size instruction                     done jump pred trap excl | on age cost credit divw | level fetch     returned  btb')
for f, r in enumerate(rows):
    c = r['s_code']; w = c & 3 == 3
    print('%3d  %08x %s %-32s %3d %4d   %d%d %4d %4d | %d %3d %3d %4d %5s | %d     %s %08x  %s' % (
        f, r['s_pc'], ('32' if w else '16') if r['s_here'] else '--', D.get(c, '') if r['s_here'] else '(waiting for code)', r['s_done'], r['s_jumps'],
        r['s_predicted'] >> 1, r['s_predicted'] & 1, r['s_trap'], r['s_excluded'], r['s_on'], r['s_age'], r['s_cost'], r['s_credit'],
        'WRONG' if r['s_wrong'] else 'claim ' + ','.join(str(k) for k in range(16) if r.get('s_claims', 0) >> k & 1) if r.get('s_claims', 0) else '', r['s_level'], '%08x' % r['s_fetch'] if r['s_fetching'] else '-' * 8, r['i_hrdata'],
        '%08x%s->%08x' % (r['s_btb_src'], 'w' if r['s_btb_wide'] else ' ', r['s_btb_target']) if r['s_btb'] else ''))
    x = [(n[2:], v) for n, v in sorted(r.items()) if n.startswith('x_')]
    if x: print('     ' + ' '.join('%s=%x' % (n, v) for n, v in x))
