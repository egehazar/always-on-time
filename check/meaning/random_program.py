"""random_program.py <seed> <rounds> <out.bin> <Instr.antt> <Meaning.antt>: a program of random
instructions, of every kind whose meaning is described, for the simulated chip. Each round begins with
random numbers in all registers (and some that are special: 0, 1, the largest, ...). What an instruction
has done is stored at once, so that it can be seen on the bus; and at the end of a round, all registers
are. Loads and stores go to the program's data memory or to a device; jumps and branches go forward and
backward over a few instructions, but never in a circle."""
import random, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translate

seed, rounds, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
R = random.Random(seed)
D = translate.load(sys.argv[4:6])
CODE, DATA, END, LIMIT = 0x20080000, 0x20081010, 0x20082000, 0x1000

def bits(v, hi, lo): return (v >> lo) & ((1 << (hi - lo + 1)) - 1)
def wide(w): return [w & 0xffff, w >> 16 & 0xffff]
def i_type(op, f3, rd, a, n): return wide((n & 0xfff) << 20 | a << 15 | f3 << 12 | rd << 7 | op)
def s_type(f3, a, b, n): return wide(bits(n, 11, 5) << 25 | b << 20 | a << 15 | f3 << 12 | bits(n, 4, 0) << 7 | 0x23)
def u_type(op, rd, n): return wide((n & 0xfffff) << 12 | rd << 7 | op)
def b_type(f3, a, b, n):
    return wide(bits(n, 12, 12) << 31 | bits(n, 10, 5) << 25 | b << 20 | a << 15 | f3 << 12 | bits(n, 4, 1) << 8 | bits(n, 11, 11) << 7 | 0x63)
def jal(rd, n):
    return wide(bits(n, 20, 20) << 31 | bits(n, 10, 1) << 21 | bits(n, 11, 11) << 20 | bits(n, 19, 12) << 12 | rd << 7 | 0x6f)
def c_jump(f3, n):      # c.jal 1, c.j 5
    return [f3 << 13 | bits(n, 11, 11) << 12 | bits(n, 4, 4) << 11 | bits(n, 9, 8) << 9 | bits(n, 10, 10) << 8
            | bits(n, 6, 6) << 7 | bits(n, 7, 7) << 6 | bits(n, 3, 1) << 3 | bits(n, 5, 5) << 2 | 1]
def c_branch(f3, a, n): # c.beqz 6, c.bnez 7; `a` is one of x8 to x15
    return [f3 << 13 | bits(n, 8, 8) << 12 | bits(n, 4, 3) << 10 | (a - 8) << 7 | bits(n, 7, 6) << 5 | bits(n, 2, 1) << 3
            | bits(n, 5, 5) << 2 | 1]
def set_to(rd, v):      # rd := v
    low = (v & 0xfff) - (0x1000 if v & 0x800 else 0)
    return u_type(0x37, rd, (v - low) >> 12) + i_type(0x13, 0, rd, rd, low)
def fresh(rd): return i_type(0x03, 2, rd, 0, -4 * R.randint(1, 16))         # a random number, from there
def show(rd): return s_type(2, 0, rd, -4 * R.randint(1, 16))     # to an address where anything may be stored

ANY = lambda: R.randint(0, 31)
SPECIAL = [0, 1, 2, 31, 32, 0x7fffffff, 0x80000000, 0x80000000, 0x80000000, 0x80000000, 0xffffffff, 0xfffffffe, 0x80, 0x7f, 0x8000, 0x7fff, 0xff, 0xffff]

# The instructions of 16 bits that only compute, by their kinds.
kinds = {}
for c in range(0x10000):
    if c % 4 != 3 and D["supported"](c):
        m = D["meaning"](0, c)
        stack = c % 4 == 1 and c >> 13 == 3 and c >> 7 & 31 == 2             # c.addi16sp looks like c.lui
        if m[0] == "compute":
            kinds.setdefault((c % 4, c >> 13, m[2][0], stack or c % 4 == 1 and c >> 13 == 4 and c >> 10 & 3), []).append(c)
kinds = list(kinds.values())
two, places, number = D["two_registers"], D["by_places"], D["with_number"]

def compute():
    """one instruction that only computes, and the register that it fills"""
    k = R.random()
    if k < 0.4:
        w = [R.choice(R.choice(kinds))]
    elif k < 0.47: w = u_type(R.choice([0x37, 0x17]), ANY(), R.getrandbits(20))
    else:
        rd, a, b = ANY(), ANY(), ANY()
        if R.random() < 0.05: b = a
        j = R.randrange(len(two) + len(places) + len(number) + 9)
        if j < len(two): key = two[j][0]; w = wide((key >> 4) << 25 | b << 20 | a << 15 | (key & 7) << 12 | rd << 7 | 0x33)
        elif j < len(two) + len(places):
            key = places[j - len(two)][0]; w = wide((key >> 4) << 25 | b << 20 | a << 15 | (key & 7) << 12 | rd << 7 | 0x13)
        elif j < len(two) + len(places) + len(number):
            w = i_type(0x13, number[j - len(two) - len(places)][0], rd, a, R.choice([R.getrandbits(12), R.choice([0, 1, 0x7ff, 0x800, 0xfff])]))
        else:                                                    # zext.h sext.b sext.h clz ctz cpop rev8 orc.b h3.bextmi
            w = [wide(0x04 << 25 | a << 15 | 4 << 12 | rd << 7 | 0x33), i_type(0x13, 1, rd, a, 0x604), i_type(0x13, 1, rd, a, 0x605),
                 i_type(0x13, 1, rd, a, 0x600), i_type(0x13, 1, rd, a, 0x601), i_type(0x13, 1, rd, a, 0x602), i_type(0x13, 5, rd, a, 0x698),
                 i_type(0x13, 5, rd, a, 0x287), i_type(0x0b, 4, rd, a, R.randrange(8) << 6 | b)][j - len(two) - len(places) - len(number)]
        c = w[0] | w[1] << 16
        if not D["supported"](c): return compute()               # `slt x0,x0,_` puts this chip to sleep
    m = D["meaning"](0, w[0] | (w[1] << 16 if len(w) > 1 else 0))
    assert m[0] == "compute", (hex(w[0]), m)
    return w, m[1]

def place(size):
    if R.random() < 0.25: return R.choice([0x40000000, 0x50000000]) + R.randrange(0, 0x1000, size)
    if R.random() < 0.6: return DATA + R.randrange(0, 0x40, size)            # often the same few words
    return R.randrange(DATA, END, size)

def memory():
    k = R.randrange(17); rd = ANY(); a = R.randint(1, 31); r8, a8 = R.randint(8, 15), R.randint(8, 15)
    lo = lambda size: R.choice([R.randint(-2048, 2047), 0, R.randint(0, 31)])
    if k < 5:                                                                # lb lh lw lbu lhu
        f3 = [0, 1, 2, 4, 5][k]; n = lo(0); return set_to(a, place(1 << (f3 & 3)) - n) + i_type(0x03, f3, rd, a, n) + show(rd)
    if k < 8:                                                                # sb sh sw
        n = lo(0); f3 = k - 5; return set_to(a, place(1 << f3) - n) + s_type(f3, a, rd, n)
    if k == 8 or k == 9:                                                     # c.lw c.sw
        n = R.randrange(0, 128, 4); f3 = [2, 6][k - 8]
        w = f3 << 13 | bits(n, 5, 3) << 10 | (a8 - 8) << 7 | bits(n, 2, 2) << 6 | bits(n, 6, 6) << 5 | (r8 - 8) << 2
        return set_to(a8, place(4) - n) + [w] + (show(r8) if k == 8 else [])
    if k == 10 or k == 11:                                                   # c.lwsp c.swsp
        n = R.randrange(0, 256, 4)
        if k == 10:
            rd = rd or 1; w = 2 << 13 | bits(n, 5, 5) << 12 | rd << 7 | bits(n, 4, 2) << 4 | bits(n, 7, 6) << 2 | 2
            return set_to(2, place(4) - n) + [w] + show(rd)
        return set_to(2, place(4) - n) + [6 << 13 | bits(n, 5, 2) << 9 | bits(n, 7, 6) << 7 | rd << 2 | 2]
    if k == 12 or k == 15:                                                   # c.lbu c.sb
        n = R.randrange(4); w = 4 << 13 | (0 if k == 12 else 2) << 10 | (a8 - 8) << 7 | (n & 1) << 6 | (n >> 1) << 5 | (r8 - 8) << 2
        return set_to(a8, place(1) - n) + [w] + (show(r8) if k == 12 else [])
    n = R.choice([0, 2]); w = 4 << 13 | (3 if k == 16 else 1) << 10 | (a8 - 8) << 7 | (k == 14) << 6 | (n >> 1) << 5 | (r8 - 8) << 2
    return set_to(a8, place(2) - n) + [w] + (show(r8) if k != 16 else [])    # c.lhu c.lh c.sh

def few(): return sum((one() for _ in range(R.randint(1, 3))), [])
def one():
    w, rd = compute(); before = []
    m = D["meaning"](0, w[0] | (w[1] << 16 if len(w) > 1 else 0))
    # Left alone, most registers would soon hold 0 or something small: so new numbers for its operands.
    for x in m[3:5]:
        if x[0] == "reg" and x[1]:
            k = R.random(); before += fresh(x[1]) if k < 0.55 else set_to(x[1], R.choice(SPECIAL)) if k < 0.8 else []
    return before + w + (show(rd) if R.random() < 0.8 else [])

def jump(at):
    """`at` is the address where it will stand"""
    body = few(); size = 2 * len(body); k = R.randrange(12); a, b, rd = ANY(), ANY(), ANY(); a8 = R.randint(8, 15)
    if R.random() < 0.25: b = a
    tests = []                                                               # new numbers for what a branch compares
    if k < 5 or k > 8:
        for x in ({a8} if k in (4, 9) else {a, b}) - {0}:
            if R.random() < 0.7: tests += fresh(x) if R.random() < 0.5 else set_to(x, R.choice([0, 0, 1, 0x7fffffff, 0x80000000, 0xffffffff]))
    if k < 4: return tests + b_type(R.choice([0, 1, 4, 5, 6, 7]), a, b, size + 4) + body + [1]          # forward
    if k == 4: return tests + c_branch(R.choice([6, 7]), a8, size + 2) + body + [1]
    if k == 5: return jal(rd, size + 4) + body + show(rd)
    if k == 6: return c_jump(R.choice([1, 5]), size + 2) + body + show(1)
    if k == 7:                                                               # jalr, to an address that may be odd
        n = R.choice([R.randint(-2048, 2047), 0]); a = a or 5
        return set_to(a, at + 12 + size - n + R.randint(0, 1)) + i_type(0x67, 0, rd, a, n) + body + show(rd)
    if k == 8:                                                               # c.jr c.jalr, the same
        a = R.choice([1, a or 5]); link = R.randint(0, 1)
        return set_to(a, at + 10 + size + R.randint(0, 1)) + [4 << 13 | link << 12 | a << 7 | 2] + body + show(1)
    # backward: jump over the body to a branch that leads back to it; from the end of the body, leave
    if k == 9: back = c_branch(R.choice([6, 7]), a8, -(size + 4))
    else: back = b_type(R.choice([0, 1, 4, 5, 6, 7]), a, b, -(size + 4))
    return tests + jal(0, 4 + size + 4) + body + jal(0, 4 + 2 * len(back)) + back + [1]

prog = set_to(31, 0x20081000) + set_to(30, rounds) + s_type(2, 31, 30, 0)    # the rounds that are left
top = 2 * len(prog)
prog += u_type(0x37, 31, 0x40000) + sum((i_type(0x03, 2, r, 31, 4 * r) for r in range(1, 32)), [])
for r in R.sample(range(1, 32), 7): prog += set_to(r, R.choice(SPECIAL))
while 2 * len(prog) < LIMIT - 4 * 31 - 320:
    k = R.random(); prog += one() if k < 0.62 else memory() if k < 0.85 else jump(CODE + 2 * len(prog))
for r in range(1, 32): prog += show(r)
prog += set_to(31, 0x20081000) + i_type(0x03, 2, 30, 31, 0) + i_type(0x13, 0, 30, 30, -1) + s_type(2, 31, 30, 0)
prog += b_type(0, 30, 0, 8) + jal(0, top - (2 * len(prog) + 4))
prog += set_to(31, 0xd0000000) + s_type(2, 31, 0, 0) + jal(0, 0)
assert 2 * len(prog) <= LIMIT, len(prog)
open(out, "wb").write(b"".join(h.to_bytes(2, "little") for h in prog))
