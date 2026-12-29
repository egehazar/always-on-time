"""The time of one function, from its machine code: a number of cycles that can depend on its arguments."""
import ast, re, subprocess, time
from math import gcd
from follow import *
from search import *
import times

STACK = 0x20081ff0                            # where the stack pointer is at the call, if the function needs a stack;
BIG_STACK = 0x2003fff0                        # and if it needs more than 4 kB
SAVED = [1, 2, 3, 4, 8, 9] + list(range(18, 28))                # `kept`


class Program:
    """A finished program: its instructions, as halfwords from `base` on, and its symbols. The instructions are those in the
    section where the functions `names` are: .text, or .scratch_x, where Raspberry Pi's kit puts functions that have to be fast."""
    def __init__(p, elf, names=()):
        def out(*c): return subprocess.run(["riscv64-unknown-elf-" + c[0], *c[1:]], check=True, capture_output=True).stdout
        found = {w[-1]: int(w[0], 16) for l in out("nm", elf).decode().splitlines() for w in [l.split()] if len(w) == 3 and w[1] in "tT"}; section = ".text"
        for l in out("objdump", "-h", elf).decode().splitlines():
            w = l.split()
            if len(w) == 7 and w[0].isdigit() and any(int(w[3], 16) <= found.get(n, -1) < int(w[3], 16) + int(w[2], 16) for n in names): section = w[1]
        import os, tempfile
        f = tempfile.mktemp()
        out("objcopy", "-O", "binary", "-j", section, elf, f)
        with open(f, "rb") as h: b = h.read()
        b += b"\0" * (len(b) % 2); p.image = [int.from_bytes(b[i:i + 2], "little") for i in range(0, len(b), 2)]
        p.constants, p.parts, p.end = {}, [], LOW                # what the program file puts in memory for good, word by word; all its parts; where the data end
        p.beside, p.end_beside = [], BANK                        # where its data in the bank of the stack begin, and where they end
        for l, more in zip(*[iter(out("objdump", "-h", elf).decode().splitlines()[5:])] * 2):
            w = l.split(); name, size, a = w[1], int(w[2], 16), int(w[3], 16)
            if "ALLOC" not in more or not size: continue
            if name == section: p.base = a
            if LOW <= a < END: p.end = max(p.end, (a + size + 15) // 16 * 16)
            if BANK <= a < TOP: p.beside.append(a); p.end_beside = max(p.end_beside, a + size)
            if "LOAD" not in more: continue
            out("objcopy", "-O", "binary", "-j", name, elf, f)
            with open(f, "rb") as h: b = h.read()
            p.parts.append((a, b))
            if "READONLY" in more and "CODE" not in more:
                for i in range(-a % 4, len(b) - 3, 4): p.constants[a + i] = int.from_bytes(b[i:i + 4], "little")
        os.remove(f)
        p.symbols, p.sizes, p.data = {}, {}, {}                  # functions, how long they are, and where the variables are
        for l in out("nm", "-S", elf).decode().splitlines():
            w = l.split()
            if len(w) >= 3 and w[-2] in "tT": p.symbols[w[-1]] = int(w[0], 16); p.sizes[w[-1]] = int(w[1], 16) if len(w) == 4 else 0
            elif len(w) == 4 and w[-2] in "bBdDrRsSgGC": p.data[w[-1]] = int(w[0], 16), int(w[1], 16)
        for n in list(p.data):                                   # a static variable in a function: `count.0` for `count`
            b = n.split(".")[0]
            if b != n and b not in p.data and sum(m.split(".")[0] == b for m in p.data) == 1: p.data[b] = p.data[n]
        p.code = Code(p.base, p.image)
        p.names = {p.symbols[n]: n for n in sorted(p.symbols, key=lambda n: p.sizes[n] > 0)}
        # The functions with a proof of their own, by name and by the numbers in registers that it is for; those without, and why;
        # the very small ones; those that are being looked at; which registers steer them; which ones they have to leave alone.
        p.proved, p.without, p.small, p.busy, p.steered, p.wants = {}, {}, set(), set(), {}, {}

    def callee(p, to, q, say=lambda *a: None):
        """The function at `to`, if it can be proved by itself: whatever it is given, or for the numbers that are now in some
        registers, if these steer its loops or say where it writes. If it is so small that following it costs less, then not."""
        name = p.names.get(to)
        if name is None or name in p.small: return None
        numbers = {r: q.reg(r).f for r in [2] + list(range(10, 18)) if q.reg(r).k == "num"}; regs = ()
        while True:
            key = name, regs; mine = dict(regs)
            if key in p.proved: return p.proved[key]
            more = p.steered.get(key, set()) & numbers.keys() - mine.keys()
            if not more and key not in p.without:
                if name in p.busy: raise NoAnswer("%s calls itself" % name)
                p.busy.add(name); f = Function.__new__(Function)
                try:
                    f.__init__(p, name, starts=(regs,), say=say, numbers=numbers.keys() - mine.keys())
                    if f.wrong: raise NoAnswer("not all of it is true")
                    if f.tiny(): p.small.add(name); return None
                    p.proved[key] = f
                    return f
                except Steered as e: more = p.steered[key] = e.registers
                except NoAnswer as e:
                    if "where programs are" in str(e): raise     # too little room for the stack: no fault of this function
                    p.without[key] = str(e), hasattr(f, "s")     # (with a graph, it is known that no other number would help)
                finally: p.busy.discard(name)
            if not more and not p.without[key][1]: more = numbers.keys() - mine.keys()
            if not more: return None
            regs = tuple(sorted({**mine, **{r: numbers[r] for r in more}}.items()))


# WHAT IS GIVEN when the function is called, as the person writes it: buffer(a0, a1, 4), a1 <= 64, a0 == &motor, rounds == 5,
# at < 16, motor[2] <= 100, ... (a variable of the program; or one word of 32 bits in it, counted from 0).
def parsed(text):
    try: return ast.parse(re.sub(r"&\s*([A-Za-z_])", r"_at.\1", text.strip()), mode="eval").body
    except SyntaxError: raise NoAnswer("a condition that I cannot read: %s" % text.strip())


def written(e): return ast.unparse(e).replace("_at.", "&")


class Given:
    def __init__(g, text, low=LOW, data=()):
        """`words`: what has to be in variables of the program, by address; `regs`: which numbers are in some registers; `cells`:
        other variables that something is said about, with how many bytes they have."""
        g.text, g.low, g.data, g.facts, g.antt, g.parts, g.words, g.regs, g.cells, g.ours = text, low, data, [], [], [], {}, {}, {}, []
        all_ = [parsed(t) for t in text]
        for e in all_: g.fixed(e)
        for e in all_: g.one(e)

    def register(g, e): return None if not isinstance(e, ast.Name) else 2 if e.id == "sp" else 10 + int(e.id[1:]) if re.fullmatch("a[0-7]", e.id) else None

    def variable(g, e):
        """A variable of the program, or a word in one: its address, and how many bytes; or None."""
        i, part = 0, isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant)
        if part: i, e = e.slice.value, e.value
        if not isinstance(e, ast.Name) or e.id not in g.data: return None
        a, size = g.data[e.id]; n = 4 if part else size
        if n not in (1, 2, 4): raise NoAnswer("%s has %d bytes: which part of it? %s[0] is its first word of 32 bits" % (e.id, size, e.id))
        if not isinstance(i, int) or i < 0 or 4 * i + n > size or (a + 4 * i) % n or not inside(n, a + 4 * i): raise NoAnswer("%s%s is not in the chip's memory for data" % (e.id, "[%s]" % i if part else ""))
        return a + 4 * i, n

    def plain(g, e):
        """A number, or the address of a variable; or None."""
        if isinstance(e, ast.Constant) and type(e.value) is int: return e.value % M32
        if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == "_at" and e.attr in g.data: return g.data[e.attr][0]
        return None

    def value(g, e):
        """As a value, and as AnTT reads it."""
        n, r, v = g.plain(e), g.register(e), g.variable(e)
        if n is not None: return num(n), str(n) if n < 1000 else hex(n)
        if r is not None: return num(g.regs[r]) if r in g.regs else the("noted", r), "s.reg %d" % r
        if v is not None: g.cells[v[0]] = v[1]; return the("was", v[1], v[0]), "bytes s.ram %d %s" % (v[1], hex(v[0]))
        raise NoAnswer("a condition that I cannot read: %s" % written(e))

    def fixed(g, e):
        """a2 == 32, sp == 0x20081f00 and the like: such a register holds this number, and that is all there is to it."""
        if not isinstance(e, ast.Compare) or len(e.ops) != 1 or not isinstance(e.ops[0], ast.Eq): return False
        for x, y in (e.left, e.comparators[0]), (e.comparators[0], e.left):
            r, n = g.register(x), g.plain(y)
            if r is not None and n is not None: g.regs[r] = n; return True
        return False

    def one(g, e):
        if g.fixed(e): return
        i = len(g.antt)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "buffer":
            g.ours.append(e)
            (p, ps), (n, ns) = g.value(e.args[0]), g.value(e.args[1]); k = e.args[2].value if len(e.args) > 2 else 1
            room = app("sub", num(END), p)
            g.facts += [fact("ltu", p, num(g.low), False), fact("ltu", num(END), p, False),
                        fact("ltu", room if k == 1 else app("srl", room, num(k.bit_length() - 1)) if k & (k - 1) == 0 else app("divu", room, num(k)), n, False)]
            size = ("(%s)" % ns if k == 1 and " " in ns else ns if k == 1 else str(k * n.f) if n.k == "num" else "(%d * %s)" % (k, ns))
            g.antt.append("lies_in_memory (%s) %s" % (ps, size) if g.low == LOW else "(%s ≤ %s) × (%s + %s ≤ %s)" % (hex(g.low), ps, ps, size, hex(END)))
            g.parts += [(i, 0), (i, 1)]
            return
        if isinstance(e, ast.Compare) and len(e.ops) == 1 and isinstance(e.ops[0], ast.Eq) and g.plain(e.comparators[0]) is not None:
            v = g.variable(e.left)
            if v and v[1] == 4: g.words[v[0]] = g.plain(e.comparators[0]); return
        g.ours.append(e)
        if isinstance(e, ast.Compare) and len(e.ops) == 1:
            (a, as_), (b, bs) = g.value(e.left), g.value(e.comparators[0]); o = type(e.ops[0]).__name__
            if o in ("Gt", "GtE"): a, as_, b, bs = b, bs, a, as_; o = {"Gt": "Lt", "GtE": "LtE"}[o]
            g.facts.append({"Lt": fact("ltu", a, b), "LtE": fact("ltu", b, a, False), "Eq": equal(a, b)}[o])
            g.antt.append("(%s %s %s)" % (as_, {"Lt": "<", "LtE": "≤", "Eq": "≡"}[o], bs)); g.parts.append((i,))
            return
        raise NoAnswer("a condition that I cannot read: %s" % written(e))


def unknown(code, pc):
    """Why there is nothing to say about the instruction at this place."""
    if not END <= pc < BANK: return "it gets to %x, and the limits are for code in SRAM4 to 8, %x to %x" % (pc, END, BANK - 1)
    w = code.fetch(pc)
    if w is None: return "it gets to %x, and the part of the program that I look at is from %x to %x" % (pc, code.base, code.base + 2 * len(code.image) - 1)
    what = ("cm.push, cm.popret or another of Zcmp; compile it without _zcmp" if w % 4 == 2 and w >> 13 == 5 else
            {0x73: "control registers, ecall, wfi and the like", 0x0f: "a fence", 0x2f: "atomic memory access"}.get(w % 128 if w % 4 == 3 else None, "not one of the chip's, or a special one"))
    return "%x: an instruction that the timing rule doesn't cover (%0*x: %s)" % (pc, 8 if w % 4 == 3 else 4, w, what)


def patience(a): return 0 if a >= 0x60000000 else 64 if 0x400a0000 <= a < 0x400a8000 else 8


class Again(Exception): """Something came out that has to be known from the beginning."""


class NeedsStack(NoAnswer): pass


class Steered(Exception):
    """These registers hold numbers at the call, and they say how often a loop goes round, or where in memory something is."""
    def __init__(e, registers): e.registers = registers


class Function:
    """What the finder has found out about one function: `first` and `stops`, the tasks that are left, the limit. `through`:
    follow every call, instead of using what is proved of the function that is called. `regs`: which numbers have to be in some
    registers, above all in the stack pointer; `starts`: what to try for them. `numbers`: the registers whose numbers one
    could know as well."""
    def __init__(f, program, name, given=(), extra=(), say=lambda *a: None, starts=((), ((2, STACK),), ((2, BIG_STACK),)), through=False, numbers=()):
        t = time.time(); f.numbers = numbers
        if name not in program.symbols: raise NoAnswer("there is no such function")
        f.program, f.name, f.given, f.entry, f.through = program, name, Given(given, LOW, program.data), program.symbols[name], through
        if not END <= f.entry < BANK: raise NoAnswer("it is at %x; the limits are for code in SRAM4 to 8, %x to %x" % (f.entry, END, BANK - 1))
        f.cases, f.words, f.callees = {}, dict(f.given.words), []        # jumps through tables: where each entry is followed by itself; what has to be in memory
        f.above(); starts = list(dict.fromkeys(tuple(sorted({**dict(s), **f.given.regs}.items())) for s in starts))
        for f.regs in starts:                                    # without the stack, if that is enough
            f.sp = dict(f.regs).get(2)
            try:
                f.search(extra, say)
                if not f.wrong: break
            except NoAnswer as e:
                if f.regs == starts[-1] or f.sp and "where programs are" not in str(e): raise
        f.seconds = time.time() - t

    def above(f):
        """What is said about variables and tables has to last: buffers are above them."""
        ends = [a + 4 for a in f.words] + [a + n for a, n in f.given.cells.items()]
        f.given = Given(f.given.text, max([LOW] + [(e + 3) // 4 * 4 for e in ends if e <= END]), f.program.data)

    def tiny(f): return not f.callees and not f.s.g.loops and not f.stops and len(f.s.ways(f.first)[0]) <= 8

    def call(f, to, q):
        """A function is called: has it a proof of its own?"""
        g = None if f.through else f.program.callee(to, q)
        if g is None: return None
        if g not in f.callees: f.callees.append(g)
        if not g.words.keys() <= f.words.keys(): f.words.update(g.words); raise Again      # its tables have to be there
        return g.callee

    def learn(f, g, nodes):
        """Jumps to addresses that are not known. If each was read from a table in the program file: which one, and where in it can it have been?"""
        new = {}
        for i in nodes:
            n = g.list[i]
            try: g.w.outcome(n.pc, n.q); continue
            except UnknownJump as e: why = NoAnswer(str(e)); names = [x for x in e.value.names if x[0] == "at"]
            if len(names) != 1 or names[0][2] != "load": raise why
            m = g.list[names[0][1]]; _, _, size, _, base, offset = g.w.code.at(m.pc)[1]; a = m.q.value(base)
            if size != 4 or m.pc in f.cases: raise why
            facts = tuple(f.given.facts) + tuple(g.decided(m.id))
            low, high = M32 - 1 - z3.most(facts, app("xor_", a, num(M32 - 1))), z3.most(facts, a)
            step = gcd(*[min(c, M32 - c) for _, c in lin(a)[1]]) or 4
            if m.pc in new: low, high = min(low, new[m.pc][1]), max(high, new[m.pc][1] + step * (new[m.pc][3] - 1))     # a second call that leads there
            count = (high - low) // step + 1
            if step % 4 or count > 256: raise why
            for k in range(count):
                at = (low + step * k + offset) % M32
                if at not in f.program.constants or at in f.words and a.k == "num": raise why
                f.words[at] = f.program.constants[at]
            if a.k != "num": new[m.pc] = (base, low, step, count)
        f.cases.update(new)

    def cells(f):
        """The variables that something is said about, other than which number they hold."""
        return [(a, n) for a, n in sorted(f.given.cells.items()) if a not in f.words]

    def tables(f):
        """The words that have to be in memory at the call: where they begin, and what they are."""
        out = []
        for a in sorted(f.words):
            if out and out[-1][0] + 4 * len(out[-1][1]) == a: out[-1][1].append(f.words[a])
            else: out.append((a, [f.words[a]]))
        return out

    def search(f, extra, say):
        guess = False
        while True:
            try:
                f.search_with(extra, say, guess)
                if not f.wrong or guess: return
                guess = True
            except NoAnswer:
                if guess or not hasattr(f, "s"): raise           # (without a graph: guesses would not help)
                guess = True
            except Unclear as e: f.learn(e.graph, e.nodes)
            except KeepsMore as e:                               # that function once more, with more to show
                g = next(g for g in f.callees if g.callee is e.callee); key = g.name, g.regs; f.callees.remove(g)
                f.program.wants.setdefault(key, set()).update(e.registers); f.program.proved.pop(key, None)
            except Again: pass
            f.above()

    def search_with(f, extra, say, guess):
        f.__dict__.pop("s", None)
        code = f.program.code
        regs = {r: the("noted", r) for r in range(1, 32)}; regs.update({r: num(n) for r, n in f.regs})
        f.more = sorted(f.program.wants.get((f.name, f.regs), ())); f.back = [(r, r) for r in SAVED + f.more]
        facts = tuple(f.given.facts) + (() if f.sp is None else (equal(num(f.sp), the("noted", 2)),))
        slow = {}
        class Slow:                                              # the accesses to devices are found on the way
            def __call__(s, pc): return slow.get(pc, 0)
        f.slow = slow
        f.regions = {}
        setting = Setting(region=lambda pc: f.regions.get(pc) or setting.loads.get(pc), slow=Slow(), cases=f.cases.get); setting.loads = {}
        setting.patience = lambda a: 0 if a >= 0x60000000 else patience(a)
        f.setting = setting
        w = Follower(code, setting); inner = w.outcome; w.callee = f.call; w.calls = f.calls = []
        def outcome(pc, q):
            _, op, *_ = code.at(pc)
            if op is None or not END <= pc < BANK: raise NoAnswer(unknown(code, pc))
            if op[0] in ("load", "store"):
                n, base, offset = (op[2], op[4], op[5]) if op[0] == "load" else op[1:4]
                if base == 2 and f.sp is None: raise Steered({2}) if 2 in f.numbers else NeedsStack("%x: the stack" % pc)
                a = combine("add", q.value(base), num(offset))
                if a.k == "num" and not inside(n, a.f):
                    if END <= a.f < BANK: raise NoAnswer("%x: it reads or writes at %x, where programs are: that can hold up the fetching of instructions" % (pc, a.f))
                    slow[pc] = max(slow.get(pc, 0), patience(a.f))
            return inner(pc, q)
        w.outcome = outcome
        goal = lambda pc, c, stack: stack == () and D["is_return"](c)
        # Where the stores in loops can go to: first as if they went nowhere, then to what comes out of that, and so on.
        for turn in range(6):
            s = f.s = Search(w, f.entry, Known(regs, tuple((a, n, the("was", n, a)) for a, n in f.cells()) + tuple((a, 4, num(f.words[a])) for a in sorted(f.words)), facts), goal, False, f.back, extra=extra, guess=guess)
            steers = f.steers(s.g) & set(f.numbers)
            if steers: raise Steered(steers)
            f.callees = [g for g in f.callees if any(n.over is g.callee for n in s.g.list)]; w.calls[:] = [g.callee for g in f.callees]
            s.settle_facts(); again = False
            for pc, (b, e) in s.reach().items():
                if not inside(e - b, b): raise NoAnswer("%x: a store that can go to any address from %x to %x; is there something to say about the arguments?" % (pc, b, e - 1))
                if pc in f.regions: b0, l0 = f.regions[pc]; again |= b < b0 or e > b0 + l0; b, e = min(b, b0), max(e, b0 + l0)
                else: again = True
                f.regions[pc] = (f.given.low, END - f.given.low) if turn == 0 and f.given.low <= b and e <= END and e - b > (END - LOW) // 2 else (b, e - b)
            if not again: break
        else: raise NoAnswer("stores to too many addresses")
        for pc in s.never: f.regions[pc] = next(iter(f.regions.values()), (f.given.low, 4))      # (any place will do)
        f.regions.update(setting.loads)
        s.drop_weaker(); s.shut()
        times.solve_times(s)
        f.first, f.stops = s.first.stop, s.stops
        s.only_needed()
        c = code.at(f.entry)[0]
        f.first_one = first_one(f.entry, c)
        f.limit = (f.first_one + f.first.most[0], f.first.most[1])
        f.parts = f.touched(); f.check()
        untouched = {r for r in range(1, 32) if (r, r) not in f.back and all(n.q.regs[r] is the("noted", r) for n in s.g.list if n.goal)}
        f.callee = Callee(f.entry, f.regs, f.first.known.mem, f.first.known.facts, f.limit, f.parts, [r for r, _ in f.back], untouched)

    def steers(f, g):
        """The registers that the loops' ends depend on, and the addresses that are not plain numbers, by what is in them at the call."""
        values = [v for l in g.loops for _, t in l.tests for v in t[1:3]]
        for i in g.order:
            op = g.w.code.at(g.list[i].pc)[1]
            if op[0] in ("load", "store"): values.append(g.list[i].q.value(op[4] if op[0] == "load" else op[2]))
        names, work = set(), [x for v in values for x in v.names]
        while work:
            x = work.pop()
            if x in names: continue
            names.add(x)
            if x[0] == "at" and isinstance(x[1], int) and x[2] != "load" and x[2][0] in ("r", "m"):
                for q in g.list[x[1]].inc.values():
                    v = q.regs[x[2][1]] if x[2][0] == "r" else next((v for a, l, v in q.mem if (a, l) == x[2][1:]), None)
                    if v is not None: work += v.names
        return {x[1] for x in names if x[0] == "noted" and 10 <= x[1] < 18}

    def touched(f):
        """The parts of memory that it may change: everything that it stores to, and the functions that it calls."""
        at = set()
        for n in f.s.g.list:
            op = f.program.code.at(n.pc)[1]
            if n.over: at |= set(n.over.parts)
            elif op[0] == "store" and n.out:
                a = combine("add", n.q.value(op[2]), num(op[3]))
                if a.k == "num" and inside(op[1], a.f): at.add((a.f, op[1]))
                if n.pc in f.regions: at.add(f.regions[n.pc])
        out = []
        for b, l in sorted(at):
            mine = f.sp is not None and out and f.program.end <= out[-1][0] and b + l <= f.sp and f.sp - out[-1][0] <= 0x1000      # the stack below the call: all of it is free
            if out and (b <= out[-1][0] + out[-1][1] or mine): out[-1] = out[-1][0], max(out[-1][1], b + l - out[-1][0])
            else: out.append((b, l))
        return out

    def check(f):
        """All that AnTT will ask, and what z3 says to it."""
        z = f.s.z
        def true(t, n): return z.holds(t[1], t[2], n) if t[0] == "so" else z.not_more(t[1], t[2], t[3], n)
        far = [(0, r) for r in (0, 1, 2, 3, 4, 5, 9)]
        for patience, f.reach in far + [(1, 9)] + far:           # with facts from further and further away, by what is known already; if that is not enough, z3 is asked
            clock = Clock(lambda pc, c: D["is_return"](c), None, None, f.back, lambda q: q.reg(1).k == "num", f.reach)
            f.timed = Timed(f.program.code, f.setting, clock, f.stops); f.timed.calls = [g.callee for g in f.callees]
            tasks = list(f.timed.for_stop(f.first)) + list(f.timed.for_all())
            f.all, f.tasks = len(tasks), each_once(tasks)
            f.wrong = [t for t in f.tasks if not true(t, patience)]
            if bool(f.wrong) == bool(patience): break            # all are true, or some are not even with all facts

    def longest(f):
        """How many instructions the longest way from a stop to the next one has."""
        return max((len(x.path) for p in f.s.starts for x in f.s.ways(p.stop)[0]), default=0)

    def in_words(f, v):
        r = times.natural(v, lambda c: f.s.z.holds(f.first.known.facts, c))
        if r is None: raise NoAnswer("a limit that I cannot write: %s" % show(v))
        return r[0]

    def for_what(f):
        """Which numbers in registers the answer is for."""
        return "" if not f.regs else " (%s)" % ", ".join("%s = %s" % ({2: "sp"}.get(r) or "a%d" % (r - 10), hex(n)) for r, n in f.regs)

    def name_of(f, n, a):
        """The variable of `n` bytes at `a`, or the word in a larger one."""
        of = [(k, x, l) for k, (x, l) in f.program.data.items() if x <= a < x + l]
        return next((k if l == n else "%s[%d]" % (k, (a - x) // 4) for k, x, l in of), "memory at %s" % hex(a))

    def limit_text(f):
        def name(v): return re.sub(r"\(bytes s\.ram (\d) (\w+)\)", lambda m: f.name_of(int(m[1]), int(m[2], 16)), re.sub(r"s\.reg (\d+)", lambda m: "a%d" % (int(m[1]) - 10), f.in_words(v)))
        return " + ".join(([str(f.limit[0])] if f.limit[0] or not f.limit[1] else []) + ["%d * %s" % (k, name(v)) for k, v in f.limit[1]])
