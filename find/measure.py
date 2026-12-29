"""How long a function really takes on the simulated chip, for many random arguments and random contents of
memory. The program itself stays as it is; what calls it stands at 0x20070000, outside of what was proved."""
import os, random, subprocess, tempfile
from function import *

HOME, START, JUMP = 0x20070000, 0x20080000, bytes.fromhex("b702072067800200")      # lui t0, 0x20070; jr t0
WINDOW = 0x200                                                   # so much memory is used for buffers, or more if the conditions name a larger number
FLOATS = [0, 2 ** 31, 0x7f800000, 0xff800000, 0x7fc00000, 0x3f800000, 0xbf800000, 0x7f7fffff, 0x00800000, 0x007fffff, 1, 0x3effffff, 0x40490fdb]


def chosen(given):
    """What is chosen anew for each call: a0 to a7, and the variables that something is said about."""
    return [the("noted", 10 + i) for i in range(8)] + [the("was", n, a) for a, n in sorted(given.cells.items())]


def size_of(v): return M32 if v.f[0] == "noted" else 256 ** v.f[1]


def conditions(given):
    """The conditions about these: comparisons; buffers, each with where it is, how many, and how large each is; the smallest and
    the largest number for each; and how much room each buffer gets."""
    all_ = chosen(given); compares, buffers, ends = [], [], {}
    for e in given.ours:
        if isinstance(e, ast.Call): buffers.append((given.value(e.args[0])[0], given.value(e.args[1])[0], e.args[2].value if len(e.args) > 2 else 1))
        else: compares.append((given.value(e.left)[0], type(e.ops[0]).__name__, given.value(e.comparators[0])[0]))
    if any(v.k != "num" and v not in all_ for p, l, _ in buffers for v in (p, l)): raise SystemExit("a buffer that is not given in a0 to a7")
    for x, o, y in compares:                                     # a1 <= 64 and the like
        if x.k == "num": x, o, y = y, {"LtE": "GtE", "Lt": "Gt", "GtE": "LtE", "Gt": "Lt"}.get(o, o), x
        if x.k == "num" or y.k != "num": continue
        low, high = ends.get(x, (0, size_of(x) - 1))
        if o in ("LtE", "Lt", "Eq"): high = min(high, y.f - (o == "Lt"))
        if o in ("GtE", "Gt", "Eq"): low = max(low, y.f + (o == "Gt"))
        ends[x] = low, high
    count = max(1, len({p for p, _, _ in buffers})); needs = [k * (l.f if l.k == "num" else ends.get(l, (0, 0))[1]) for _, l, k in buffers]
    return compares, buffers, ends, max([WINDOW // count] + [(n + 63) // 64 * 64 for n in needs if n <= 0x1000]), count


def arguments(R, given, n, low):
    """Values for a0 to a7 and for these variables that fit the conditions; buffers lie in the memory from `low` on."""
    all_ = chosen(given); compares, buffers, ends, room, _ = conditions(given)
    for _ in range(10000):
        a = {v: R.choice([R.getrandbits(32), R.getrandbits(32), R.randrange(64), 0, 1, M32 - 1, R.choice(FLOATS), R.choice(FLOATS)]) % size_of(v) for v in all_}
        for u, v in zip(all_[:7], all_[1:8]):                    # now and then close to the one before, or to its negative
            if R.random() < 0.3: a[v] = (a[u] ^ R.choice([0, 2 ** 31])) ^ R.getrandbits(R.randrange(32))
        value = lambda v: v.f if v.k == "num" else a[v]
        for v in all_:
            sizes = [k for p, l, k in buffers if l is v]; least, most = ends.get(v, (0, size_of(v)))
            if sizes: most = min(most, room // max(sizes)); a[v] = R.randint(least, most) if n % 4 else most
            elif v in ends: a[v] = R.randint(least, most) if n % 3 else most
        at = {}
        for p, l, k in buffers:
            if p.k == "num": continue
            need = value(l) * k
            if p not in at: at[p] = low + room // 4 * 4 * len(at)
            a[p] = at[p] + (R.randrange(0, room - need + 1) // 4 * 4 if n % 4 and need < room else 0)
        for r, k in given.regs.items():
            if r >= 10: a[the("noted", r)] = k                   # (the stack pointer is set once, for all calls)
        if all({"LtE": value(x) <= value(y), "Lt": value(x) < value(y), "GtE": value(x) >= value(y), "Gt": value(x) > value(y), "Eq": value(x) == value(y)}[o] for x, o, y in compares): return list(a.values())
    raise SystemExit("I find no arguments that fit these conditions")


def loads(f):
    """All the addresses that the function reads at, and the functions that it calls: from where to where."""
    at = [x for g in f.callees for x in loads(g)]
    for i in f.s.g.order:
        n = f.s.g.list[i]; op = f.program.code.at(n.pc)[1]
        if op[0] == "load" and not (n.pc in f.cases and not n.case):
            a = combine("add", n.q.value(op[4]), num(op[5]))
            if a.k == "num": at.append((a.f, a.f + op[2]))
    return at + list(f.s.reach("loads").values())


def reads(f):
    """The parts of memory that the function reads, apart from its stack and from what the program file puts there for good: from
    where to where; and whether they are so large that only some of it is filled anew for each call."""
    _, buffers, _, room, count = conditions(f.given); window = room * count; end = f.program.end
    top = end + window if f.sp and f.sp <= END else END          # (a big stack is above that)
    at = [(b // 4 * 4, (e + 3) // 4 * 4) for b, e in loads(f)]; mine = []; anywhere = False
    beside = [(b, min(e, f.program.end_beside)) for b, e in at if BANK <= b < f.program.end_beside]      # variables in the bank of the stack, below it
    if beside: mine.append((max(min(b for b, _ in beside), min(f.program.beside)), max(e for _, e in beside)))
    for b, e in at:
        b, e = max(b, LOW), min(e, top)
        if e - b > 0x20000: anywhere = True                      # no telling where: in a buffer that it is given, or else in the program's own data
        elif b < e: mine.append((b, e))
    if anywhere and not buffers: mine.append((LOW, end))
    out = [(end, end + window, True)] if anywhere and buffers else []
    known = sorted(f.program.constants); gaps, last = [], LOW    # the places without constants of the program
    for a in known:
        if a > last: gaps.append((last, a))
        last = a + 4
    gaps.append((last, TOP)); joined = []
    for b, e in sorted(mine):
        if joined and b <= joined[-1][1]: joined[-1] = joined[-1][0], max(e, joined[-1][1])
        else: joined.append((b, e))
    return out + [(max(b, x), min(e, y), min(e, y) - max(b, x) > 0x1000) for b, e in joined for x, y in gaps if max(b, x) < min(e, y)]


def measure(f, calls=200, seed=1, waits="0", max_cycles=30000000):
    """Calls the function many times. Gives a list of (arguments, cycles)."""
    R = random.Random(seed); all_ = [arguments(R, f.given, n, f.program.end) for n in range(calls)]
    text = "\t.globl _start\n_start:\tli sp, %#x\n\tla s0, table\n\tli s1, %d\n" % (f.sp or STACK, calls)
    # The chip starts at 0x20080000. There stands a jump to here; if the program has something there, it comes back now.
    parts = [[a, b] for a, b in f.program.parts if LOW <= a < TOP]; first = next((x for x in parts if x[0] <= START < x[0] + len(x[1])), None)
    if first:
        i = START - first[0]; was = first[1][i:i + 8].ljust(8, b"\0"); first[1] = first[1][:i] + JUMP + first[1][i + 8:]
        text += "\tli t0, %#x\n" % START + "".join("\tli t1, %#x\n\tsw t1, %d(t0)\n" % (int.from_bytes(was[k:k + 4], "little"), k) for k in (0, 4))
    else: parts.append([START, JUMP])
    # Before each call, random numbers go where the function reads; now and then small ones, or many that are equal. If
    # it can read anywhere: all of it for the first call, later 64 words somewhere. Tables of the program stay as they are.
    text += "\tli s2, 1\nagain:\tlw t4, -2048(zero)\n\tandi t4, t4, 7\n\tlw t5, -2048(zero)\n"
    for low, high, anywhere in reads(f):
        text += "\tli t0, %#x\n\tli t1, %#x\n" % (low, high)
        if anywhere: text += "\tbnez s2, 1f\n\tlw t2, -2048(zero)\n\tli t3, %#x\n\tand t2, t2, t3\n\tadd t0, t0, t2\n\taddi t1, t0, 256\n" % (2 ** ((high - low - 256).bit_length() - 1) - 4)
        text += "1:\tlw t2, -2048(zero)\n\tbnez t4, 2f\n\tmv t2, t5\n2:\tli t3, 1\n\tbne t4, t3, 3f\n\tandi t2, t2, 255\n3:\tsw t2, 0(t0)\n\taddi t0, t0, 4\n\tbltu t0, t1, 1b\n"
    text += "\tli s2, 0\n"
    text += "".join("\tli t0, %#x\n\tli t1, %#x\n\tsw t1, 0(t0)\n" % x for x in f.given.words.items())      # what is given about variables
    text += "".join("\tli t0, %#x\n\tlw t1, %d(s0)\n\ts%s t1, 0(t0)\n" % (x, 32 + 4 * i, {1: "b", 2: "h", 4: "w"}[n]) for i, (x, n) in enumerate(sorted(f.given.cells.items())))
    text += "".join("\tlw a%d, %d(s0)\n" % (i, 4 * i) for i in range(8)) + "\tli t0, %d\ncall:\tjalr t0\nback:\taddi s0, s0, %d\n\taddi s1, s1, -1\n\tbnez s1, again\n" % (f.entry, 32 + 4 * len(f.given.cells))
    text += "\tlui a5, 0xd0000\n\tsw zero, 0(a5)\n1:\tj 1b\n\t.balign 4\ntable:\n" + "".join("\t.word %s\n" % ", ".join(map(hex, a)) for a in all_)
    with tempfile.TemporaryDirectory() as d:
        s, o, b, t = (os.path.join(d, x) for x in ("m.S", "m.elf", "m.bin", "trace.txt"))
        with open(s, "w") as h: h.write(text)
        gcc = ["riscv64-unknown-elf-gcc", "-march=rv32imac_zicsr_zifencei", "-mabi=ilp32", "-nostdlib", "-Wl,--no-warn-rwx-segments", "-Wl,-Ttext=%#x" % HOME, s, "-o", o]
        subprocess.run(gcc, check=True); subprocess.run(["riscv64-unknown-elf-objcopy", "-O", "binary", o, b], check=True)
        names = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(["riscv64-unknown-elf-nm", o], check=True, capture_output=True, text=True).stdout.splitlines()}
        more = [b + "@%x" % HOME]                                 # what calls it, and all parts of the program, each at its address
        for i, (address, content) in enumerate(parts):
            with open(os.path.join(d, "part%d" % i), "wb") as h: h.write(content)
            more.append(h.name + "@%x" % address)
        r = subprocess.run(["/b/chip", "-", str(max_cycles), t, str(seed), waits, "-", *more], capture_output=True, text=True)
        out, before, begun = [], 0, None
        for l in open(t):
            c, pc = l.split()[:2]; c, pc = int(c), int(pc, 16)
            if pc == names["call"]: begun = c
            elif pc == names["back"]: out.append((all_[len(out)], before - begun))
            before = c
        if r.returncode or len(out) != calls: raise SystemExit("%s: the simulation ended after %d calls: %s" % (f.name, len(out), r.stderr.strip()))
    return out


def compared(f, **more):
    """The call that comes closest to its limit: (cycles, limit, arguments), and whether any is above it."""
    size = lambda v, a: times.natural(v, lambda c: f.s.z.holds(f.first.known.facts, c))[1](a)
    named = lambda a: {v.f[1] if v.f[0] == "noted" else ("held", v.f[1], 0, v.f[2]): x for v, x in zip(chosen(f.given), a)}
    limit = lambda a: f.limit[0] + sum(k * size(v, named(a)) for k, v in f.limit[1])
    runs = [(c, limit(a), a) for a, c in measure(f, **more)]
    return max(runs, key=lambda r: (r[0] / r[1], r[0])), max(runs), [r for r in runs if r[0] > r[1]]
