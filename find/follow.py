"""Following a program along all its ways: the same definitions as in Symbolic.antt and Timed.antt.

Nothing has to be trusted here. What this finds is written into an AnTT file, AnTT works everything out
once more by its own definitions, and accepts nothing that does not come out the same."""
import os, sys
sys.setrecursionlimit(1000000)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "check", "meaning"))
import translate

SRC = os.path.join(HERE, "..", "antt", "src")
D = translate.load([os.path.join(SRC, "Instr.antt"), os.path.join(SRC, "Meaning.antt")])
LOW, END = 0x20000000, 0x20040000            # the memory for data: `inside` in Runs.antt,
BANK, TOP = 0x20081000, 0x20082000           # and the small bank for the stack
M32 = 2 ** 32


def inside(n, a): return LOW <= a and a + n <= END or BANK <= a and a + n <= TOP


# VALUES. Each one exists once, so that `is` tells whether two are written the same way.
class V:
    __slots__ = ("k", "f", "a", "names", "picks", "id")

    def __repr__(self): return show(self)
    def __hash__(self): return self.id                           # (the same in every run, and so is the order in sets)


_all = {}


def _make(key, k, f, a, names, picks):
    v = _all.get(key)
    if v is None:
        v = _all[key] = V()
        v.k, v.f, v.a, v.names, v.picks, v.id = k, f, a, names, picks, len(_all)
    return v


NONE = frozenset()


def num(n): return _make(("num", n), "num", n, (), NONE, False)
def the(*name): return _make(("the",) + name, "the", name, (), frozenset([name]), False)
def app(f, a, b): return _make((f, a.id, b.id), "app", f, (a, b), a.names | b.names, a.picks or b.picks)
def pick(t, a, b, u, v): return _make(("pick", t, a.id, b.id, u.id, v.id), "pick", t, (a, b, u, v), a.names | b.names | u.names | v.names, True)


_applied = {}


def apply(f, a, b):
    key = f, a, b
    r = _applied.get(key)
    if r is None: r = _applied[key] = D["apply"]((f,), a, b)
    return r


def passes(t, a, b):
    if t == "eq": return a == b
    if t == "ltu": return a < b
    return (a + 2 ** 31) % M32 < (b + 2 ** 31) % M32


def combine(f, u, v):
    if f == "same": return u
    if u.k == "num" and v.k == "num": return num(apply(f, u.f, v.f))
    return app(f, u, v)


def subst(s, v, seen=None):
    """`seen`: what has been worked out already. The parts of a value can be shared, so that written out it would be
    far longer than the program that computes it."""
    if not v.names: return v
    if v.k == "the": return s(v.f)
    if seen is None: seen = {}
    r = seen.get(v.id)
    if r is None:
        a = [subst(s, x, seen) for x in v.a]
        r = seen[v.id] = app(v.f, *a) if v.k == "app" else pick(v.f, *a)
    return r


def show(v, deep=12):
    if deep == 0 and v.a: return "..."
    if v.k == "num": return str(v.f) if v.f < 1000 else hex(v.f)
    if v.k == "the" and v.f[0] == "at": return "%s@%s" % ("".join(hex(i) if isinstance(i, int) and i > 999 else str(i) for i in (v.f[2] if isinstance(v.f[2], tuple) else (v.f[2],))), v.f[1])
    if v.k == "the": return {"register": "x", "loaded": "l", "noted": "n", "given": "g", "held": "m"}[v.f[0]] + "_".join(hex(i) if i > 999 else str(i) for i in v.f[1:])
    a = [show(x, deep - 1) for x in v.a]
    return "(%s %s %s)" % (v.f, *a) if v.k == "app" else "(%s %s %s ? %s : %s)" % (a[0], v.f, *a[1:])


# FACTS: (test, left, right, is)
def fact(t, a, b, is_=True): return (t, a, b, is_)
def equal(a, b): return ("eq", a, b, True)


NEVER = equal(num(0), num(1))


def show_fact(f): return "%s %s %s" % (show(f[1]), {("eq", True): "=", ("eq", False): "!=", ("ltu", True): "<", ("ltu", False): ">=", ("lt", True): "<s", ("lt", False): ">=s"}[f[0], f[3]], show(f[2]))


telling = {}                                                     # the facts that have decided something by themselves


def decided(facts, t, u, v):
    if u.k == "num" and v.k == "num": return passes(t, u.f, v.f)
    for f in facts:
        if f[0] == t and f[1] is u and f[2] is v: telling[f] = True; return f[3]
    return None


_folded = {}


def folded(v):
    """With everything worked out that is known: after `subst`, both sides of an operation can be numbers."""
    if v.k != "app": return v
    r = _folded.get(v.id)
    if r is None: r = _folded[v.id] = combine(v.f, folded(v.a[0]), folded(v.a[1]))
    return r


def settle(facts, v, seen=None):
    if not v.picks: return folded(v)
    if seen is None: seen = {}
    r = seen.get(v.id)
    if r is None:
        a = [settle(facts, x, seen) for x in v.a]
        if v.k == "app": r = combine(v.f, *a)
        else:
            d = decided(facts, v.f, a[0], a[1])
            r = pick(v.f, *a) if d is None else a[2] if d else a[3]
        seen[v.id] = r
    return r


def settled(facts, f): return (f[0], settle(facts, f[1]), settle(facts, f[2]), f[3])


def clear(facts, f):
    if f[0] == "eq" and f[3] and f[1] is f[2]: return True
    d = decided(facts, f[0], f[1], f[2])
    return d is not None and d == f[3]


def relevant(facts, claim):
    n = claim[1].names | claim[2].names
    return tuple(f for f in facts if not n.isdisjoint(f[1].names) or not n.isdisjoint(f[2].names))


def duties(facts, claims):
    for c in claims:
        c = settled(facts, c)
        if not clear(facts, c): yield ("so", relevant(facts, c), c)


# WHAT IS KNOWN at a place in the program.
class Known:
    __slots__ = ("regs", "mem", "facts", "notes", "age", "stack", "trace")

    def __init__(q, regs, mem=(), facts=(), notes=None, age=0, stack=(), trace=()):
        q.regs, q.mem, q.facts, q.notes, q.age, q.stack, q.trace = regs, mem, facts, notes or {}, age, stack, trace

    def older(q): return Known(q.regs, q.mem, q.facts, q.notes, q.age + 1, q.stack, q.trace)

    def set_reg(q, rd, v):
        r = dict(q.regs); r[rd] = v
        return Known(r, q.mem, q.facts, q.notes, q.age + 1, q.stack, q.trace)

    def reg(q, a): return q.regs.get(a) or the("register", a)
    def value(q, a): return num(0) if a == 0 else q.reg(a)
    def arg(q, a): return q.value(a[1]) if a[0] == "reg" else num(a[1])
    def note(q, k): return q.notes.get(k) or the("noted", k)

    def recall(q, n, a):
        for b, l, v in q.mem:
            if a == b and n == l: return v
            if (n == 1 or n == 2) and b <= a and a + n <= b + l and l <= 4:
                return combine("zext_b" if n == 1 else "zext_h", combine("srl", v, num(8 * (a - b))), num(0))
        return None

    def holds(q, n, a):
        v = q.recall(n, a)
        return the("held", n, q.age, a) if v is None else v

    def from_here(q, x):
        if x[0] == "register": return q.reg(x[1])
        if x[0] == "loaded": return the("loaded", q.age + x[1])
        if x[0] == "given": return the(*x)
        if x[0] == "noted": return q.note(x[1])
        n, k, a = x[1:]
        return q.holds(n, a) if k == 0 else the("held", n, q.age + k, a)

    def noting(q, l):
        n = dict(q.notes)
        for k, v in reversed(l): n[k] = subst(q.from_here, v)
        return n


def forget(mem, n, a): return tuple(e for e in mem if e[0] + e[1] <= a or a + n <= e[0])


def as_stored(n, v): return app("zext_b", v, num(0)) if n == 1 else app("zext_h", v, num(0)) if n == 2 else v


class Refused(Exception): pass


class UnknownJump(Refused):
    def __init__(e, pc, value): Refused.__init__(e, "%x: a jump to an address that is not known: %s" % (pc, show(value))); e.value = value


class Code:
    """A finished program in memory, and what the definitions say about each of its instructions."""
    def __init__(c, base, image):
        c.base, c.image, c.known = base, image, {}

    def half(c, a):
        i = a - c.base
        return c.image[i // 2] if i >= 0 and i % 2 == 0 and i // 2 < len(c.image) else None

    def fetch(c, pc):
        low = c.half(pc)
        if low is None or low % 4 != 3: return low
        high = c.half((pc + 2) % M32)
        return None if high is None else low + high * 65536

    def at(c, pc):
        k = c.known.get(pc)
        if k is None:
            w = c.fetch(pc)
            if w is None or not D["supported"](w): k = (None,) * 9
            else:
                on, to = (pc + D["size"](w)) % M32, (pc + D["distance"](w)) % M32
                k = (w, D["meaning"](pc, w), on, to, D["always_jumps"](w), D["may_jump"](w), D["accesses"](w), D["jumps_by_register"](w), D["size"](w))
            c.known[pc] = k
        return k


def cost(a, jumped, b, pc):
    l = D["loads"](a)
    n = 1 + (1 if l and (l == D["needs1"](b) or l == D["needs2"](b)) else 0)
    if D["always_jumps"](a) or D["may_jump"](a) and (jumped or D["backward"](a)): n += 2 if D["wide"](b) and pc % 4 == 2 else 1
    return n + D["divides"](b)


class Setting:
    """The watcher's rules and the marks. For time alone, every device may be read and written, and nothing is noted."""
    def __init__(s, reads=None, writes=None, sensor=(), sensor_at=0, pin=(), pin_at=0, slow=None, patience=None, region=None, cases=None):
        s.reads, s.writes = reads or (lambda a: ()), writes or (lambda a: ((), ()))
        s.sensor, s.sensor_at, s.pin, s.pin_at = sensor, sensor_at, pin, pin_at
        s.slow, s.patience, s.region = slow or (lambda pc: 0), patience or (lambda a: 0), region or (lambda pc: (LOW, END - LOW))
        s.cases = cases or (lambda pc: None)


class Follower:
    def __init__(w, code, setting):
        w.code, w.set, w._price, w.loads, w.stores, w.calls = code, setting, {}, None, None, []

    def skips(w, stops, pc, to, q):
        """Does the jump at `pc` to `to` call a function with a proof of its own, and is there a stop where it returns?"""
        if not w.calls or not w.code.at(pc)[4] or q.reg(1).k != "num": return None
        f = next((f for f in w.calls if f.at == to and f.fits(q)), None)
        s = find_stop(stops, q.reg(1).f // 2 * 2, q) if f else None
        return s and (f, s)

    def over(w, q, spent, f, s):
        """The time on such a way, up to that stop."""
        return later_by(spent + first_one(s.at, w.code.at(s.at)[0]), q, f.most)

    def opened(w, pc, q):
        """Where a register can hold only a few numbers, and it is not known yet which: the claims that say so, and what is known in each case."""
        s = w.set.cases(pc)
        if s is None or q.reg(s[0]).k == "num": return None
        reg, first, step, count = s; v = q.reg(reg); more = combine("sub", v, num(first)); out = []
        for k in reversed(range(count)):
            n = num((first + step * k) % M32); out.append(Known({**q.regs, reg: n}, q.mem, (equal(v, n),) + q.facts, q.notes, q.age, q.stack, q.trace))
        return [fact("ltu", more, num(step * count)), equal(combine("remu", more, num(step)), num(0))], out

    # what one instruction does to what is known, and what has to be true for that
    def outcome(w, pc, q):
        c, op, on, to, always, may, acc, byreg, _ = w.code.at(pc)
        s = w.set; marked = pc in s.sensor or pc in s.pin; k = op[0]
        if k == "compute":
            if marked or always or may or acc: raise Refused("%x: not a computation" % pc)
            return (), [(on, q.set_reg(op[1], combine(op[2][0], q.arg(op[3]), q.arg(op[4]))))]
        if k == "load" or k == "store":
            if always or may: raise Refused("%x" % pc)
            n, base, offset = (op[2], op[4], op[5]) if k == "load" else op[1:4]
            a = combine("add", q.value(base), num(offset))
            if a.k == "num" and inside(n, a.f):
                if marked: raise Refused("%x: a mark at an access to memory" % pc)
                if k == "load":
                    v = q.recall(n, a.f)
                    return (), [(on, q.set_reg(op[1], combine(op[3][0], the("loaded", q.age) if v is None else v, num(0))))]
                r = q.older(); r.mem = ((a.f, n, as_stored(n, q.value(op[4]))),) + forget(q.mem, n, a.f)
                return (), [(on, r)]
            if a.k == "num":
                other = s.pin if k == "load" else s.sensor; own, own_at = (s.sensor, s.sensor_at) if k == "load" else (s.pin, s.pin_at)
                if n != 4 or pc in other or pc in own and a.f != own_at or s.patience(a.f) > s.slow(pc): raise Refused("%x: an access to the device at %x" % (pc, a.f))
                rule = (s.reads if k == "load" else s.writes)(a.f)
                if rule is None: raise Refused("%x: no rule for %x" % (pc, a.f))
                if k == "load":
                    r = q.set_reg(op[1], combine(op[3][0], the("loaded", q.age), num(0))); r.notes = q.noting(rule)
                    return (), [(on, r)]
                r = q.older(); r.mem = forget(q.mem, n, a.f); r.notes = q.noting(rule[1])
                return tuple(equal(q.value(op[4]), subst(q.from_here, e)) for e in rule[0]), [(on, r)]
            if marked: raise Refused("%x: a mark at an access to memory" % pc)
            if k == "load":
                if w.loads is not None: w.loads.append((pc, q.facts, a, n))
                r = q.set_reg(op[1], combine(op[3][0], the("loaded", q.age), num(0)))
                if s.region(pc) is None: return (), [(on, r)]    # where it reads is still to be found out
                b, l = s.region(pc)
                if not inside(l, b): raise Refused("%x: a load from an address that is not known" % pc)
                return (fact("ltu", a, num(b), False), fact("ltu", a, num(b + l + 1 - n))), [(on, r)]
            if w.stores is not None: w.stores.append((pc, q.facts, a, n))
            if s.region(pc) is None: return (), [(on, q.older())]    # where it goes is still to be found out
            b, l = s.region(pc)
            if not inside(l, b) or n > l: raise Refused("%x: a store to an address that is not known" % pc)
            r = q.older(); r.mem = forget(q.mem, l, b)
            return (fact("ltu", a, num(b), False), fact("ltu", a, num(b + l + 1 - n))), [(on, r)]
        if k == "branch":
            if marked or always or acc: raise Refused("%x" % pc)
            t, if_ = op[1][0], op[2]; u, v = q.value(op[3]), q.value(op[4])
            d = decided(q.facts, t, u, v)
            if d is not None: return (), [(to if d == if_ else on, q.older())]
            a, b = q.older(), q.older()
            a.facts, b.facts = ((t, u, v, if_),) + q.facts, ((t, u, v, not if_),) + q.facts
            return (), [(to, a), (on, b)]
        if k == "jump":
            if marked or not always or byreg or acc: raise Refused("%x" % pc)
            r = q.set_reg(op[1], num(on))
            if op[1] == 1: r.stack = q.stack + (on,)
            return (), [(to, r)]
        if k == "jump_to":
            if marked or acc: raise Refused("%x" % pc)
            a = combine("add", q.value(op[2]), num(op[3]))
            if a.k != "num": raise UnknownJump(pc, a)
            t = a.f // 2 * 2; r = q.set_reg(op[1], num(on))
            if op[1] == 1: r.stack = q.stack + (on,)
            elif q.stack and q.stack[-1] == t: r.stack = q.stack[:-1]
            return (), [(t, r)]
        raise Refused("%x: an instruction whose meaning is not written down: %x" % (pc, c))

    def price(w, pc, to):
        p = w._price.get((pc, to))
        if p is None:
            c, _, on, name, always, may, acc, _, _ = w.code.at(pc)
            p = w._price[pc, to] = cost(c, to != on or name == on, w.code.at(to)[0], to) + (w.set.slow(pc) if acc else 0)
        return p


# TIME: (base, ((k, value), ...))
def cycles(n): return (n, ())


def summed(facts, s):
    base, times = s[0], []
    for k, v in s[1]:
        v = settle(facts, v)
        if v.k == "num": base += k * v.f
        else: times.append((k, v))
    return base, tuple(times)


def of_use(k, facts, values):
    """The facts that share a name with one of the values, then those that share one with these, `k` steps further. All facts, if
    there are no values; and from 9 steps on."""
    if not values or k >= 9: return facts
    names = frozenset().union(*(v.names for v in values))
    for _ in range(k + 1):
        out = tuple(f for f in facts if not names.isdisjoint(f[1].names) or not names.isdisjoint(f[2].names))
        names = names.union(*(f[1].names | f[2].names for f in out))
    return out


def claiming(k, facts, claims):
    for c in claims:
        c = settled(facts, c)
        if not clear(facts, c): yield ("so", facts if c[1].k == c[2].k == "num" else of_use(k, facts, c[1:3]), c)


def in_time(k, facts, less, more):
    a, b = summed(facts, less), summed(facts, more)
    if a[0] <= b[0] and (not a[1] or a[1] == b[1]): return
    yield ("soon", of_use(k, facts, [v for _, v in a[1] + b[1]]), a, b)


class Stop:
    def __init__(s, at, known, most=None): s.at, s.known, s.most = at, known, most


def clash(u, v): return u.k == "num" and v.k == "num" and u is not v


def find_stop(stops, pc, q):
    for s in stops:
        if s.at == pc and not any(clash(q.reg(a), v) for a, v in s.known.regs.items()) \
                and not any(clash(q.holds(n, a), v) for a, n, v in s.known.mem): return s
    return None


def arrive(q, s):
    """What has to be shown to get from `q` to a stop with `s`."""
    for a, v in s.regs.items(): yield equal(q.reg(a), subst(q.from_here, v))
    for a, n, v in s.mem: yield equal(q.holds(n, a), subst(q.from_here, v))
    for f in s.facts: yield (f[0], subst(q.from_here, f[1]), subst(q.from_here, f[2]), f[3])


def later_by(n, q, s): return (n + s[0], tuple((k, subst(q.from_here, v)) for k, v in s[1]))


# FUNCTIONS WITH A PROOF OF THEIR OWN: a call goes straight on to where they return.
def first_one(pc, c): return 1 + (2 if D["wide"](c) and pc % 4 == 2 else 1) + D["divides"](c)
def spared(parts, n, a): return inside(n, a) and all(b + l <= a or a + n <= b for b, l in parts)
def as_registers(x): return the("register", x[1]) if x[0] == "noted" else the(*x)


class Callee:
    """at: where it begins; regs: which numbers have to be in some registers then; mem, facts: what else has to be true; most: the
    time from the end of the jump into it to the end of its return; parts: the memory that it may change; keeps: the registers that
    are afterwards as they were; untouched: others that it does not change either, if somebody needs that"""
    def __init__(f, at, regs, mem, facts, most, parts, keeps, untouched=()):
        f.at, f.regs, f.mem, f.parts, f.keeps, f.untouched = at, tuple(regs), tuple(mem), tuple(parts), frozenset(keeps), frozenset(untouched)
        r = lambda v: subst(as_registers, v)
        f.needs = Known({a: num(n) for a, n in f.regs}, tuple((a, n, r(v)) for a, n, v in f.mem), tuple((t, r(a), r(b), i) for t, a, b, i in facts))
        f.most = (most[0], tuple((k, r(v)) for k, v in most[1]))

    def fits(f, q): return all(q.reg(a) is num(n) for a, n in f.regs) and not any(clash(q.holds(n, a), v) for a, n, v in f.mem)

    def names(f):
        """The registers that matter to it at the call, as far as time goes."""
        return {x[1] for v in [v for c in f.needs.facts for v in c[1:3]] + [v for _, v in f.most[1]] for x in v.names if x[0] == "register"} | {a for a, _ in f.regs}

    def lasts(f, x):
        """Does a name still stand for the same when it has returned?"""
        return x[0] in ("given", "noted") or x[0] == "register" and x[1] in f.keeps or x[0] == "held" and x[2] == 0 and spared(f.parts, x[1], x[3])

    def lasting(f, c):
        """The same for a cell: a register, or some bytes of memory."""
        return c[1] in f.keeps if c[0] == "r" else spared(f.parts, c[2], c[1])


def both(a, b): return a[0] + b[0], a[1] + b[1]


class Clock:
    """goal(pc, code): what the time is counted to; skip(q): a goal that does not count, by what is known; again: the most cycles from goal to goal, or None; anew: {pc: cycles}; back: [(register, note)]; reach: how far to look for facts"""
    def __init__(c, goal, again=None, anew=None, back=(), skip=lambda q: False, reach=0):
        c.goal, c.again, c.anew, c.back, c.skip, c.reach = goal, again, anew or {}, back, skip, reach


class Timed(Follower):
    """All that has to be shown, in the order in which `for_all` of Timed.antt gives it."""
    def __init__(w, code, setting, clock, stops, fuel=100000):
        Follower.__init__(w, code, setting); w.clock, w.stops, w.fuel, w.steps = clock, stops, fuel, 0

    def claiming(w, q, claims): return claiming(w.clock.reach, q.facts, claims)
    def in_time(w, facts, less, more): return in_time(w.clock.reach, facts, less, more)

    def under(w, facts, own, a): return w.in_time(facts, own, cycles(a)) if a is not None else ()

    def from_now(w, a):
        yield from w.in_time((), cycles(1), cycles(a))
        yield from w.under((), cycles(a), w.clock.again)

    def for_stop(w, s):
        q = s.known; c = w.code.at(s.at)[0]
        if c is None: yield from w.claiming(q, [NEVER]); return
        yield from w.in_time(q.facts, cycles(1), s.most)
        yield from w.under(q.facts, s.most, w.clock.again)
        yield from w.under(q.facts, s.most, w.clock.anew.get(s.at))
        yield from w.walk(s.at, Known(q.regs, q.mem, q.facts, None, 0, q.stack), s.most, 0)

    def walk(w, pc, q, own, spent):
        todo = [(pc, q, own, spent)]                     # the ways that are still to go, the next one last
        while todo:
            item = todo.pop()
            if len(item) == 5:                          # what one way brings, before the next way
                pc, q, own, spent, before = item
                c, facts, cl = w.code.at(pc)[0], q.facts, w.clock
                f, s = w.skips(w.stops, before, pc, q) or (None, None)
                if f:
                    yield from w.claiming(q, arrive(q, f.needs))
                    yield from w.claiming(q, arrive(q, s.known))
                    yield from w.in_time(facts, both(w.over(q, spent, f, s), later_by(0, q, s.most)), own); continue
                if c is None: yield from w.claiming(q, [NEVER]); continue
                now = spent + w.price(before, pc)
                goal = cl.goal(pc, c) and not cl.skip(q)
                s = find_stop(w.stops, pc, q) if not goal or cl.again is not None else None
                if goal:
                    yield from w.claiming(q, [equal(q.reg(a), q.note(k)) for a, k in cl.back])
                    yield from w.in_time(facts, cycles(now), own)
                    if cl.again is None: continue
                    if s: yield from w.claiming(q, arrive(q, s.known)); continue
                    a = cl.anew.get(pc, cl.again)
                    yield from w.from_now(a); todo.append((pc, q, cycles(a), 0)); continue
                if s:
                    yield from w.claiming(q, arrive(q, s.known))
                    yield from w.in_time(facts, later_by(now, q, s.most), own); continue
                a = cl.anew.get(pc)
                if a is None: yield from w.in_time(facts, cycles(now + 1), own); todo.append((pc, q, own, now)); continue
                yield from w.in_time(facts, cycles(now + a), own)
                yield from w.from_now(a); todo.append((pc, q, cycles(a), 0)); continue
            pc, q, own, spent = item
            w.steps += 1
            if q.age >= w.fuel: yield from w.claiming(q, [NEVER]); continue
            cases = w.opened(pc, q)
            if cases:
                yield from w.claiming(q, cases[0]); todo += [(pc, r, own, spent) for r in reversed(cases[1])]; continue
            claims, ways = w.outcome(pc, q)
            yield from w.claiming(q, claims)
            for to, r in reversed(ways): todo.append((to, r, own, spent, pc))

    def for_all(w):
        for s in w.stops: yield from w.for_stop(s)


def each_once(tasks):
    seen, out = set(), []
    for t in reversed(list(tasks)):
        if t not in seen: seen.add(t); out.append(t)
    return out[::-1]
