"""Asking z3 about values. Its answers are guesses to work with: AnTT proves everything again.

z3 can be asked in two ways. In bits, a value is a row of 32 bits; every instruction can be said like that,
but a division by 40, for example, is a large circuit. In numbers, a value is a whole number, and to add is
to add and then to take the rest of the division by 2^32. That is quick for sums and divisions; an `and` of
two unknown values cannot be said, and becomes a number that z3 may choose freely."""
import subprocess

M32 = 2 ** 32
BV = "(_ BitVec 32)"
IN_BITS = {
    "add": "(bvadd {a} {b})", "sub": "(bvsub {a} {b})", "and_": "(bvand {a} {b})", "or_": "(bvor {a} {b})", "xor_": "(bvxor {a} {b})",
    "andn": "(bvand {a} (bvnot {b}))", "orn": "(bvor {a} (bvnot {b}))", "xnor": "(bvnot (bvxor {a} {b}))",
    "sll": "(bvshl {a} (bvand {b} #x0000001f))", "srl": "(bvlshr {a} (bvand {b} #x0000001f))", "sra": "(bvashr {a} (bvand {b} #x0000001f))",
    "slt": "(ite (bvslt {a} {b}) #x00000001 #x00000000)", "sltu": "(ite (bvult {a} {b}) #x00000001 #x00000000)",
    "mul": "(bvmul {a} {b})", "mulhu": "((_ extract 63 32) (bvmul ((_ zero_extend 32) {a}) ((_ zero_extend 32) {b})))",
    "divu": "(bvudiv {a} {b})", "remu": "(bvurem {a} {b})", "minu": "(ite (bvult {a} {b}) {a} {b})", "maxu": "(ite (bvult {a} {b}) {b} {a})",
    "min_": "(ite (bvslt {a} {b}) {a} {b})", "max_": "(ite (bvslt {a} {b}) {b} {a})",
    "sh1add": "(bvadd (bvshl {a} #x00000001) {b})", "sh2add": "(bvadd (bvshl {a} #x00000002) {b})", "sh3add": "(bvadd (bvshl {a} #x00000003) {b})",
    "bset": "(bvor {a} (bvshl #x00000001 (bvand {b} #x0000001f)))", "bclr": "(bvand {a} (bvnot (bvshl #x00000001 (bvand {b} #x0000001f))))",
    "binv": "(bvxor {a} (bvshl #x00000001 (bvand {b} #x0000001f)))", "bext": "(bvand (bvlshr {a} (bvand {b} #x0000001f)) #x00000001)",
    "rol": "(bvor (bvshl {a} (bvand {b} #x0000001f)) (bvlshr {a} (bvsub #x00000020 (bvand {b} #x0000001f))))",
    "ror": "(bvor (bvlshr {a} (bvand {b} #x0000001f)) (bvshl {a} (bvsub #x00000020 (bvand {b} #x0000001f))))",
    "sext_b": "((_ sign_extend 24) ((_ extract 7 0) {a}))", "sext_h": "((_ sign_extend 16) ((_ extract 15 0) {a}))",
    "zext_b": "(bvand {a} #x000000ff)", "zext_h": "(bvand {a} #x0000ffff)", "same": "{a}",
    "mulh": "((_ extract 63 32) (bvmul ((_ sign_extend 32) {a}) ((_ sign_extend 32) {b})))",
    "mulhsu": "((_ extract 63 32) (bvmul ((_ sign_extend 32) {a}) ((_ zero_extend 32) {b})))",
    "div_": "(ite (= {b} #x00000000) #xffffffff (bvsdiv {a} {b}))", "rem_": "(bvsrem {a} {b})",
    "clz": "(clz {a})", "ctz": "(ctz {a})", "cpop": "(cpop {a})", "rev8": "(rev8 {a})", "orc_b": "(orc_b {a})",
    "some_bits": "(bvand (bvlshr {a} (bvand {b} #x0000001f)) (bvsub (bvshl #x00000002 (bvand (bvlshr {b} #x00000006) #x00000007)) #x00000001))",
    "pack": "(concat ((_ extract 15 0) {b}) ((_ extract 15 0) {a}))", "packh": "(concat #x0000 ((_ extract 7 0) {b}) ((_ extract 7 0) {a}))"}


def counting_bits():
    bit = lambda i: "((_ extract %d %d) x)" % (i, i); n = lambda i: "#x%08x" % i; byte = lambda i: "((_ extract %d %d) x)" % (8 * i + 7, 8 * i)
    def first(order):
        e = n(32)
        for k, i in reversed(list(enumerate(order))): e = "(ite (= %s #b1) %s %s)" % (bit(i), n(k), e)
        return e
    out = [("clz", first(range(31, -1, -1))), ("ctz", first(range(32))),
           ("cpop", "(bvadd %s)" % " ".join("((_ zero_extend 31) %s)" % bit(i) for i in range(32))),
           ("rev8", "(concat %s)" % " ".join(byte(i) for i in range(4))),
           ("orc_b", "(concat %s)" % " ".join("(ite (= %s #x00) #x00 #xff)" % byte(i) for i in range(3, -1, -1)))]
    return "".join("(define-fun %s ((x %s)) %s %s)\n" % (f, BV, BV, e) for f, e in out)


class Stopped(Exception): """z3 has come to its end, because it needed too much memory."""


class Talk:
    """One z3, and the values that it knows by name."""
    def __init__(t, start=""):
        t.p = subprocess.Popen(["z3", "-in", "-smt2", "-memory:500"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        t.known, t.limit = {}, None
        t.say("(set-option :produce-unsat-cores true)\n" + start)

    def say(t, text):
        try: t.p.stdin.write(text + "\n")
        except BrokenPipeError: raise Stopped

    def hear(t):
        """One answer: a word, or something in brackets."""
        try: t.p.stdin.flush()
        except BrokenPipeError: raise Stopped
        out, depth = "", 0
        while True:
            line = t.p.stdout.readline()
            if not line or "out of memory" in line: t.p.kill(); t.p.wait(); raise Stopped
            out += line; depth += line.count("(") - line.count(")")
            if out.strip() and depth <= 0: return out.strip()

    def check(t, milliseconds, by=None):
        """`by`: with this strategy of z3, instead of the one that it uses by itself. How long it may try is counted in its own
        steps, so that it gives up at the same point on every computer; the clock only stops it if something goes wrong."""
        if t.limit != milliseconds: t.limit = milliseconds; t.say("(set-option :rlimit %d)\n(set-option :timeout %d)" % (max(1, milliseconds * t.speed), 20 * milliseconds + 2000))
        t.say("(check-sat-using (or-else %s fail-if-undecided))" % by if by else "(check-sat)")
        r = t.hear()
        if by and r.startswith("(error"): return "unknown"
        if r.startswith("(error"): raise ValueError(r)
        return r

    def term(t, v):
        """The name of a value, or the value itself if it is short."""
        if v.id in t.known: return t.known[v.id]
        todo = [v]                                       # not by recursion: values can be deep
        while todo:
            x = todo[-1]
            if x.id in t.known: todo.pop(); continue
            more = [y for y in x.a if y.id not in t.known]
            if more: todo += more; continue
            t.known[x.id] = t.new(x, [t.known[y.id] for y in x.a]); todo.pop()
        return t.known[v.id]


class Bits(Talk):
    speed = 1400                                                 # steps in a millisecond, or so

    def __init__(t): Talk.__init__(t, counting_bits())

    def new(t, x, a):
        if x.k == "num": return "#x%08x" % (x.f % M32)
        if x.k == "the":
            n = "n%d" % x.id; t.say("(declare-const %s %s)" % (n, BV))
            if x.f[0] in ("held", "was") and x.f[1] < 4: t.say("(assert (bvult %s #x%08x))" % (n, 256 ** x.f[1]))
            return n
        n = "v%d" % x.id; e = IN_BITS[x.f].format(a=a[0], b=a[1]) if x.k == "app" else "(ite %s %s %s)" % (t.test(x.f, a[0], a[1]), a[2], a[3])
        t.say("(define-fun %s () %s %s)" % (n, BV, e))
        return n

    def test(t, k, a, b): return "(%s %s %s)" % ({"eq": "=", "lt": "bvslt", "ltu": "bvult"}[k], a, b)

    def fits(t, y, c, m):
        """y + c <= m, as numbers and not modulo 2^32; each of them can be a plain number"""
        if isinstance(m, int) and m < 0: return "false"           # (where what is known contradicts itself)
        w = lambda v: "(_ bv%d 64)" % v if isinstance(v, int) else "((_ zero_extend 32) %s)" % t.term(v)
        return "(bvule (bvadd %s %s) %s)" % (w(y), w(c), w(m))

    def exact(t, v): return True


class Numbers(Talk):
    speed = 200

    def __init__(t): Talk.__init__(t); t.free = set()

    def whole(t, x, a):
        """An operation as one on whole numbers, or None."""
        p, q = a; f = x.f; u, v = x.a; k = v.f if v.k == "num" else None; mod = lambda e: "(mod %s %d)" % (e, M32)
        signed = lambda e: "(ite (< %s %d) %s (- %s %d))" % (e, M32 // 2, e, e, M32)
        if f == "add": return mod("(+ %s %s)" % (p, q))
        if f == "sub": return mod("(- %s %s)" % (p, q))
        if f == "same": return p
        if f in ("sh1add", "sh2add", "sh3add"): return mod("(+ (* %d %s) %s)" % (2 ** int(f[2]), p, q))
        if f == "mul" and (k is not None or u.k == "num"): return mod("(* %s %s)" % (p, q))
        if f == "sltu": return "(ite (< %s %s) 1 0)" % (p, q)
        if f == "slt": return "(ite (< %s %s) 1 0)" % (signed(p), signed(q))
        if f in ("minu", "maxu"): return "(ite (< %s %s) %s %s)" % ((p, q) + ((p, q) if f == "minu" else (q, p)))
        if f in ("min_", "max_"): return "(ite (< %s %s) %s %s)" % ((signed(p), signed(q)) + ((p, q) if f == "min_" else (q, p)))
        if f == "zext_b": return "(mod %s 256)" % p
        if f == "zext_h": return "(mod %s 65536)" % p
        if f == "pack": return "(+ (mod %s 65536) (* 65536 (mod %s 65536)))" % (p, q)
        if f == "packh": return "(+ (mod %s 256) (* 256 (mod %s 256)))" % (p, q)
        if f in ("sext_b", "sext_h"):
            n = 256 if f == "sext_b" else 65536
            return "(ite (< (mod %s %d) %d) (mod %s %d) (+ (mod %s %d) %d))" % (p, n, n // 2, p, n, p, n, M32 - n)
        if k is None: return None
        s = 2 ** (k % 32)
        if f == "sll": return mod("(* %d %s)" % (s, p))
        if f == "srl": return "(div %s %d)" % (p, s)
        if f == "sra": return "(ite (< %s %d) (div %s %d) (+ (div %s %d) %d))" % (p, M32 // 2, p, s, p, s, M32 - M32 // s)
        if f == "bext": return "(mod (div %s %d) 2)" % (p, s)
        if f == "some_bits": return "(mod (div %s %d) %d)" % (p, s, 2 ** (k // 64 % 8 + 1))
        if f == "divu" and k: return "(div %s %d)" % (p, k)
        if f == "remu" and k: return "(mod %s %d)" % (p, k)
        if f == "and_" and k & (k + 1) == 0: return "(mod %s %d)" % (p, k + 1)
        if f == "and_" and (M32 - k) & (M32 - k - 1) == 0 and k: return "(- %s (mod %s %d))" % (p, p, M32 - k)
        if f == "xor_" and k == M32 - 1: return "(- %d %s)" % (M32 - 1, p)
        return None

    def new(t, x, a):
        if x.k == "num": return str(x.f % M32)
        n = "i%d" % x.id; e = None
        if x.k == "app": e = t.whole(x, a)
        elif x.k == "pick": e = "(ite %s %s %s)" % (t.test(x.f, a[0], a[1]), a[2], a[3])
        if e is not None: t.say("(define-fun %s () Int %s)" % (n, e))
        else:
            t.say("(declare-const %s Int)\n(assert (and (<= 0 %s) (< %s %d)))" % (n, n, n, 256 ** x.f[1] if x.k == "the" and x.f[0] in ("held", "was") else M32))
        if x.k != "the" and e is None or any(y.id in t.free for y in x.a): t.free.add(x.id)
        return n

    def test(t, k, a, b):
        if k == "lt": a, b = ("(ite (< %s %d) %s (- %s %d))" % (e, M32 // 2, e, e, M32) for e in (a, b))
        return "(%s %s %s)" % ("=" if k == "eq" else "<", a, b)

    def fits(t, y, c, m):
        w = lambda v: str(v) if isinstance(v, int) else t.term(v)
        return "(<= (+ %s %s) %s)" % (w(y), w(c), w(m))

    def exact(t, v): t.term(v); return v.id not in t.free


_divides = {}


def divides(v):
    """Is there a division by something that is no power of two, or a multiplication by it?"""
    r = _divides.get(v.id)
    if r is None:
        r = _divides[v.id] = any(map(divides, v.a)) or v.k == "app" and v.f in ("divu", "remu", "mul") and any(x.k == "num" and x.f & (x.f - 1) for x in v.a)
    return r


# WHAT CAN BE ASKED FOR: a fact (test, left, right, is), or ("fits", y, c, t), which says y + c <= t.
def values_in(c): return [v for v in c[1:] if not isinstance(v, (int, bool))]


_sets = {}


def as_set(facts):
    r = _sets.get(facts)
    if r is None: r = _sets[facts] = frozenset(facts)
    return r


class Solver:
    """`enough`: for each claim, sets of facts from which it was seen to follow; `against`: sets from which it does not."""
    simpler = never = None                                       # how to make a question shorter before it is asked; and a claim that is never true

    def __init__(s): s.bits, s.numbers, s.memo, s.asked, s.enough, s.against, s.why = Bits(), Numbers(), {}, 0, {}, {}, {}

    def say_claim(s, t, c):
        if c[0] == "fits": return t.fits(*c[1:])
        e = t.test(c[0], t.term(c[1]), t.term(c[2]))
        return e if c[3] else "(not %s)" % e

    def ask(s, facts, claims, so=False, want=None, patience=1):
        """Can it be that the facts hold, but not all of the claims? (`so`: and all of the claims?) Gives the
        answer "sat", "unsat" or "unknown", and after "sat" what `want` asks for: for "claims", whether each of
        them is true in the case that z3 has found; for a value, its number. What came out is kept in `enough` and `against`."""
        s.asked += 1; before, asked = as_set(tuple(facts)), claims
        facts, of, claims, by_claim, want = s.simpler(facts, claims, want) if s.simpler else (facts, [frozenset([f]) for f in facts], claims, [frozenset()] * len(claims), want)
        all_ = [v for c in list(facts) + list(claims) for v in values_in(c)]
        ways = [("numbers", 1500, None), ("numbers", 700, "qflia"), ("bits", 2500, None)] if any(map(divides, all_)) else [("bits", 700, None), ("numbers", 700, None), ("bits", 4000, None)]
        for way, ms, by in ways:
            t = getattr(s, way)
            try: r, out = s.ask_one(t, int(ms * patience), facts, claims, all_, so, want, by)
            except Stopped: r, out = "unknown", None; setattr(s, way, type(t)())
            if r != "unknown": break
        if r == "unsat" and not so:
            used = frozenset().union(*(of[i] for i in out))
            for c, more in zip(asked, by_claim): keep(s.enough.setdefault(c, []), used | more, lambda a, b: a <= b)
        elif r == "sat" and not so:
            for c in [c for c, v in zip(asked, out) if not v] if want == "claims" else asked if len(asked) == 1 else (): keep(s.against.setdefault(c, []), before, lambda a, b: a >= b)
        return r, out

    def ask_one(s, t, ms, facts, claims, all_, so, want, by):
        f = [s.say_claim(t, c) for c in facts]; g = ["(and true %s)" % s.say_claim(t, c) for c in claims]
        what = "(and true %s)" % " ".join(g); w = None if want is None or want == "claims" else t.term(want); named = not so and not by
        t.say("(push)\n" + "".join("(assert (! %s :named f%d))\n" % (e, i) if named else "(assert %s)\n" % e for i, e in enumerate(f))
              + "(assert %s)" % (what if so else "(not %s)" % what))
        r = t.check(ms, by); out = None
        if r == "sat" and not all(t.exact(v) for v in all_): r = "unknown"
        if r == "sat" and want == "claims": t.say("(get-value (%s))" % " ".join(g)); out = truths(t.hear())
        elif r == "sat" and want is not None: t.say("(get-value (%s))" % w); out = int(t.hear().replace(")", " ").split()[-1].replace("#x", "0x"), 0)
        elif r == "unsat" and named: t.say("(get-unsat-core)"); out = [int(e[1:]) for e in t.hear().strip("()").split()]
        elif r == "unsat": out = range(len(facts))
        t.say("(pop)")
        return r, out

    def known(s, facts, claim):
        """What earlier answers say: the facts that were enough, if they are all here; False, if even more were not; or None."""
        have = as_set(facts)
        for r in s.enough.get(claim, ()):
            if r <= have: return r
        return False if any(have <= r for r in s.against.get(claim, ())) else None

    def holds(s, facts, claim, patience=1):
        """What has not been decided is asked again only with more patience."""
        r = s.known(facts, claim)
        if r is not None: return r is not False
        key = facts, claim
        if s.memo.get(key, 0) >= patience: return False
        r = s.ask(facts, [claim], patience=patience)[0]
        if r == "unknown": s.memo[key] = patience
        return r == "unsat"

    def which_fail(s, facts, claims, guesses=()):
        """Which of the claims are not true wherever the facts hold? Those that are only guesses are given up quickly."""
        r = [(c, s.known(facts, c)) for c in claims]; left, failed = [c for c, k in r if k is None], [c for c, k in r if k is False]
        while left:
            r, true = s.ask(facts, left, want="claims", patience=0.3) if len(left) > 1 else ("unknown", None)
            if r == "unsat": return failed
            bad = [c for c, v in zip(left, true) if not v] if r == "sat" else []
            if not bad: return failed + [c for c in left if not s.holds(facts, c, 0.1 if c in guesses else 1)]      # not decided in time: one by one
            failed += bad; left = [c for c, v in zip(left, true) if v]
        return failed

    def reasons(s, facts, claim, new=lambda r: r):
        """Facts that are enough for the claim, with as few as possible of those that `new` gives; or None if they are not."""
        have = as_set(facts); best = lambda: min((r for r in s.enough.get(claim, ()) if r <= have), key=lambda r: (len(new(r)), len(r)), default=None)
        r = best()
        if r is None:
            if s.ask(facts, [claim], patience=4)[0] != "unsat": return None
            r = best()
        if new(r):                                               # without any new ones?
            there = set(new(have))
            if s.holds(tuple(f for f in facts if f not in there), claim, 0.05): return best()
        for f in new(r):                                         # or with fewer
            if f in r and s.holds(tuple(g for g in facts if g in r and g is not f), claim, 0.1): r = best()
        return r

    def relation(s, facts, y, c, t, patience=1): return s.holds(facts, ("fits", y, c, t), patience)

    def why_not_more(s, facts, less, more, patience=1):
        """One number of cycles is never larger than the other: the relations between single values from which
        that follows, each as ("fits", y, c, t). Or None, if it is not found to be so. With no patience: only if that is known already."""
        for r in s.why.get((less, more), ()):
            if all(s.known(facts, c) not in (None, False) for c in r): return r
        key = facts, less, more, "time"
        if s.memo.get(key, 0) >= patience: return None
        ys, ts = list(dict.fromkeys(v for _, v in less[1])), list(dict.fromkeys(v for _, v in more[1]))
        name = {v.id: "t%d" % i for i, v in enumerate(dict.fromkeys(ys + ts))}; z = s.numbers
        def linear(rels):
            w = lambda v: str(v) if isinstance(v, int) else name[v.id]
            total = lambda p: "(+ %d %s)" % (p[0], " ".join("(* %d %s)" % (k, w(v)) for k, v in p[1])) if p[1] else str(p[0])
            z.say("(push)\n" + "".join("(declare-const %s Int)\n(assert (>= %s 0))\n" % (n, n) for n in name.values())
                  + "".join("(assert (! (<= (+ %s %d) %s) :named r%d))\n" % (w(y), c, w(t), i) for i, (_, y, c, t) in enumerate(rels))
                  + "(assert (> %s %s))" % (total(less), total(more)))
            out = None
            if z.check(2000) == "unsat": z.say("(get-unsat-core)"); out = [rels[int(r[1:])] for r in z.hear().strip("()").split()]
            z.say("(pop)")
            return out
        rels = []; s.asked += 1
        for y in ys:
            for t in ts:
                if y is t: continue
                for c in (1, 0):
                    if s.relation(facts, y, c, t, patience): rels.append(("fits", y, c, t)); break
        r = linear(rels)
        if r is None:
            rels += [("fits", 0, 1, t) for t in ts if s.relation(facts, 0, 1, t, patience)]; r = linear(rels)
        if r is None:
            rels += [("fits", y, 0, n) for y, n in ((y, s.most(facts, y, patience / 2)) for y in ys) if n < M32 - 1]; r = linear(rels)
        if r is None and s.never and s.holds(facts, s.never): r = [s.never]      # what is known contradicts itself
        if r is None: s.memo[key] = patience
        elif all(s.holds(facts, c, 4) for c in r): s.why.setdefault((less, more), []).append(r)
        return r

    def not_more(s, facts, less, more, patience=1): return s.why_not_more(facts, less, more, patience) is not None

    def most(s, facts, v, patience=0.5):
        """The largest number that `v` can be."""
        if v.k == "num": return v.f
        key = facts, v, "most"; known = s.memo.get(key)
        if known and (known[0] < M32 - 1 or known[1] >= patience): return known[0]
        low, high = -1, M32 - 1
        while low < high:
            # a try near what is known, then halves
            mid = (low + 1) * 2 + 1 if high == M32 - 1 and (low + 1) * 2 + 1 < high else (low + high + 1) // 2 if low + 1 < high else high
            mid = min(mid, high)
            r, n = s.ask(facts, [("fits", max(mid, 0), 0, v)], so=True, want=v, patience=patience)
            if r == "sat": low = max(n, mid)
            elif r == "unsat": high = mid - 1
            else: low = high = M32 - 1
            if high < 0: break
        s.memo[key] = high, patience
        return high


def keep(sets, new, better):
    """Of sets of facts, only the best ones."""
    if any(better(r, new) for r in sets): return
    sets[:] = [r for r in sets if not better(new, r)] + [new]


def truths(text):
    """z3's list of pairs, a term and its value: whether each value is `true`."""
    out, depth, pair = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
            if depth == 2: pair = ""
        if depth >= 2: pair += ch
        if ch == ")":
            if depth == 2: out.append(pair[:-1].split()[-1] == "true")
            depth -= 1
    return out
