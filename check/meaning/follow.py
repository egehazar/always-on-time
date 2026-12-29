"""follow.py <Instr.antt> <Meaning.antt> <bus.txt...>: does the simulated chip do what the proofs say
that its instructions mean?

It carries out each program a second time, by the definitions in those two files alone, and demands
that all of what the chip did comes out the same: which instruction came next, whether a branch
jumped, and for every load and store the address, the number of bytes and the number itself. This is
what the record `Computes` of Runs.antt says, and `Reads` and `Writes`. The numbers in registers cannot be
seen from outside; the random programs store them, and so they are compared as well.

What is in registers and memory before the program puts something there is not known: the first
number that the chip shows is taken over.

--change <n>: with the n-th of the wrong versions of the definitions (see `changes`), which must fail;
--change -1 says how many there are."""
import collections, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import translate

MEMORY = (0x20000000, 0x20040000), (0x20081000, 0x20082000)      # `inside` in Runs.antt


def inside(n, a): return any(low <= a and a + n <= end for low, end in MEMORY)


class Differs(Exception): pass


def follow(D, lines, seen):
    meaning, apply, passes = D["meaning"], D["apply"], D["passes"]
    distance, backward, supported, wide = D["distance"], D["backward"], D["supported"], D["wide"]
    reg, ram, known, compared = [None] * 32, {}, {}, 0
    reg[0] = 0; expected = None
    for number, line in enumerate(lines, 1):
        w = line.split(); pc, code, jumped, kind = int(w[0], 16), int(w[1], 16), w[2] == "1", w[3]
        if code & 3 != 3: code &= 0xffff
        if expected is not None and pc != expected: raise Differs("line %d: at %x, but %x comes next" % (number, pc, expected))
        k = known.get((pc, code))
        if k is None:
            if not supported(code): raise Differs("line %d: %x is not covered" % (number, code))
            k = known[pc, code] = (meaning(pc, code), (pc + (4 if wide(code) else 2)) % 2 ** 32, (pc + distance(code)) % 2 ** 32)
        m, on, to = k; op = m[0]; seen[(op,) + (m[2] if op == "compute" else m[1:3] if op == "branch" else ())] += 1
        here = lambda what: Differs("line %d: %x at %x is %s, but the chip: %s" % (number, code, pc, what, line.strip()))
        goes, access = False, kind != "-"
        if op == "compute":
            a, b = (reg[x[1]] if x[0] == "reg" else x[1] for x in m[3:5])
            v = apply(m[2], a, b) if a is not None and b is not None else None
            if v is not None and not v < 2 ** 32: raise here("larger than a register: %r" % v)
            if m[1]: reg[m[1]] = v
        elif op == "load" or op == "store":
            n, base, offset = (m[2], m[4], m[5]) if op == "load" else m[1:4]
            if reg[base] is None: raise here("at an address that is not known")
            address = (reg[base] + offset) % 2 ** 32
            if [kind, int(w[4]) if access else 0, int(w[5], 16) if access else 0] != ["r" if op == "load" else "w", n, address]:
                raise here("a %s of %d at %x" % (op, n, address))
            value = int(w[6], 16); access = False; compared += 1
            if op == "load":
                if inside(n, address):
                    for i in range(n):
                        if ram.setdefault(address + i, value >> 8 * i & 255) != value >> 8 * i & 255: raise here("a load of something else")
                v = apply(m[3], value, 0)
                if not v < 2 ** 32: raise here("larger than a register: %r" % v)
                if m[1]: reg[m[1]] = v
            else:
                v = reg[m[4]]
                if v is None:
                    if n == 4: reg[m[4]] = v = value
                    else: raise here("a store of something that is not known")
                if v % 256 ** n != value: raise here("a store of %x" % (v % 256 ** n))
                for i in range(n): ram[address + i] = v >> 8 * i & 255
        elif op == "branch":
            a, b = reg[m[3]], reg[m[4]]
            if a is None or b is None: raise here("a branch on something that is not known")
            goes = passes(m[1], a, b) == m[2]
        elif op == "jump":
            goes = True
            if m[1]: reg[m[1]] = on
        elif op == "jump_to":
            goes = True
            if reg[m[2]] is None: raise here("a jump to something that is not known")
            to = (reg[m[2]] + m[3]) % 2 ** 32 // 2 * 2
            if m[1]: reg[m[1]] = on
        else: raise here("unknown")
        if access: raise here("no load and no store")
        # Where it went shows in the next line. The chip's own signal says that fetching had to begin
        # elsewhere, and that is not so for a branch back that the chip had foreseen.
        if goes != jumped and not (op == "branch" and backward(code)): raise here("a jump" if goes else "no jump")
        expected = to if goes else on
    return number, compared


def changes(file, text):
    """Wrong versions, one at a time: each clause of `apply` and `passes`, each row of the tables, and each
    constant and field in what the instructions mean."""
    if not file.endswith("Meaning.antt"): return []
    out = []
    lines = text.split("\n")
    for i, l in enumerate(lines):
        code = l.split("--")[0]
        if not code.strip() or re.match(r"(from|pub|unfoldable|abbrev|  \(rd|  --|  [a-z_0-9 ]+ : )", code): continue
        for m in re.finditer(r"0x[0-9a-f]+|\b\d+\b", code):
            v = int(m[0], 0)
            for new in (v + 1, v - 1):
                if new >= 0: out.append((i, l[:m.start()] + (hex(new) if m[0].startswith("0x") else str(new)) + l[m.end():]))
        for a, b in (("add", "sub"), ("sub", "add"), ("and_", "or_"), ("or_", "xor_"), ("xor_", "or_"), ("sll", "srl"), ("srl", "sra"), ("sra", "srl"),
                     ("slt", "sltu"), ("sltu", "slt"), ("ltu", "lt"), ("lt", "ltu"), ("sext_b", "zext_b"), ("zext_b", "sext_b"), ("sext_h", "zext_h"), ("zext_h", "sext_h"),
                     ("true", "false"), ("false", "true"), ("signed a", "a"), ("signed b", "b"), ("ltb", "leb"), ("same", "zext_h")):
            for m in re.finditer(r"(?<![\w_])" + a + r"(?![\w_])", code):
                if not code.startswith(("apply " + a, "passes " + a)): out.append((i, l[:m.start()] + b + l[m.end():]))
    return out


SPECIAL = [0, 1, 2, 31, 32, 33, 0x7fffffff, 0x80000000, 0x80000001, 0xffffffff, 0xfffffffe, 0x80, 0x7f, 0x8000, 0x7fff, 0xff, 0xffff]


def outcome(D, pc, code, reg):
    """what an instruction does, as a tuple of numbers"""
    m = D["meaning"](pc, code); value = lambda x: reg[x[1]] if x[0] == "reg" else x[1]
    if m[0] == "compute": return m[0], m[1], D["apply"](m[2], value(m[3]), value(m[4]))
    if m[0] == "load": return m[0], m[1], m[2], [D["apply"](m[3], v, 0) for v in SPECIAL if v < 256 ** m[2]], (reg[m[4]] + m[5]) % 2 ** 32
    if m[0] == "store": return m[0], m[1], (reg[m[2]] + m[3]) % 2 ** 32, reg[m[4]]
    if m[0] == "branch": return m[0], D["passes"](m[1], reg[m[3]], reg[m[4]]) == m[2]
    if m[0] == "jump_to": return m[0], m[1], (reg[m[2]] + m[3]) % 2 ** 32 // 2
    return m


def no_change(A, B, runs):
    """Do both say the same about every covered instruction of 16 bits, and about those of 32 bits in `runs`?"""
    R = random.Random(1)
    codes = [c for c in range(0x10000) if c % 4 != 3 and A["supported"](c)]
    codes += {int(l.split()[1], 16) for r in runs for l in open(r) if int(l.split()[1], 16) % 4 == 3}
    for c in codes:
        reg = [0] + [R.choice(SPECIAL) if R.random() < 0.5 else R.getrandbits(32) for _ in range(31)]
        if outcome(A, 0x20080004, c, reg) != outcome(B, 0x20080004, c, reg): return False
    rows = [f for _, f in A["two_registers"]] + [("sext_b",), ("sext_h",), ("zext_b",), ("zext_h",), ("same",), ("clz",), ("ctz",),
                                                   ("cpop",), ("rev8",), ("orc_b",), ("some_bits",)]
    pairs = [(a, b) for a in SPECIAL for b in SPECIAL] + [(R.getrandbits(32), R.getrandbits(32)) for _ in range(200)]
    # For `some_bits`, `b` stands in the instruction, and meaning_wide only lets these 256 through.
    bits = [(a, first + 64 * more) for a in SPECIAL + [R.getrandbits(32) for _ in range(20)] for first in range(32) for more in range(8)]
    return all(A["apply"](f, a, b) == B["apply"](f, a, b) for f in rows for a, b in (bits if f == ("some_bits",) else pairs)) and \
        all(A["passes"]((t,), a, b) == B["passes"]((t,), a, b) for t in ("eq", "lt", "ltu") for a, b in pairs)


if __name__ == "__main__":
    args = sys.argv[1:]; change = None
    if args[0] == "--change": change = int(args[1]); args = args[2:]
    files, runs = args[:2], args[2:]
    def edit(file, text):
        c = changes(file, text)
        if change is None or not c: return text
        lines = text.split("\n"); lines[c[change][0]] = edit.what = c[change][1]; return "\n".join(lines)
    if change == -1:
        print(sum(len(changes(f, open(f, encoding="utf-8").read())) for f in files)); sys.exit()
    try: D = translate.load(files, edit)
    except (SyntaxError, TypeError): print("DIFFERENT: it has no meaning any more"); sys.exit(1)
    seen = collections.Counter(); steps = numbers = 0
    for i, r in enumerate(runs):
        if change is not None and i == 2 and no_change(translate.load(files), D, runs[:8]):
            print("not a change: it says the same of every instruction"); sys.exit(0)
        try: a, b = follow(D, open(r), seen)
        except (Differs, IndexError, TypeError) as e: print("DIFFERENT: %s, %s" % (r, e)); sys.exit(1)
        steps += a; numbers += b
    if change is not None: print("NOT NOTICED: " + edit.what); sys.exit(2)
    print("the same in %d instructions, with %d numbers compared on the bus" % (steps, numbers))
    if len(runs) > 3: print("%d kinds of instructions, each at least %d times" % (len(seen), min(seen.values())))
