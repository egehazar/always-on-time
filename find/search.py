"""Finding what is always true at the heads of the loops, how many rounds are left, and how many cycles.

Nothing here has to be trusted either: a wrong guess ends in a claim that AnTT does not accept."""
from math import gcd
from follow import *
from solver import Solver

z3 = Solver()                                                    # one for all, and what it has answered


class NoAnswer(Exception): pass


class Unclear(Exception):
    """Jumps to addresses that are not known: at these nodes of the graph."""
    def __init__(e, graph, nodes): e.graph, e.nodes = graph, nodes


# SUMS: a value as a number and so many times each of some others, modulo 2^32.
_lin = {}


def lin(v):
    r = _lin.get(v.id)
    if r is not None: return r
    if v.k == "num": r = (v.f % M32, ())
    elif v.k == "the": r = (0, ((v, 1),))
    else:
        a = v.a; r = None
        if v.k == "app":
            if v.f == "add": r = plus(lin(a[0]), lin(a[1]))
            elif v.f == "sub": r = plus(lin(a[0]), lin(a[1]), -1)
            elif v.f == "sll" and a[1].k == "num": r = times(lin(a[0]), 2 ** (a[1].f % 32))
            elif v.f == "mul" and a[1].k == "num": r = times(lin(a[0]), a[1].f)
            elif v.f == "mul" and a[0].k == "num": r = times(lin(a[1]), a[0].f)
            elif v.f in ("sh1add", "sh2add", "sh3add"): r = plus(times(lin(a[0]), 2 ** int(v.f[2])), lin(a[1]))
            else: r = (0, ((combine(v.f, canon(a[0]), canon(a[1])), 1),))
            if len(r[1]) == 1 and r[0] == 0 and r[1][0][0].k == "num": r = (r[1][0][0].f * r[1][0][1] % M32, ())
        else: r = (0, ((pick(v.f, *[canon(x) for x in a]), 1),))
    _lin[v.id] = r
    return r


def plus(a, b, k=1):
    d = {v: c for v, c in a[1]}
    for v, c in b[1]: d[v] = (d.get(v, 0) + k * c) % M32
    return ((a[0] + k * b[0]) % M32, tuple(sorted(((v, c) for v, c in d.items() if c), key=lambda p: p[0].id)))


def times(a, k): return (a[0] * k % M32, tuple((v, c * k % M32) for v, c in a[1] if c * k % M32))


def number(n): return (n % M32, ())
def sign(n): return n - M32 if n >= 2 ** 31 else n


def value_of(l):
    """A sum written as a value again: what is added first, then what is taken away."""
    def term(v, c): return v if c == 1 else app("sll", v, num(c.bit_length() - 1)) if c & (c - 1) == 0 else app("mul", v, num(c))
    out = None
    for v, c in l[1]:
        if c < 2 ** 31: out = term(v, c) if out is None else app("add", out, term(v, c))
    n = sign(l[0])
    if out is None and l[1] and n >= 0: out = num(n); n = 0
    for v, c in l[1]:
        if c >= 2 ** 31: out = app("sub", num(0) if out is None else out, term(v, M32 - c))
    if out is None: return num(l[0])
    return out if n == 0 else app("add", out, num(n)) if n > 0 else app("sub", out, num(-n))


_canon = {}


def canon(v):
    r = _canon.get(v.id)
    if r is None: r = _canon[v.id] = value_of(lin(v))
    return r


_put = {}


def definitions(facts):
    """Where facts say what a name stands for: that, for each such name, told by the names that are left; and the facts with this
    put in its place. For each of both, the facts that it comes from."""
    r = _put.get(facts)
    if r is not None: return r
    put, by = {}, {}
    def one(v): return v if put.keys().isdisjoint(v.names) else canon(subst(lambda x: put.get(x) or the(*x), v))
    def from_(*vs): return frozenset().union(*(by[n] for v in vs for n in v.names if n in put))
    for f in facts:
        if f[0] != "eq" or not f[3]: continue
        d = plus(lin(one(f[1])), lin(one(f[2])), -1)
        can = [(v, c) for v, c in d[1] if v.k == "the" and c in (1, M32 - 1) and not (v.f[0] in ("held", "was") and v.f[1] < 4) and not any(v.f in u.names for u, _ in d[1] if u is not v)]
        if not can: continue
        v, c = next((x for x in can if x[0] is f[1]), can[0]); rest = plus(d, (0, ((v, c),)), -1); new = value_of(times(rest, M32 - 1) if c == 1 else rest)
        why = from_(f[1], f[2]) | {f}
        for n, u in list(put.items()):
            if v.f in u.names: put[n] = canon(subst(lambda x: new if x == v.f else the(*x), u)); by[n] |= why
        put[v.f] = new; by[v.f] = why
    out, of = [], []
    for f in facts:
        g = (f[0], one(f[1]), one(f[2]), f[3])
        if g[0] == "eq" and g[3] and lin(g[1]) == lin(g[2]) or g[1].k == g[2].k == "num" and passes(g[0], g[1].f, g[2].f) == g[3]: continue
        if g not in out: out.append(g); of.append(from_(f[1], f[2]) | {f})
    r = _put[facts] = one, from_, tuple(out), of
    return r


def simpler(facts, claims, want):
    """The question in other words; and for each fact and each claim in it, the facts that these words come from."""
    one, from_, facts, of = definitions(tuple(facts)); plain = lambda x: isinstance(x, (int, str, bool)) or x is None; each = lambda x: x if plain(x) else one(x)
    return facts, of, [tuple(map(each, c)) for c in claims], [from_(*(x for x in c if not plain(x))) for c in claims], each(want)


Solver.simpler = staticmethod(simpler); Solver.never = NEVER


# THE GRAPH: a node is a place in the program and the calls that led there. In its values stand names for
# what is not known: `at(node, cell)` is what the cell held at the last visit to that node; `was(n, a)`, what the `n` bytes
# from address `a` on held at the call. Where a register can
# hold only a few numbers, each has nodes of its own, up to the next jump.
def cell_name(node, cell): return the("at", node, cell)


class Node:
    def __init__(n, id, pc, stack, case):
        n.id, n.pc, n.stack, n.case, n.inc, n.phi, n.q, n.out, n.goal, n.over = id, pc, stack, case, {}, set(), None, [], False, None
        n.key = (pc, stack, case) if case else (pc, stack)

    def cells(n):
        for a in range(1, 32): yield ("r", a), n.q.regs[a]
        for a, l, v in n.q.mem: yield ("m", a, l), v

    def __repr__(n): return "%x%s" % (n.pc, "".join("<%x" % a for a in n.stack))


class Graph:
    def __init__(g, w, entry, start, goal, on_after_goal, before=None):
        """`before`: the graph as it came out without knowing the loops. From it: how each loop ends, and which
        cells need names of their own; found out on the way, that comes too late for the first rounds."""
        g.w, g.nodes, g.list, g.goal, g.goes_on = w, {}, [], goal, on_after_goal
        g.leaving = before.ends() if before else {}
        g.changing = {n.key: set(n.phi) for n in before.list} if before else {}
        g.unknown = set(); g.first = g.node(entry, ())
        g.first.inc[None] = start
        work, waiting = [g.first], {g.first.id}
        steps = 0
        while work:
            n = work.pop(0); waiting.discard(n.id); steps += 1
            if steps > 200000: raise NoAnswer("the program is too long")
            if not g.merge(n) and n.out: continue
            n.goal = goal(n.pc, w.code.at(n.pc)[0], n.stack)
            if n.goal and not on_after_goal: n.out = []; continue
            for m, r in g.step(n):
                m.inc[n.id] = r
                if m.id not in waiting: waiting.add(m.id); work.append(m)
        while g.tidy(): pass
        g.preds = {n.id: [] for n in g.list}
        for n in g.list:
            for m, _ in n.out: g.preds[m].append(n.id)
        g.dominators()
        # Is something left of a way that turned out not to be one, when more was known?
        g.stale = len(g.order) < len(g.list) or any(p is not None and all(m != n.id for m, _ in g.list[p].out) for n in g.list for p in n.inc)
        if g.unknown: raise Unclear(g, sorted(g.unknown))
        g.find_loops()

    def node(g, pc, stack, case=None):
        n = g.nodes.get((pc, stack, case) if case else (pc, stack))
        if n is None:
            if len(g.list) > 20000: raise NoAnswer("too many places in the program")
            if len(stack) > 40: raise NoAnswer("%x: too many calls inside each other (does a function call itself?)" % pc)
            n = Node(len(g.list), pc, stack, case); g.nodes[n.key] = n; g.list.append(n); n.phi = set(g.changing.get(n.key, ()))
        return n

    def merge(g, n):
        """What is known at a node, from all the ways that lead there."""
        ways = list(n.inc.values()); mine = lambda v: any(x[0] == "at" and x[1] == n.id for x in v.names)
        def one(cell, values):
            if cell not in n.phi:
                if not any(mine(v) for v in values) and all(v is values[0] or lin(v) == lin(values[0]) for v in values): return values[0]
                n.phi.add(cell)
            return cell_name(n.id, cell)
        regs = {a: one(("r", a), [q.regs[a] for q in ways]) for a in range(1, 32)}
        mems = [{(a, l): v for a, l, v in q.mem} for q in ways]
        mem = tuple((a, l, one(("m", a, l), [m[a, l] for m in mems])) for a, l in mems[0] if all((a, l) in m for m in mems))
        old = n.q
        n.q = Known(regs, mem, ways[0].facts, ways[0].notes, 0, n.stack)
        return old is None or old.regs != regs or old.mem != mem

    def tidy(g):
        """A name for a cell that all ways agree on, apart from the way round from the node itself, is not
        needed: that value takes its place, everywhere."""
        new = {}
        def now(v):                                              # with what has been replaced so far
            r = done.get(v.id)
            if r is None:
                r = v if v.names.isdisjoint(new) else subst(lambda x: now(new[x]) if x in new else the(*x), v)
                done[v.id] = r
            return r
        done = {}
        for n in g.list:
            for c in sorted(n.phi, key=str):
                me = ("at", n.id, c); values = []
                for q in n.inc.values():
                    v = q.regs[c[1]] if c[0] == "r" else next((v for a, l, v in q.mem if (a, l) == c[1:]), None)
                    if v is None: break
                    v = now(v)
                    if v is not the(*me) and not any(v is w or lin(v) == lin(w) for w in values): values.append(v)
                else:
                    if len(values) == 1 and not any(x[0] == "at" and x[1] == n.id for x in values[0].names):
                        new[me] = values[0]; n.phi.discard(c); done.clear()
        if not new: return False
        for n in g.list:
            for q in {id(q): q for q in list(n.inc.values()) + [n.q] if q}.values():
                q.regs = {a: now(v) for a, v in q.regs.items()}; q.mem = tuple((a, l, now(v)) for a, l, v in q.mem)
            n.out = [(m, f and (f[0], now(f[1]), now(f[2]), f[3])) for m, f in n.out]
        return True

    def step(g, n):
        n.out, n.over, out, q = [], None, [], n.q; g.unknown.discard(n.id)
        cases = g.w.opened(n.pc, q)
        if cases:
            for k, r in enumerate(cases[1]):
                r.facts = q.facts; m = g.node(n.pc, n.stack, (n.pc, k)); n.out.append((m.id, None)); out.append((m, r))
            return out
        try: _, ways = g.w.outcome(n.pc, q)
        except UnknownJump: g.unknown.add(n.id); return []
        except Refused as e: raise NoAnswer(str(e))
        s = lambda x: cell_name(n.id, "load") if x[0] == "loaded" else the(*x)
        case = n.case if g.w.code.at(n.pc)[1][0] in ("compute", "load", "store") else None
        for to, r in ways:
            new = r.facts[0] if len(r.facts) > len(q.facts) else None
            r.facts, r.age = q.facts, 0
            r.regs = {a: subst(s, v) if any(x[0] == "loaded" for x in v.names) else v for a, v in r.regs.items() if a}
            f = g.over(n, to, r)
            if f: n.over = f; m = g.node(r.stack[-1], r.stack[:-1]); n.out.append((m.id, None)); out.append((m, g.after(n, r, f))); continue
            head = g.leaving.get((n.pc, n.stack, to))
            if head in g.nodes and new and new[0] == "eq" and new[3]: g.at_the_end(g.nodes[head].id, new, r)
            m = g.node(to, r.stack, case)
            n.out.append((m.id, new)); out.append((m, r))
        return out

    def over(g, n, to, r):
        """Does this jump call a function that has a proof of its own?"""
        if not g.w.code.at(n.pc)[4] or r.regs[1].k != "num" or not r.stack or r.stack[-1] != r.regs[1].f // 2 * 2: return None
        return g.w.callee(to, r)

    def after(g, n, r, f):
        """What is known when it has returned."""
        return Known({a: v if a in f.keeps else cell_name(n.id, ("after", a)) for a, v in r.regs.items()}, tuple(e for e in r.mem if spared(f.parts, e[1], e[0])), r.facts, r.notes, 0, r.stack[:-1])

    def decided(g, i):
        """What the branches before a node have decided."""
        j = i
        while j != g.first.id:
            d = g.dom[j]; n = g.list[d]
            if len(n.out) == 2 and d in g.preds[j] and all(x == d or g.dominates(j, x) for x in g.preds[j]):
                for m, f in n.out:
                    if m == j and f: yield f
            j = d

    def at_the_end(g, h, f, r):
        """A loop that ends when two numbers are equal: the one that moves is now as large as the other."""
        d = plus(lin(f[1]), lin(f[2]), -1); mine = [(v, c) for v, c in d[1] if any(x[0] == "at" and x[1] == h for x in v.names)]
        if len(mine) != 1 or mine[0][0].k != "the" or mine[0][1] not in (1, M32 - 1): return
        v, c = mine[0]; rest = plus(d, (0, ((v, c),)), -1); now = value_of(times(rest, M32 - 1) if c == 1 else rest); name = v.f
        put = lambda u: subst(lambda x: now if x == name else the(*x), u) if name in u.names else u
        r.regs = {a: put(u) for a, u in r.regs.items()}; r.mem = tuple((a, l, put(u)) for a, l, u in r.mem)

    def ends(g):
        """The ways out of the loops, by where they are in the program."""
        return {(g.list[i].pc, g.list[i].stack, g.list[m].pc): (g.list[l.head].pc, g.list[l.head].stack)
                for l in reversed(g.loops) for i in l.body for m, _ in g.list[i].out if m not in l.body}

    def dominators(g):
        order, seen = [], set()
        stack = [(g.first.id, iter([m for m, _ in g.first.out]))]; seen.add(g.first.id)
        while stack:
            i, it = stack[-1]
            for m in it:
                if m not in seen: seen.add(m); stack.append((m, iter([x for x, _ in g.list[m].out]))); break
            else: order.append(i); stack.pop()
        g.order = order[::-1]; place = {i: k for k, i in enumerate(g.order)}; g.place = place
        dom = {g.first.id: g.first.id}; changed = True
        while changed:
            changed = False
            for i in g.order[1:]:
                new = None
                for p in g.preds[i]:
                    if p in dom:
                        if new is None: new = p
                        else:
                            a, b = p, new
                            while a != b:
                                while place[a] > place[b]: a = dom[a]
                                while place[b] > place[a]: b = dom[b]
                            new = a
                if dom.get(i) != new: dom[i] = new; changed = True
        g.dom = dom

    def dominates(g, a, b):
        while g.place[b] > g.place[a]: b = g.dom[b]
        return a == b

    def find_loops(g):
        back = {}
        for i in g.order:
            for m, _ in g.list[i].out:
                if g.place[m] <= g.place[i]:
                    if not g.dominates(m, i): raise NoAnswer("%r: a loop with two ways in" % g.list[m])
                    back.setdefault(m, set()).add(i)
        g.loops = []
        for h, sources in back.items():
            body, work = {h}, [s for s in sources if s != h]
            while work:
                i = work.pop()
                if i not in body: body.add(i); work += g.preds[i]
            g.loops.append(Loop(h, sources, body))
        g.loops.sort(key=lambda l: len(l.body))
        for i, l in enumerate(g.loops): l.parent = next((k for k in g.loops[i + 1:] if l.head in k.body), None)


def size(v): return 1 + sum(map(size, v.a)) if v.a else 1


class Loop:
    def __init__(l, head, sources, body): l.head, l.sources, l.body, l.parent = head, sources, body, None

    def study(l, g, live):
        """How the cells change from round to round, where they begin, and the tests that end the loop."""
        h = g.list[l.head]; l.stride, l.init = {}, {}
        outside = [q for p, q in h.inc.items() if p is None or p not in l.sources]
        look = lambda q, c: q.regs[c[1]] if c[0] == "r" else next(v for a, n, v in q.mem if (a, n) == c[1:])
        for c in h.phi:
            if c[0] not in ("r", "m") or c[0] == "m" and not any(e[:2] == c[1:] for e in h.q.mem): continue
            me = lin(cell_name(h.id, c)); d = {plus(lin(look(h.inc[s], c)), me, -1) for s in l.sources}
            if len(d) == 1 and not next(iter(d))[1]: l.stride[c] = sign(next(iter(d))[0])
            first = {lin(look(q, c)) for q in outside}
            if len(first) == 1: l.init[c] = next(iter(first))
        l.tests = []
        for i in l.body:
            n = g.list[i]
            if len(n.out) == 2 and sum(m in l.body for m, _ in n.out) == 1 and g.inner(i) is l:
                f = next(f for m, f in n.out if m in l.body)
                if f: l.tests.append((i, f))
        # first the tests that every round comes to; among these, the last
        l.tests.sort(key=lambda t: (not all(g.dominates(t[0], s) for s in l.sources), -g.place[t[0]]))
        l.measures = []
        for i, f in l.tests:
            m = l.measure(g, i, f)
            if m and not any((m.gap, m.step) == (k.gap, k.step) for k in l.measures): l.measures.append(m)
        l.free = [] if l.measures else l.distances(g, live)

    def distances(l, g, live):
        """For a loop that does not count by fixed steps: how far apart the two numbers are that are compared, which has
        to become less in every round, or half as much. Each with a fact: that the difference is no less than 0."""
        h = g.list[l.head]; out = []; ends = [h.inc[s] for s in l.sources]
        look = lambda q, c: q.regs[c[1]] if c[0] == "r" else next((v for a, n, v in q.mem if (a, n) == c[1:]), None)
        def told(v):
            """What the tested value can be called at the head: it does not change; or a cell there holds it, or will hold it in the next round."""
            mine = [v] if all(x[0] != "at" or x[1] == l.head or x[1] not in l.body for x in v.names) else []
            return mine + [cell_name(h.id, c) for c in sorted(h.phi, key=str) if c in live and all(lin(look(q, c) or num(0)) == lin(v) for q in ends)]
        for i, f in l.tests:
            for a, b in sorted(((a, b) for a in told(f[1]) for b in told(f[2])), key=lambda p: size(p[0]) + size(p[1])):
                x, y = lin(a), lin(b)
                if f[0] == "eq": new = [] if f[3] else [(plus(x, y, -1), ("ltu", x, y, False)), (plus(y, x, -1), ("ltu", y, x, False))]
                elif f[3]: new = [(plus(y, x, -1), (f[0], y, x, False))]                          # goes on while x < y
                else: new = [(plus(plus(x, y, -1), number(1)), (f[0], plus(x, number(1)), y, False))]
                for gap, (t, u, v, is_) in new:
                    if gap[1] and gap not in [d[0] for d in out]: out.append((gap, (t, value_of(u), value_of(v), is_)))
        return out

    def together(l):
        """Cells that move by fixed steps move together: each of them, told by the one that the loop's end is tested on."""
        step = {c: k for c, k in l.stride.items() if k and c in l.init}
        if len(step) < 2: return
        lead = next((c for m in l.measures for v, _ in m.gap[1] for c in step if v is cell_name(l.head, c)), None) or min(step, key=lambda c: (abs(step[c]), str(c)))
        k = step[lead]; me = lin(cell_name(l.head, lead)); way = plus(me, l.init[lead], -1) if k > 0 else plus(l.init[lead], me, -1)
        for c, j in step.items():
            if c == lead: continue
            n = abs(k) // gcd(j, k); far = way if n == 1 else lin(app("srl", value_of(way), num(n.bit_length() - 1)) if n & (n - 1) == 0 else app("divu", value_of(way), num(n)))
            yield equal(cell_name(l.head, c), value_of(plus(l.init[c], times(far, abs(j) // gcd(j, k)), 1 if j > 0 else -1)))

    def change(l, a):
        """By how much a sum changes in a round, or None."""
        n = 0
        for v, c in a[1]:
            for x in v.names:
                if x[0] == "at" and x[1] in l.body and v.k != "the": return None
            if v.k == "the" and v.f[0] == "at" and v.f[1] in l.body:
                if v.f[1] != l.head or v.f[2] not in l.stride: return None
                n += c * l.stride[v.f[2]]
        return sign(n % M32)

    def measure(l, g, i, f):
        """The rounds that are left after this one are `gap / step`; and what has to be true of them."""
        t, a, b, is_ = f; a, b = lin(a), lin(b); da, db = l.change(a), l.change(b)
        if da is None or db is None or da == db: return None
        if t == "eq":
            if is_: return None
            gap, step = (plus(b, a, -1), da - db) if da > db else (plus(a, b, -1), db - da)
            facts = []
        elif is_:                                              # goes on while a < b
            if da <= db: return None
            step = da - db; end = plus(b, number(step - 1)); gap = plus(end, a, -1)
            facts = [(t, value_of(end), value_of(a), False)]
        else:                                                  # goes on while a >= b
            if da >= db: return None
            step = db - da; top = plus(a, number(step)); gap = plus(top, b, -1)
            facts = [(t, value_of(top), value_of(b), False)]
        if step > 1 and t == "eq": facts.append(equal(app("remu", value_of(gap), num(step)), num(0)))
        return Measure(gap, step, facts, i)

    def begin(l, a):
        """A sum over the head's names, as it is when the loop begins."""
        out = number(a[0])
        for v, c in a[1]:
            if v.k == "the" and v.f[0] == "at" and v.f[1] == l.head:
                if v.f[2] not in l.init: return None
                out = plus(out, times(l.init[v.f[2]], c))
            elif any(x[0] == "at" and x[1] in l.body for x in v.names): return None
            else: out = plus(out, (0, ((v, c),)))
        return out


class Measure:
    """How often a loop still goes round: `gap / step` times after this round, for a loop that counts; or at most
    `gap / step` times with this round (`free`); or as often as `gap` has binary digits (`halves`)."""
    def __init__(m, gap, step, facts, node, free=False, halves=False): m.gap, m.step, m.facts, m.node, m.free, m.halves = gap, step, facts, node, free, halves

    def at_first(m): return m.gap if m.free else plus(m.gap, number(m.step))

    def rounds(m, gap):
        """`gap` as a value -> the number of rounds."""
        if m.halves: return num(gap.f.bit_length()) if gap.k == "num" else app("sub", num(32), app("clz", gap, num(0)))
        if gap.k == "num": return num(gap.f // m.step)
        return gap if m.step == 1 else app("srl", gap, num(m.step.bit_length() - 1)) if m.step & (m.step - 1) == 0 else app("divu", gap, num(m.step))


def stack_or_not(g, v, depth=0):
    """Does an address that is not known lie in the bank for the stack? Told by what the pointer was at first."""
    c, parts = lin(v)
    if BANK - 0x800 <= c < TOP + 0x800: return True
    if LOW - 0x800 <= c < END + 0x800: return False
    for x, k in parts:
        if k != 1 or x.k != "the" or x.f[0] != "at" or x.f[2] == "load" or not isinstance(x.f[1], int) or depth > 20: continue
        c = x.f[2]
        for q in g.list[x.f[1]].inc.values():
            u = q.regs[c[1]] if c[0] == "r" else next((v for a, l, v in q.mem if (a, l) == c[1:]), None)
            r = None if u is None or u is x else stack_or_not(g, u, depth + 1)
            if r is not None: return r
    return None


def loads(g):
    """The loads from addresses that are not known: True for those that read the stack."""
    out = {}
    for n in g.list:
        op = g.w.code.at(n.pc)[1]
        if op[0] != "load" or g.w.opened(n.pc, n.q): continue
        a = combine("add", n.q.value(op[4]), num(op[5]))
        if a.k != "num": out.setdefault(n.pc, set()).add(bool(stack_or_not(g, a)))
    return out


Graph.loads = loads


def held(q, c): return q.regs[c[1]] if c[0] == "r" else next((v for a, n, v in q.mem if (a, n) == c[1:]), None)


def among(g, x, seen=()):
    """The numbers that a name can stand for, if it is always one of a few; or None."""
    if x in seen: return frozenset()
    if x[0] != "at" or not isinstance(x[1], int) or x[2][0] not in ("r", "m"): return None
    out = frozenset()
    for q in g.list[x[1]].inc.values():
        v = held(q, x[2])
        more = None if v is None else frozenset([v.f % M32]) if v.k == "num" else among(g, v.f, seen + (x,)) if v.k == "the" else None
        if more is None or len(out | more) > 8: return None
        out |= more
    return out


def weaker(g, f, can):
    """A fact about names that cannot be told any more, with the smallest and the largest number that these can stand for."""
    def ends(v):
        low = high = number(lin(v)[0])
        for x, c in lin(v)[1]:
            if all(map(can, x.names)): low = plus(low, (0, ((x, c),))); high = plus(high, (0, ((x, c),))); continue
            some = among(g, x.f) if x.k == "the" else None
            if not some: return None
            a, b = (min(some), max(some)) if c < 2 ** 31 else (max(some), min(some)); low = plus(low, number(a * c)); high = plus(high, number(b * c))
        return value_of(low), value_of(high)
    if f[0] != "ltu" and f[0] != "eq" or f[3] != (f[0] == "eq"): return []
    a, b = ends(f[1]), ends(f[2])
    if a is None or b is None: return []
    return [fact("ltu", a[1], b[0], False)] + ([fact("ltu", b[1], a[0], False)] if f[0] == "eq" else [])


def joined(g, n):
    """Where ways meet: what the cells that differ have in common, if they differ by plain numbers, and between what they lie."""
    ways = list(n.inc.values()); apart = {}
    for c in sorted(n.phi, key=str):
        v = [held(q, c) for q in ways]
        if c[0] not in ("r", "m") or None in v: continue
        d = [plus(lin(u), lin(v[0]), -1) for u in v]
        if any(k[1] for k in d) or not any(k[0] for k in d): continue
        d = [sign(k[0]) for k in d]; apart[c] = lin(v[0]), d; me = cell_name(n.id, c)
        yield fact("ltu", me, value_of(plus(lin(v[0]), number(min(d)))), False); yield fact("ltu", value_of(plus(lin(v[0]), number(max(d)))), me, False)
    if len(apart) < 2: return
    lead = min(apart, key=lambda c: (max(map(abs, apart[c][1])), str(c))); at, d = apart[lead]
    for c, (u, e) in apart.items():
        k = next(b // a for a, b in zip(d, e) if a)
        if c != lead and all(a * k == b for a, b in zip(d, e)): yield equal(cell_name(n.id, c), value_of(plus(u, plus(lin(cell_name(n.id, lead)), at, -1), k)))


def inner(g, i): return next((l for l in g.loops if i in l.body), None)


Graph.inner = inner


class Place:
    """A stop at a node: its cells, and values from anywhere before in terms of them."""
    def __init__(p, g, i, live):
        p.g, p.node, p.where, p.closed = g, g.list[i], {}, {}
        regs, mem = {}, []
        for c, v in p.node.cells():
            if c not in live: continue
            l = lin(v)
            free = all(x[0] == "noted" for x in v.names)
            me = the("register", c[1]) if c[0] == "r" else the("held", c[2], 0, c[1])
            if free:
                p.closed[c] = canon(v)
                if c[0] == "r": regs[c[1]] = canon(v)
                else: mem.append((c[1], c[2], canon(v)))
            else:
                if c[0] == "m": mem.append((c[1], c[2], me))
                if len(l[1]) == 1 and l[1][0][1] == 1: p.where.setdefault(l[1][0][0], []).append((me, l[0]))
        p.stop = Stop(p.node.pc, Known(regs, tuple(mem), (), None, 0, p.node.stack))
        p.live = live

    def can_tell(p, x):
        """Is this a name for something that a fact at this stop can be about?"""
        return x[0] != "loaded" and all(n.over.lasts(x) for n in map(p.g.list.__getitem__, p.g.preds[p.node.id]) if n.over)

    def say(p, l, but=None):
        """A sum over names from anywhere, in terms of what the cells hold here (all of them, or all but one); or None."""
        out = number(l[0])
        for v, c in l[1]:
            here = [e for e in p.where.get(v, ()) if e[0] is not but]
            if all(x[0] == "noted" for x in v.names): t = (0, ((v, 1),))
            elif here:
                me, k = min(here, key=lambda e: (e[1] != 0, e[0].f[0] != "register", e[0].id)); t = plus((0, ((me, 1),)), number(k), -1)
            elif v.k == "the": return None
            else:
                parts = [p.say(lin(x), but) for x in v.a]
                if None in parts: return None
                t = lin(combine(v.f, *[value_of(x) for x in parts]) if v.k == "app" else pick(v.f, *[value_of(x) for x in parts]))
            out = plus(out, times(t, c))
        return out

    def say_value(p, v):
        l = p.say(lin(v))
        return None if l is None else value_of(l)

    def say_fact(p, f):
        a, b = p.say_value(f[1]), p.say_value(f[2])
        return None if a is None or b is None else (f[0], a, b, f[3])


def uses(op):
    """The registers that an instruction reads, and the one that it fills."""
    k = op[0]
    if k == "compute": return [x[1] for x in op[3:5] if x[0] == "reg"], op[1]
    if k == "load": return [op[4]], op[1]
    if k == "store": return [op[2], op[4]], 0
    if k == "branch": return [op[3], op[4]], 0
    if k == "jump": return [], op[1]
    return [op[2]], op[1]


def liveness(g, at_goal):
    """The registers and the words of memory that are still read before something new is in them."""
    live = {n.id: set() for n in g.list}
    changed = True
    while changed:
        changed = False
        for i in reversed(g.order):
            n = g.list[i]
            if n.goal and not n.out: new = set(at_goal)
            else:
                after = set().union(*(live[m] for m, _ in n.out)) if n.out else set()
                op = g.w.code.at(n.pc)[1]; reads, fills = uses(op)
                new = {c for c in after if c != ("r", fills)}
                if n.over:                                       # what the function that is called needs, and what lasts while it runs
                    new = {c for c in new if n.over.lasting(c)} | {("r", a) for a in n.over.names()}
                    new |= {("m", b, l) for b, l, _ in n.q.mem if any(b < a + k and a < b + l for a, k, _ in n.over.mem)}
                if op[0] in ("load", "store"):
                    k, base, offset = (op[2], op[4], op[5]) if op[0] == "load" else op[1:4]
                    a = combine("add", n.q.value(base), num(offset))
                    if a.k == "num" and op[0] == "store":
                        new = {c for c in new if not (c[0] == "m" and a.f <= c[1] and c[1] + c[2] <= a.f + k)}
                    elif a.k == "num":
                        for b, l, _ in n.q.mem:
                            if b <= a.f and a.f + k <= b + l: new.add(("m", b, l))
                new |= {("r", r) for r in reads if r}
                if n.goal: new |= set(at_goal)
            if new != live[i]: live[i] = new; changed = True
    return live


def masks(g):
    """The most that can come out of the program's instructions that cut a number short: these are the bounds to try."""
    out = {1, 31, 255, 65535}
    for op in {n.pc: g.w.code.at(n.pc)[1] for n in g.list}.values():
        if op[0] != "compute" or op[4][0] != "num": continue
        (how, *_), k = op[2], op[4][1]
        if how == "and_" and k < 2 ** 24: out.add(k)
        elif how == "srl" and k % 32 > 8: out.add(2 ** (32 - k % 32) - 1)
        elif how == "some_bits": out.add(2 ** (k // 64 % 8 + 1) - 1)
        elif how == "remu" and 0 < k < 2 ** 24: out.add(k - 1)
    return out


class Way:
    """From a stop to the next one, or to a goal: what is known at the end, and how long it takes: `cost`, and `more`, if a
    function was called whose time depends on something."""
    __slots__ = ("start", "to", "cost", "more", "q", "pc", "own", "path")

    def __init__(x, start, to, cost, q, pc, own, path, more=()): x.start, x.to, x.cost, x.q, x.pc, x.own, x.path, x.more = start, to, cost, q, pc, own, path, more


class KeepsMore(Exception):
    """The program relies on a function to leave these registers alone, and it does."""
    def __init__(e, callee, registers): e.callee, e.registers = callee, registers


class Search:
    def __init__(s, w, entry, start, goal, again=False, back=(), anew=(), extra=(), say=print, bounds=(), guess=True):
        """guess: try bounds for every register, although nobody has asked for them"""
        s.w, s.goal, s.again, s.back, s.anew, s.say, s.extra, s.bounds, s.guess = w, goal, again, back, set(anew), say, list(extra), dict(bounds), guess
        s.pre, s.known_ways = start.facts, {}
        regs = {a: start.regs.get(a, the("at", "start", ("r", a))) for a in range(1, 32)}
        q = Known(regs, start.mem, start.facts, None, 0, ())
        s.g = Graph(w, entry, q, goal, again)
        for _ in range(4):
            if not s.g.stale and (not s.g.loops or s.g.ends() == s.g.leaving and all(n.phi == s.g.changing[n.key] for n in s.g.list)): break
            s.g = Graph(w, entry, q, goal, again, s.g)
        for pc, where in s.g.loads().items():
            if len(where) == 2: raise NoAnswer("%x: a load that reads now the stack and now other memory" % pc)
            w.set.loads[pc] = (BANK, TOP - BANK) if True in where else (LOW, END - LOW)
        s.live = liveness(s.g, {("r", a) for a, _ in back}); s.masks = masks(s.g)
        for l in s.g.loops: l.study(s.g, s.live[l.head])
        s.z = z3
        s.entry = start
        s.choose_stops()

    def choose_stops(s):
        """The heads of the loops, and some more places. The beginning is a stop of its own: it can be the head of
        a loop as well, and more is known there when the program begins."""
        g = s.g; s.cuts = {l.head for l in g.loops} | {n.out[0][0] for n in g.list if n.over}
        for n in g.list:                                         # where a function has returned, only what has lasted can be told
            if n.over:
                after = s.live[n.out[0][0]]; more = {c[1] for c in after if c[0] == "r"} & n.over.untouched
                if more: raise KeepsMore(n.over, more)
                s.live[n.out[0][0]] = {c for c in after if n.over.lasting(c)}
        s.add_joins(64)
        for i in s.cuts | {g.first.id}:                          # what is said about a variable can be told as long as it holds the same
            s.live[i] = s.live[i] | {c for c, v in g.list[i].cells() if c[0] == "m" and v is the("was", c[2], c[1])}
        s.first = Place(g, g.first.id, s.live[g.first.id]); s.first.where = {the("was", n, a): [(the("held", n, 0, a), 0)] for a, n, v in s.entry.mem if v.k == "the"}
        now = lambda v: subst(lambda x: the("held", x[1], 0, x[2]) if x[0] == "was" else the(*x), v)      # at the call, that is what memory holds
        s.first.stop.known = Known(dict(s.entry.regs), tuple((a, n, now(v)) for a, n, v in s.entry.mem), tuple((t, now(a), now(b), i) for t, a, b, i in s.entry.facts), None, 0, ())
        s.places = {i: Place(g, i, s.live[i]) for i in sorted(s.cuts, key=lambda i: g.place[i])}
        s.stops = [p.stop for p in s.places.values()]
        s.starts = [s.first] + list(s.places.values())
        for p in s.starts: p.stop.place = p

    def paths_from(s, i):
        """How many ways lead from this stop to the next ones."""
        g, count = s.g, {}
        def go(j):
            if j in count: return count[j]
            n = g.list[j]; total = 0
            if not n.out: total = 1
            for m, _ in n.out: total += 1 if m in s.cuts else go(m)
            count[j] = total
            return total
        return go(i), count

    def add_joins(s, limit):
        """More stops, where ways meet, if there are too many ways."""
        g = s.g
        while True:
            worst = max(s.cuts | {g.first.id}, key=lambda i: s.paths_from(i)[0]); total, down = s.paths_from(worst)
            if total <= limit: return
            up = {worst: 1}                                    # ways from the stop to each node
            for j in g.order:
                if j in up and (j == worst or j not in s.cuts):
                    for m, _ in g.list[j].out:
                        if m not in s.cuts: up[m] = up.get(m, 0) + up[j]
            best = min((j for j in up if j != worst and len(g.preds[j]) > 1), key=lambda j: -(up[j] * down.get(j, 0) - up[j] - down.get(j, 0)), default=None)
            if best is None: return
            s.cuts.add(best)

    # CANDIDATES for what is always true at a stop
    def candidates(s, p):
        g, i = s.g, p.node.id; out = []
        def add(f):
            said = p.say_fact(f)
            for f in [said] if said else map(p.say_fact, weaker(g, f, lambda x: x[0] == "noted" or the(*x) in p.where)):
                if f and (f[1].names or f[2].names) and f not in out: out.append(f)
        for f in s.pre: add(f)
        for (u, k), *others in p.where.values():                 # cells that hold the same, or the same and a number
            for v, n in others: out.append(equal(v, value_of(plus(lin(u), number(n - k)))))
        for c, v in p.node.cells():                              # cells that hold something computed from what is in others
            if c in p.live and c not in p.closed and v.k != "the":
                me = the("register", c[1]) if c[0] == "r" else the("held", c[2], 0, c[1]); by = p.say(lin(v), me)
                if by is not None: f = equal(me, value_of(by)); out += [f] if f not in out else []
        used = {x for c, v in p.node.cells() if c in p.live for x in v.names if x[0] == "at" and isinstance(x[1], int)}
        for x in sorted(used, key=str):                          # one of a few numbers
            some = among(g, x) if len(g.list[x[1]].inc) > 1 else None
            if some: add(fact("ltu", the(*x), num(min(some)), False)); add(fact("ltu", num(max(some)), the(*x), False))
        for j in sorted({x[1] for x in used}):
            if not any(l.head == j for l in g.loops) and len(g.list[j].inc) > 1:
                for f in joined(g, g.list[j]): add(f)
        for l in g.loops:
            if i not in l.body: continue
            for m in l.measures:
                for f in m.facts: add(f)
                b = l.begin(m.gap)
                for d in (0, m.step) if i != l.head else (0,):   # behind the head, the counting may have gone on already
                    if b is not None: add(fact("ltu", value_of(b), value_of(plus(m.gap, number(d))), False))
            for c, k in l.stride.items():
                me = cell_name(l.head, c)
                if c in l.init and k:
                    f = value_of(l.init[c])
                    add(fact("ltu", me, f, False) if k > 0 else fact("ltu", f, me, False))
                    for m in l.measures:                          # and the other end
                        for sign_ in (1, -1):
                            co = dict(m.gap[1]).get(me)
                            if co == 1 or co == M32 - 1:
                                rest = plus(m.gap, (0, ((me, 1),)), -1 if co == 1 else 1)
                                lim = times(rest, M32 - 1) if co == 1 else rest
                                for d in (0, m.step): add(fact("ltu", me, value_of(plus(lim, number(d))), False) if co == 1 else fact("ltu", value_of(plus(lim, number(-d))), me, False))
            for f in l.together(): add(f)
            for gap, f in l.free:
                add(f); signed = f[0] == "lt"; ends = {v.f for c in l.init for v in [value_of(l.init[c])] if v.k == "num"}
                ends |= {v.f for _, t in l.tests for v in t[1:3] if v.k == "num"}; ends = {(n + d) % M32 for n in ends for d in (-1, 0, 1)}
                for v, _ in gap[1]:
                    if v.k == "the" and v.f[0] == "at" and v.f[1] == l.head:
                        for n in sorted(ends): add(fact(f[0], v, num(n), False)); add(fact(f[0], num(n), v, False))
        for f in g.decided(i): add(f)
        for f in s.extra: add(f)
        s.likely |= set(out)
        if not s.guess: return out
        numbers = set(s.masks)
        for l in g.loops:
            for m in l.measures:
                for f in g_facts(l):
                    for v in f[1:3]:
                        if v.k == "num":
                            for d in (-1, 0, 1, m.step): numbers.add((v.f + d) % M32)
        for c, v in p.node.cells():
            if c in p.live and c not in p.closed:
                me = the("register", c[1]) if c[0] == "r" else the("held", c[2], 0, c[1])
                for n in sorted(numbers):
                    if n < 2 ** 24: out.append(fact("ltu", num(n), me, False))
        return out

    def ways(s, stop):
        """All ways from a stop to the next ones; what has to be true on them; and what each branch on them would tell."""
        if s.w.loads is not None or s.w.stores is not None: return s.find_ways(stop)      # these are to be written down on the way
        key = id(stop), stop.known.facts; r = s.known_ways.get(key)
        if r is None: r = s.known_ways[key] = s.find_ways(stop)
        return r

    def find_ways(s, stop):
        w, out, claims, turns = s.w, [], [], {}
        q = stop.known
        todo = [(stop.at, Known(q.regs, q.mem, q.facts, None, 0, q.stack), 0, stop, ())]
        while todo:
            pc, q, spent, own, path = todo.pop(); cases = w.opened(pc, q)
            if cases:
                claims += [(pc, q.facts, c) for c in cases[0]]; todo += [(pc, r, spent, own, path) for r in cases[1]]; continue
            try: cs, ways = w.outcome(pc, q)
            except Refused as e: raise NoAnswer(str(e))
            for c in cs: claims.append((pc, q.facts, c))
            if len(ways) == 2: turns.update((r.facts[0], True) for _, r in ways)
            if len(out) + len(todo) > 5000: raise NoAnswer("too many ways")
            for to, r in reversed(ways):
                f, st = w.skips(s.stops, pc, to, r) or (None, None)
                if f:
                    if st.place.node.stack != r.stack[:-1]: raise NoAnswer("%x: two calls that cannot be told apart" % to)
                    claims += [(pc, r.facts, c) for c in arrive(r, f.needs)]; n, more = w.over(r, spent, f, st)
                    out.append(Way(stop, st, n, r, st.at, own, path + (pc,), more)); continue
                now = spent + w.price(pc, to); st = find_stop(s.stops, to, r); g_ = s.goal(to, w.code.at(to)[0], r.stack)
                x = Way(stop, None, now, r, to, own, path + (pc,))
                if g_: x.to = "goal"; out.append(x)
                elif st:
                    if st.place.node.stack != r.stack: raise NoAnswer("%x: two calls that cannot be told apart" % to)
                    x.to = st; out.append(x)
                if g_ and not s.again or not g_ and st: continue
                if g_:                                              # the counting begins again
                    if st: out.append(Way(stop, st, 0, r, to, "again", ())); continue
                    own2 = to if to in s.anew else "again"; todo.append((to, r, 0, own2, ())); continue
                if to in s.anew: x.to = to; out.append(x); todo.append((to, r, 0, to, ())); continue
                todo.append((to, r, now, own, path + (pc,)))
        return out, claims, list(turns)

    def shut(s):
        """Branches that can only go one way, by what is known at the stop before: the other way is never followed, if a fact
        at the stop says so in so many words."""
        for p in s.places.values():
            k = p.stop.known; about = frozenset().union(*(c[1].names | c[2].names for c in k.facts))
            no = [f[:3] + (not f[3],) for f in s.ways(p.stop)[2] if f[1].names | f[2].names <= about and all(map(p.can_tell, f[1].names | f[2].names))]
            no = [f for f in no if f not in k.facts]; open_ = set(s.z.which_fail(k.facts, no, set(no))); no = [f for f in no if f not in open_]
            if not no: continue
            before = k.facts; k.facts += tuple(no); wrong = set()
            for x in [x for q in s.starts for x in s.ways(q.stop)[0] if x.to is p.stop]:
                there = {(f[0], subst(x.q.from_here, f[1]), subst(x.q.from_here, f[2]), f[3]): f for f in no}
                wrong |= {there[c] for c in s.z.which_fail(x.q.facts, [c for c in there if not clear(x.q.facts, c)])}
            if wrong: k.facts = before + tuple(f for f in no if f not in wrong)

    def settle_facts(s):
        """What is always true at the stops. If that is not enough for a claim, the claim itself is tried as a fact at the
        stop where the way began; and what that needs, at the stops before; a few times."""
        s.likely = set(); first = {p: s.candidates(p) for p in s.places.values()}; wanted = {p: [] for p in s.places.values()}; rounds = 0
        for _ in range(6):
            for p in s.places.values(): p.stop.known.facts = tuple(dict.fromkeys(first[p] + wanted[p]))
            n, lost = s.keep_what_holds(wanted); rounds += n; more = False
            for p in s.starts: lost += [(p, c) for _, facts, c in s.ways(p.stop)[1] if not clear(facts, c) and not s.z.holds(facts, c)]
            for p, c in lost:
                names = c[1].names | c[2].names
                if p in wanted and names and c not in wanted[p] and len(wanted[p]) < 20 and all(p.can_tell(x) for x in names): wanted[p].append(c); more = True
            if not more: break
            for p in first: first[p] = [f for f in p.stop.known.facts if f not in wanted[p]]
        return rounds

    def keep_what_holds(s, wanted):
        """Throw out every candidate that is not kept up. Also returns, for each of the wanted ones that is thrown out, the
        stop before and what would have to be true there."""
        rounds, lost, todo = 0, [], {p: i for i, p in enumerate(s.starts)}; order = dict(todo)
        while todo:                                              # the places whose ways have to be looked at (again), the first one first
            p = min(todo, key=todo.get); del todo[p]; rounds += 1
            for x in s.ways(p.stop)[0]:
                if not isinstance(x.to, Stop) or not x.to.known.facts: continue
                t = x.to; h = [((f[0], subst(x.q.from_here, f[1]), subst(x.q.from_here, f[2]), f[3]), f) for f in t.known.facts]
                ask = [c for c in dict.fromkeys(c for c, _ in h) if not clear(x.q.facts, c)]
                bad = set(s.z.which_fail(x.q.facts, ask, {c for c, f in h if f not in s.likely and f not in wanted[t.place]}))
                if bad:
                    lost += [(p, c) for c, f in h if c in bad and f in wanted[t.place]]
                    t.known.facts = tuple(f for c, f in h if c not in bad); todo[t.place] = order[t.place]
        return rounds, lost

    def reach(s, which="stores"):
        """For each store (or load) at an address that is not a plain number: the lowest one, and the first behind the highest. Those
        that never come, because what is known there cannot all be true, are in `never`."""
        asked = []; out = {}; setattr(s.w, which, asked)
        for p in s.starts: s.ways(p.stop)
        setattr(s.w, which, None); s.never = {pc for pc, *_ in asked}
        for pc, facts, a, n in dict.fromkeys(asked):
            if s.z.most(facts, a) < 0: continue
            s.never.discard(pc); low, high = M32 - 1 - s.z.most(facts, app("xor_", a, num(M32 - 1))), s.z.most(facts, a) + n
            b, e = out.get(pc, (low, high)); out[pc] = min(b, low), max(e, high)
        return out

    def drop_weaker(s):
        """Of several bounds for one value, the best."""
        for p in s.places.values():
            k = p.stop.known; best = {}
            for f in k.facts:
                if f[0] == "ltu" and not f[3] and f[1].k == "num" and (f[2] not in best or f[1].f < best[f[2]]): best[f[2]] = f[1].f
            k.facts = tuple(f for f in k.facts if not (f[0] == "ltu" and not f[3] and f[1].k == "num" and f[1].f > best[f[2]]))


def only_needed(s):
    """Keep only those facts at the stops that something depends on."""
    need = {id(p.stop): [] for p in s.starts}; into = {id(p.stop): [] for p in s.starts}; work = []
    def new(stop, some): return [f for f in stop.known.facts if f in some and f not in need[id(stop)]]
    def take(stop, some):
        for f in new(stop, some): need[id(stop)].append(f); work.append((stop, f))
    def because(stop, facts, claim_):
        r = s.z.reasons(facts, claim_, lambda some: new(stop, some)); take(stop, facts if r is None else r)
    def claim(stop, facts, c):
        telling.clear(); c = settled(facts, c)
        if not clear(facts, c): because(stop, facts, c)
        take(stop, telling)                                       # a fact can also say so by itself
    def time(stop, facts, less, more):
        telling.clear(); a, b = summed(facts, less), summed(facts, more); take(stop, telling)
        if a[0] <= b[0] and (not a[1] or a[1] == b[1]): return
        why = s.z.why_not_more(facts, a, b)
        if why is None: raise NoAnswer("%x: a time that does not fit" % stop.at)
        for r in why: because(stop, facts, r)
    for p in s.starts:
        t = p.stop; telling.clear(); ways, claims, _ = s.find_ways(t); take(t, telling)
        time(t, t.known.facts, cycles(1), t.most)
        for pc, facts, c in claims: claim(t, facts, c)
        for x in ways:
            if x.start is not t: raise NoAnswer("not yet: a program that goes on")
            if x.to == "goal":
                for a, k in s.back: claim(t, x.q.facts, equal(x.q.reg(a), x.q.note(k)))
                time(t, x.q.facts, cycles(x.cost), t.most)
            else:
                into[id(x.to)].append((t, x)); k = x.to.known
                for c in arrive(x.q, Known(k.regs, k.mem)): claim(t, x.q.facts, c)
                time(t, x.q.facts, both((x.cost, x.more), later_by(0, x.q, x.to.most)), t.most)
        for x in s.steps(t): time(t, x[0], cycles(x[1]), t.most)
    while work:
        stop, f = work.pop()
        for t, x in into[id(stop)]: claim(t, x.q.facts, (f[0], subst(x.q.from_here, f[1]), subst(x.q.from_here, f[2]), f[3]))
    for p in s.places.values(): p.stop.known.facts = tuple(f for f in p.stop.known.facts if f in need[id(p.stop)])


Search.only_needed = only_needed


def steps(s, stop):
    """On the ways from a stop, before each instruction that is no goal and no stop: what is known, and one more
    than the cycles that have passed."""
    q = stop.known; todo = [(stop.at, Known(q.regs, q.mem, q.facts, None, 0, q.stack), 0)]
    while todo:
        pc, q, spent = todo.pop(); cases = s.w.opened(pc, q)
        if cases: todo += [(pc, r, spent) for r in cases[1]]; continue
        for to, r in s.w.outcome(pc, q)[1]:
            if s.w.skips(s.stops, pc, to, r): continue
            now = spent + s.w.price(pc, to)
            if s.goal(to, s.w.code.at(to)[0], r.stack) or find_stop(s.stops, to, r): continue
            yield r.facts, now + 1; todo.append((to, r, now))


Search.steps = steps


def g_facts(l): return [f for _, f in l.tests]
