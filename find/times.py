"""How many cycles can pass from each stop to the next goal: a number, and so many for each round that is
left. z3 looks for the smallest ones that fit all ways."""
import subprocess
from follow import *
from search import *


class Term:
    """Something that the time at a stop can depend on: the rounds left of a loop around it (`now`), or all the
    rounds of a loop that is still to come."""
    def __init__(t, loop, now, value): t.loop, t.now, t.value = loop, now, value


def natural(v, holds):
    """A value as a number that a person can read, and never smaller than the value itself, which starts again from 0
    at 2^32: as text for AnTT, and as a function of the arguments. Or None."""
    if v.k == "num": return str(v.f), lambda e: v.f
    if v.k == "the" and v.f[0] == "held": return "(bytes s.ram %d %s)" % (v.f[1], hex(v.f[3])), lambda e: e[v.f]
    if v.k == "the": return ("s.reg %d" % v.f[1], lambda e: e[v.f[1]]) if v.f[0] == "noted" and 10 <= v.f[1] < 18 else None
    if v.k != "app": return None
    if v.f == "srl" and v.a[1].k == "num" and v.a[0].k == "app" and v.a[0].f == "sll" and v.a[0].a[1].k == "num":      # times 4 and then divided by 4
        more = v.a[0].a[1].f % 32 - v.a[1].f % 32
        if more >= 0: return natural(v.a[0].a[0] if more == 0 else app("sll", v.a[0].a[0], num(more)), holds)
    if v.f == "sub" and v.a[0] is num(32) and v.a[1].k == "app" and v.a[1].f == "clz":
        a = natural(v.a[1].a[0], holds)
        return a and ("binary_digits (%s)" % a[0], lambda e: min(a[1](e), M32 - 1).bit_length())
    a, b = natural(v.a[0], holds), natural(v.a[1], holds)
    if a is None or b is None: return None
    (s, f), (t, g) = a, b; n = v.a[1].f if v.a[1].k == "num" else None
    if v.f == "srl" and n is not None: return "(%s / %d)" % (s, 2 ** (n % 32)), lambda e: f(e) // 2 ** (n % 32)
    if v.f == "sll" and n is not None: return "(%s * %d)" % (s, 2 ** (n % 32)), lambda e: f(e) * 2 ** (n % 32)
    if v.f == "divu" and n: return "(%s / %d)" % (s, n), lambda e: f(e) // n
    if v.f == "add": return "(%s + %s)" % (s, t), lambda e: f(e) + g(e)
    if v.f == "mul": return "(%s * %s)" % (s, t), lambda e: f(e) * g(e)
    if v.f == "zext_b": return "(%s %% 256)" % s, lambda e: f(e) % 256
    if v.f == "zext_h": return "(%s %% 65536)" % s, lambda e: f(e) % 65536
    if v.f == "minu": return "(cond (ltb (%s) (%s)) (%s) (%s))" % (s, t, s, t), lambda e: min(f(e), g(e))
    if v.f == "sub" and v.a[0].k != "num" and holds(fact("ltu", v.a[0], v.a[1], False)): return "(%s - %s)" % (s, t), lambda e: max(f(e) - g(e), 0)
    return None


def terms(s):
    """For each stop, what its time can depend on."""
    g = s.g
    for l in g.loops: l.chosen = None
    reach = {}
    for i in {p.node.id for p in s.starts}:               # which nodes can still come after a stop
        seen, work = set(), [i]
        while work:
            for m, _ in g.list[work.pop()].out:
                if m not in seen: seen.add(m); work.append(m)
        reach[i] = seen
    for l in g.loops:                                     # a way to count each loop's rounds
        free = [Measure(gap, step, [], None, True, halves) for gap, _ in l.free for step, halves in ((1, True), (4, False), (2, False), (1, False))]
        l.chosen, l.left = next(((m, w) for m in l.measures + free for w in [works(s, l, m)] if w), (None, None))
        if l.chosen is None: raise NoAnswer("%r: I cannot tell how often this loop goes round" % g.list[l.head])
    for p in s.starts:
        p.terms = []; i = p.node.id
        for l in g.loops:
            if i in l.body and p is not s.first:
                p.terms.append(Term(l, True, l.left[i]))
            elif (l.parent is None or i in l.parent.body) and (l.head in reach[i] or l.head == i):
                b = l.begin(l.chosen.at_first()); v = p.say(b) if b is not None else None
                if v is not None and v[1]: p.terms.append(Term(l, False, l.chosen.rounds(value_of(v))))
    s.choices = choices(s)


def choices(s):
    """The limit of the whole function is for people: for each loop, single arguments or variables that its rounds can be told
    by, and then the exact number."""
    facts = s.first.stop.known.facts; holds = lambda c: s.z.holds(facts, c); out = []; size = {}
    for t in s.first.terms:
        mine = []
        for x in sorted(t.value.names):
            if x[0] == "noted" and 10 <= x[1] < 18 or x[0] == "held": mine.append(the(*x)); size[x[1] if x[0] == "noted" else x] = min(4096, s.z.most(facts, the(*x)))
        if t.value not in mine and natural(t.value, holds): mine.append(t.value)
        out.append(mine or [None])
    s.size = lambda v: natural(v, holds)[1](size)
    sets = [()]
    for mine in out: sets = [x + ((v,) if v is not None and v not in x else ()) for x in sets for v in mine]
    sets = list(dict.fromkeys(tuple(sorted(x, key=lambda v: v.id)) for x in sets))
    return sets if len(sets) <= 12 else [tuple(dict.fromkeys(v for mine in out for v in mine if v is not None))]


def ends_after_goal(x): return x.own == "again" or isinstance(x.own, int)


def works(s, l, m):
    """Is one round less left, each time that the loop's head comes again? If so: how to tell the rounds that are left at each
    stop in the loop. (Where the counting has gone on already, but the test is still to come, it is one more than the
    counter says.)"""
    g = s.g; here = {}; into = {i: [] for i in s.places if i in l.body}
    for i in into:
        for x in s.ways(s.places[i].stop)[0]:
            if isinstance(x.to, Stop) and x.to.place.node.id in into: into[x.to.place.node.id].append((i, x))
    def less(i, x, j, v): return s.z.not_more(x.q.facts, (1 if j == l.head else 0, ((1, subst(x.q.from_here, v)),)), (0, ((1, here[i]),)))
    for j in sorted(into, key=lambda i: (i != l.head, g.place[i])):
        for d in (0,) if j == l.head or m.free else (0, m.step):
            v = s.places[j].say(plus(m.gap, number(d)))
            if v is None: return None
            v = m.rounds(value_of(v))
            if all(less(i, x, j, v) for i, x in into[j] if i in here): here[j] = v; break
        else: return None
    return here if all(less(i, x, j, here[j]) for j in into for i, x in into[j]) else None


def bounds(s, x, y, both=False):
    """What is known at the end of a way about the value `y`, in terms of what the time at its start depends
    on: pairs (number, term) with y <= number + term, or y <= number for the term None. (`both`: of each kind, if there are.)"""
    out = []; facts = x.q.facts
    if y.k == "num": return [(y.f, None)]
    if x.own is x.start:
        for t in x.start.place.terms:
            if y is t.value or lin(y) == lin(t.value): return [(0, t)]
        for t in x.start.place.terms:
            for c in (-1, 0):
                if s.z.not_more(facts, (-c, ((1, y),)), (0, ((1, t.value),))): out.append((c, t)); break
    if not out or both:
        n = s.z.most(facts, y)
        if n < 2 ** 24: out.append((n, None))
    return out


def least(s, x, t):
    """The least number of rounds that are left on this way."""
    if x.own is not x.start: return 0
    n = 0
    while n < 4 and s.z.not_more(x.q.facts, (n + 1, ()), (0, ((1, t.value),))): n += 1
    return n


class Program:
    """A small program for z3: numbers >= 0 with as little as possible of something."""
    def __init__(p): p.names, p.lines = [], []

    def new(p, name): n = "%s%d" % (name, len(p.names)); p.names.append(n); return n

    def need(p, less, more): p.lines.append("(assert (<= %s %s))" % (total(less), total(more)))

    def solve(p, aims, kind="Real", fixed=None):
        text = "(set-option :opt.priority lex)\n" + "".join("(declare-const %s %s)\n(assert (>= %s 0))\n" % (n, kind, n) for n in p.names)
        text += "\n".join(p.lines) + "\n" + "".join("(assert (= %s %s))\n" % (n, v) for n, v in (fixed or {}).items())
        text += "".join("(minimize %s)\n" % total(a) for a in aims) + "(check-sat)\n(get-value (%s))\n" % " ".join(p.names)
        r = subprocess.run(["z3", "-in", "-smt2", "-T:60"], input=text, capture_output=True, text=True).stdout
        if not r.startswith("sat"): return None
        out = {}
        words = r[3:].replace("(", " ( ").replace(")", " ) ").split(); i = 0
        while i < len(words):
            if words[i] in p.names:
                j = i + 1; depth = 0; e = []
                while depth >= 0 and j < len(words):
                    depth += (words[j] == "(") - (words[j] == ")")
                    if depth >= 0: e.append(words[j])
                    j += 1
                out[words[i]] = reading(e); i = j
            else: i += 1
        return out


def reading(e):
    from fractions import Fraction
    if e[0] == "(":
        parts = e[2:-1]
        if e[1] == "/": return Fraction(parts[0]) / Fraction(parts[1])
        if e[1] == "-": return -reading(parts)
    return Fraction(e[0])


def total(l):
    """[(factor, name or None), ...] as text"""
    t = ["%d" % k if n is None else n if k == 1 else "(* %d %s)" % (k, n) for k, n in l if k]
    return "0" if not t else t[0] if len(t) == 1 else "(+ %s)" % " ".join(t)


def solve_times(s):
    """Sets `most` at each stop. Gives the limit from goal to goal, if there is one."""
    terms(s); best = None
    for c in s.choices:
        s.first.terms = [Term(None, False, v) for v in c]
        try:
            try: r = solve_with(s)
            except NoAnswer: r = solve_with(s, both=True)        # loops in loops: what is a term here can be a number there
        except NoAnswer as e: why = e; continue
        q = s.first.stop.most; size = q[0] + sum(k * s.size(v) for k, v in q[1])
        if best is None or size < best[0]: best = size, r, [(p, p.stop.most) for p in s.starts]
    if best is None: raise why
    for p, most in best[2]: p.stop.most = most
    return best[1]


def solve_with(s, both=False):
    p = Program()
    for q in s.starts:
        q.base = p.new("b"); q.slopes = [p.new("c") for _ in q.terms]
    limits = {}
    if s.again: limits["again"] = p.new("again")
    for a in s.anew: limits[a] = p.new("anew")
    first = s.first
    ways = [x for q in s.starts for x in s.ways(q.stop)[0]]
    groups = {}
    for x in ways:
        own = x.start.place if x.own is x.start else None
        if own is not None: more = [(1, own.base)] + [(least(s, x, t), c) for t, c in zip(own.terms, own.slopes)]; room = {id(t): [(1, c)] for t, c in zip(own.terms, own.slopes)}
        else: more, room = [(1, limits[x.own])], {}
        less = [(x.cost, None)]
        if x.to == "goal": p.need(less, more); continue
        if not isinstance(x.to, Stop): p.need(less + [(1, limits[x.to])], more); continue
        to = x.to.place; less.append((1, to.base)); taken = []
        times_ = [((1, c), subst(x.q.from_here, t.value)) for t, c in zip(to.terms, to.slopes)] + [((k, None), v) for k, v in x.more]
        for c, y in times_:
            kinds = bounds(s, x, settle(x.q.facts, y), both); parts = []
            if not kinds: p.need([c], []); continue             # nothing is known: it may not count
            for n, u in kinds:
                part = p.new("d"); parts.append((1, part)); less.append((n, part)) if n >= 0 else more.append((-n, part))
                if u is not None: taken.append((u, part))
            p.need([c], parts); p.need(parts, [c])
        for u, part in taken: room[id(u)].append((-1, part))
        # what is left of each term's cycles, times the least number of rounds
        if own is not None:
            for t, c in zip(own.terms, own.slopes):
                used = [(-k, n) for k, n in room[id(t)] if k < 0]
                if used: p.need(used, [(1, c)]); l = least(s, x, t); less += [(l * k, n) for k, n in used]
        p.need(less, more)
    for q in s.starts: p.need([(1, None)], [(1, q.base)])
    aims = []
    if s.again: aims.append([(1, limits["again"])])
    aims += [[(1, limits[a])] for a in s.anew]
    aims.append([(1, first.base)] + [(s.size(t.value), c) for t, c in zip(first.terms, first.slopes)])
    aims.append([(1, c) for c in first.slopes]); aims.append([(1, first.base)])
    aims.append([(1, c) for q in s.starts for c in q.slopes]); aims.append([(1, q.base) for q in s.starts])
    r = p.solve(aims)
    if r is None: raise NoAnswer("no numbers fit")
    slopes = {c: -(-r[c] // 1) for q in s.starts for c in q.slopes}
    r = p.solve(aims, fixed=slopes)
    if r is None: raise NoAnswer("no whole numbers fit")
    for q in s.starts:
        q.stop.most = (int(-(-r[q.base] // 1)), tuple((int(r[c]), t.value) for c, t in zip(q.slopes, q.terms) if r[c]))
    return {k: int(-(-r[n] // 1)) for k, n in limits.items()}
