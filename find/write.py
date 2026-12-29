"""Writes what the finder has found as an AnTT file, for AnTT to check."""
import re
from function import *


def number(n): return str(n) if n < 1000 else hex(n)


def value(v, top=False):
    """A value in the words of Short.antt; in brackets, unless it stands alone."""
    if v.k == "num": t = "num %s" % number(v.f)
    elif v.k == "the":
        k = v.f[0]
        t = {"register": "x %s", "noted": "at_call %s", "loaded": "loaded %s", "held": "ram %s"}[k] % " ".join(number(i) for i in v.f[1:])
    elif v.k == "app": t = "%s %s %s" % (v.f, value(v.a[0]), value(v.a[1]))
    else: t = "%s %s" % ({"eq": "if_equal", "ltu": "if_less", "lt": "if_less_signed"}[v.f], " ".join(value(x) for x in v.a))
    return t if top else "(%s)" % t


def fact_(f):
    return "%s %s %s" % ({("eq", True): "same", ("eq", False): "differ", ("ltu", True): "less", ("ltu", False): "at_least",
                          ("lt", True): "less_signed", ("lt", False): "at_least_signed"}[f[0], f[3]], value(f[1]), value(f[2]))


def listing(items, indent, one_line=100):
    """[a, b, c], on one line if there is room."""
    items = list(items); t = "[ %s ]" % ", ".join(items) if items else "[]"
    if len(t) + indent <= one_line and "\n" not in t: return t
    return "[\n%s%s ]" % (" " * indent, (",\n" + " " * indent).join(items))


def time_(t): return "time %d %s" % (t[0], listing(["(%d, %s)" % (k, value(v, True)) for k, v in t[1]], 0, 10 ** 9))


def regs_(regs, indent):
    """The registers of a stop: first those that are as at the call."""
    items = list(regs.items()); own = []
    while items and items[0][1] is the("noted", items[0][0]): own.append(items.pop(0)[0])
    rest = listing(["(%d, %s)" % (a, value(v, True)) for a, v in items], indent)
    return rest if not own else "as_noted %s%s" % (listing(map(str, own), indent, 10 ** 9), "" if not items else "\n%s++ %s" % (" " * (indent - 2), rest))


def stop_(s, indent):
    i = " " * indent; q = s.known
    return ("record {\n%s  at = %s;\n%s  known = record {\n%s    regs = %s;\n%s    mem = %s;\n%s    facts = %s;\n%s    notes = []; age = 0;\n%s  };\n%s  most = %s;\n%s}"
            % (i, hex(s.at), i, i, regs_(q.regs, indent + 6), i, listing(["(%s, %d, %s)" % (hex(a), n, value(v, True)) for a, n, v in q.mem], indent + 6),
               i, listing(map(fact_, q.facts), indent + 6), i, i, i, time_(s.most), i))


def task_(t):
    facts = listing(map(fact_, t[1]), 6)
    if t[0] == "so": return "so %s\n    (%s)" % (facts, fact_(t[2]))
    return "soon %s\n    (%s) (%s)" % (facts, time_(t[2]), time_(t[3]))


# What a file can bring in, from which module; `needed` takes only what the text uses.
USE = """
Prim.Native.Nat: ℕ ◌%◌ ◌*◌ ◌+◌ ◌-◌ ◌/◌ ◌<◌ ◌≤◌
native.Bits: bit_and-le_right
native.Bool: eqb leb ltb
ontime.Calls: AllReturn Regs_at Returns
ontime.Digits: binary_digits halved smaller up_to_32
ontime.Function: ReturnsInTime Tables_at Words_at all_tasks as_noted called callee calling for_data for_time lies_in_memory on_time returns to_return
ontime.Meaning: apply extend passes signed
ontime.Rule: Memory memory_of
ontime.Runs: State bytes
ontime.Short: num x at_call loaded ram add sub and_ or_ xor_ andn orn xnor sll srl sra slt sltu mul mulhu divu remu minu maxu min_ max_ sh1add sh2add sh3add bset bclr binv bext rol ror sext_b sext_h zext_b zext_h mulh mulhsu div_ rem_ clz ctz cpop rev8 orc_b some_bits pack packh if_equal if_less if_less_signed same differ less at_least less_signed at_least_signed time so soon short
ontime.Symbolic: AllHold Cases Fact Holds Marks eval following
ontime.Timed: AllSolved Callee Solved Span Stop Task counting each_once total worth
std.Bool: Bool cond false ◌&&◌
std.List: List [] ◌++◌ ◌∷◌
std.Option: Option none some
std.Path: refl ◌≡◌
"""


def lines(words, indent, width=104):
    out, line = [], ""
    for w in words:
        if len(line) + len(w) + 2 > width - indent: out.append(line); line = ""
        line += ("" if not line else " ") + w + ","
    return ("\n" + " " * indent).join(out + [line.rstrip(",")])


def needed(text):
    """The `use` lines for a text."""
    text = re.sub(r"--.*", "", text); words = set(re.findall(r"[^\s()\[\],;]+", text)); words |= {w.split(".")[0] for w in words}; out = []
    if "[" in text: words |= {"[]", "∷"}
    for l in USE.strip().splitlines():
        module, _, names = l.partition(": ")
        mine = [n for n in names.split() if n.strip("◌") in words or n == "List" and "∷" in words]
        if mine: t = "from %s use %s" % (module, ", ".join(mine)); out.append(t if len(t) <= 104 else "from %s use\n    %s" % (module, lines(mine, 4)))
    return "\n".join(out) + "\n"


def program_(p):
    return """-- The finished program, as the compiler left it, from address %(at)s on.
unfoldable pub image : List ℕ
image = [
  %(image)s ]

unfoldable pub program : Memory
program = memory_of %(at)s image

-- How long a device can keep the processor waiting at each access, by its address.
unfoldable pub patience : ℕ → ℕ
patience a = cond (ltb a 0x60000000) (cond (leb 0x400a0000 a && ltb a 0x400a8000) 64 8) 0
""" % dict(at=hex(p.base), image=lines(map(hex, p.image), 2))


def marks_(f):
    """What the path follower is told about this function's code."""
    slow = {pc: k for pc, k in f.slow.items() if k}; s, where, c = "0", "for_data", "none"
    for pc, k in sorted(slow.items(), reverse=True): s = "cond (eqb pc %s) %d (%s)" % (hex(pc), k, s)
    for pc, (b, l) in sorted(f.regions.items(), reverse=True):
        if (b, l) != (LOW, END - LOW): where = "cond (eqb pc %s) (%s, %d) (%s)" % (hex(pc), hex(b), l, where)
    for pc, (reg, first, step, count) in sorted(f.cases.items(), reverse=True):
        c = "cond (eqb pc %s) (some (record { reg = %d; first = %s; step = %d; count = %d })) (%s)" % (hex(pc), reg, hex(first), step, count, c)
    return """unfoldable %(n)s_marks : Marks
%(n)s_marks =
    for_time patience (λ pc. %(s)s)
      (λ pc. %(where)s)
      (λ pc. %(c)s)
""" % dict(n=f.label, s=s, where=where, c=c)


def given_(f):
    """What is given at the call, as AnTT reads it; and names for its parts, for the proofs."""
    g = f.given; first = ["(s.reg %d ≡ %s)" % (r, hex(n)) for r, n in f.regs] + (["Tables_at %s_tables s" % f.label] if f.words else [])
    all_ = first + [a if a.startswith("(") and "×" not in a or a.startswith("lies") else "(%s)" % a for a in g.antt]
    def part(i): return "g.%d" % i if len(all_) > 1 else "g"      # (for AnTT, A × B × C has three parts, not two)
    mine = [part(i) for i in range(len(f.regs))]; paths = mine + [part(p[0] + len(first)) + "".join(".%d" % k for k in p[1:]) for p in g.parts]
    return " × ".join(all_) if all_ else "Unit", paths, "".join("(%s, " % x for x in mine) + "tt" + ")" * len(mine), part(len(first) - 1) if f.words else "tt"


def digits_in(v):
    """Is it the number of binary digits of something? Then of what."""
    return v.a[1].a[0] if v.k == "app" and v.f == "sub" and v.a[0] is num(32) and v.a[1].k == "app" and v.a[1].f == "clz" else None


def sizes(vs):
    """What the names in some values can stand for: a register holds 32 bits; and that a number cut short by a mask is no larger than the mask."""
    out = []; seen = set()
    def go(v):
        if v.id in seen: return
        seen.add(v.id)
        for a in v.a or (): go(a)
        if v.k == "the" and v.f[0] in ("register", "noted"): out.append("s.%s %d" % ({"register": "reg", "noted": "noted"}[v.f[0]], v.f[1]))
        elif v.k == "the" and v.f[0] == "held": out.append("s.ram %d %d %s" % (v.f[1], v.f[2], number(v.f[3])))
        elif v.k == "app" and v.f == "and_" and v.a[1].k == "num": out.append("bit_and-le_right (eval ρ %s) %s" % (value(v.a[0]), number(v.a[1].f)))
    for v in vs: go(v)
    return out


def proof_(f, t):
    """How AnTT finds the proof of a task: by itself, from how large the names can be, and from a few facts about binary digits."""
    of = lambda facts: [v for c in facts for v in c[1:3]]
    if t[0] == "so": hints = sizes(of(t[1]) + of([t[2]])); return "grind_qf (%s)" % ", ".join(hints) if hints else "grind_qf"
    known = sizes(of(t[1]) + [v for s in t[2:4] for _, v in s[1]])
    less, more = ([d for _, v in s[1] for d in [digits_in(v)] if d is not None] for s in t[2:4]); z = f.s.z; hints = []
    for a in dict.fromkeys(more):
        for b in dict.fromkeys(less):
            if a is b: continue
            here = "(eval ρ %s) (eval ρ %s)" % (value(a), value(b))
            if z.holds(t[1], ("fits", b, 0, app("srl", a, num(1)))) and z.holds(t[1], ("fits", 1, 0, a)): hints.append("halved %s (grind_qf) (grind_qf) (grind_qf)" % here)
            elif z.holds(t[1], ("fits", b, 0, a)): hints.append("smaller %s (grind_qf) (grind_qf)" % here)
    hints += ["up_to_32 (eval ρ %s)" % value(a) for a in dict.fromkeys(less + more)] + known
    return "grind_qf (%s)" % ", ".join(hints) if hints else "grind_qf"


def function_(f, asked):
    n, q = f.label, f.first
    fuel = f.longest() + 2; regs = listing(["(%d, %s)" % (r, hex(k)) for r, k in f.regs], 4)
    facts, most = listing(map(fact_, q.known.facts), 2), time_(q.most)
    tables = "[]" if not f.words else n + "_tables"; cells = listing(["(%s, %d)" % (hex(a), k) for a, k in f.cells()], 4)
    parts = listing(["(%s, %d)" % (hex(b), l) for b, l in f.parts], 4); more = listing(map(str, f.more), 4)
    names = dict(n=n, text=f.limit_text() + (" cycles" if not f.regs else " cycles, with %s at the call" % f.for_what()[2:-1]), entry=hex(f.entry), code=hex(f.program.code.at(f.entry)[0]), regs=regs, facts=facts, most=most, tables=tables, cells=cells,
                 parts=n + "_parts" if len(parts) > 60 else parts, more=more, fuel=fuel, reach=f.reach, stops=listing([stop_(s, 2) for s in f.stops], 2), tasks=listing([task_(t) for t in f.tasks], 2),
                 proofs="\n".join("    (λ ρ s h. %s," % proof_(f, t) for t in f.tasks) + (" " if f.tasks else "    ") + "tt" + ")" * len(f.tasks),
                 calls=listing([g.label + "_callee" for g in f.callees], 4), returned="".join("(%s_returns, " % g.label for g in f.callees) + "tt" + ")" * len(f.callees),
                 those=" ".join(dict.fromkeys(["%s_marks" % n] + ["%s_%s" % (x.label, w) for x in [f] + f.callees for w in ("facts", "most")] + ["%s_tables" % x.label for x in [f] + f.callees if x.words] + ["%s_parts" % x.label for x in [f] + f.callees if len(listing(["(%s, %d)" % (hex(b), l) for b, l in x.parts], 4)) > 60] + ["%s_callee" % g.label for g in f.callees])))
    if f.given.text and f in asked:
        where = ["%s is at %s" % (f.name_of(k, a), hex(a)) for a, k in sorted([(a, 4) for a in f.given.words] + list(f.given.cells.items()))]
        names["text"] += ".\n-- Given at the call: %s%s" % ("; ".join(c.strip() for c in f.given.text), " (%s)" % ", ".join(where) if where else "")
    t = "\n-- %(n)s: at most %(text)s.\n" + marks_(f).replace("%", "%%")
    if f.words: t += """
-- What has to be in memory at the call (tables of the compiler, and what is given about variables): from where on, and the words.
unfoldable pub %s_tables : List (ℕ × List ℕ)
%s_tables = %s
""" % (n, n, listing(["(%s, [ %s ])" % (hex(a), lines(map(hex, l), 4)) for a, l in f.tables()], 2))
    if names["parts"] != parts: t += "\nunfoldable pub %s_parts : List (ℕ × ℕ)\n%s_parts = %s\n" % (n, n, parts)
    t += """
unfoldable pub %(n)s_facts : List Fact
%(n)s_facts = %(facts)s

unfoldable pub %(n)s_most : Span
%(n)s_most = %(most)s

unfoldable pub %(n)s_callee : Callee
%(n)s_callee =
    callee %(entry)s %(code)s %(regs)s %(cells)s %(tables)s %(n)s_facts %(n)s_most %(parts)s %(more)s

unfoldable %(n)s_first : Stop
%(n)s_first =
    called %(entry)s %(regs)s %(cells)s %(tables)s %(n)s_facts %(n)s_most

unfoldable %(n)s_stops : List Stop
%(n)s_stops = %(stops)s

unfoldable %(n)s_calls : List Callee
%(n)s_calls = %(calls)s

unfoldable %(n)s_left : List Task
%(n)s_left = %(tasks)s

%(n)s_these :
    each_once
        (all_tasks program %(n)s_marks (to_return %(reach)d %(n)s_calls %(parts)s %(more)s) %(fuel)d %(n)s_first %(n)s_stops)
      ≡ %(n)s_left
unfolding following counting calling short image program patience for_data %(those)s
  %(n)s_first %(n)s_stops %(n)s_calls %(n)s_left
%(n)s_these = refl

%(n)s_solved : AllSolved %(n)s_left
unfolding %(n)s_left AllSolved Solved AllHold Holds short worth total eval apply passes signed extend
%(n)s_solved =
%(proofs)s

%(n)s_returned : AllReturn program patience %(n)s_calls
unfolding AllReturn %(n)s_calls
%(n)s_returned = %(returned)s

pub %(n)s_returns : Returns program patience %(n)s_callee
unfolding following for_time image program %(n)s_marks %(n)s_callee %(n)s_first
%(n)s_returns =
    returns program %(n)s_marks %(entry)s %(code)s %(regs)s %(reach)d %(fuel)d %(cells)s %(tables)s %(n)s_facts %(n)s_most
      %(parts)s %(more)s %(n)s_calls %(n)s_stops %(n)s_left refl %(n)s_these %(n)s_solved %(n)s_returned
"""
    if f in asked:
        given, paths, stack, there = given_(f)
        limit = " + ".join(([str(f.limit[0])] if f.limit[0] or not f.limit[1] else []) + ["%d * %s" % (k, f.in_words(v)) for k, v in f.limit[1]])
        used = sorted({x for v in [x for fa in q.known.facts for x in fa[1:3]] + [v for _, v in q.most[1]] for x in v.names})
        known = ", ".join(["c.reg %d, c.small %d" % (x[1], x[1]) if x[0] == "noted" else "c.ram %d %s, c.fits %d %s" % (x[1], hex(x[3]), x[1], hex(x[3])) for x in used] + paths + ["up_to_32 (eval ρ %s)" % value(d) for d in dict.fromkeys(digits_in(v) for _, v in q.most[1]) if d is not None])
        grind = "grind_qf (%s)" % known if known else "grind_qf"
        names.update(given=given, limit=limit, stack=stack, there=there, starts=("(" + grind + ", ") * len(q.known.facts) + "tt" + ")" * len(q.known.facts), grind=grind)
        t += """
unfoldable pub %(n)s_given : State → Type 0
%(n)s_given s = %(given)s

unfoldable pub %(n)s_cycles : State → ℕ
%(n)s_cycles s = %(limit)s

pub %(n)s_on_time : ReturnsInTime program patience %(entry)s %(n)s_given %(n)s_cycles
unfolding %(n)s_given %(n)s_cycles Regs_at Tables_at Words_at lies_in_memory short following counting calling AllHold Holds worth
  total eval apply passes signed extend binary_digits %(n)s_callee %(those)s
%(n)s_on_time =
    on_time program %(n)s_marks %(entry)s %(code)s %(n)s_given %(n)s_cycles %(regs)s %(cells)s %(tables)s %(n)s_facts
      %(n)s_most %(parts)s %(more)s %(n)s_returns (λ s. omega)
      λ ρ s c g. (%(stack)s, %(there)s, %(starts)s, %(grind)s)
"""
    return t % names


def in_order(functions, p):
    """The functions and all that they call, each after what it calls; each with a name of its own."""
    out = []
    def go(f):
        if f in out: return
        for g in f.callees: go(g)
        out.append(f)
    for f in functions: go(f)
    taken = set(p.symbols)
    for f in functions + [g for g in out if g not in functions]:
        same = [g for g in functions + out if g.name == f.name]; k = list(dict.fromkeys(map(id, same))).index(id(f)); f.label = f.name.replace(".", "_") + ("" if k == 0 else "_%d" % (k + 1))
        while k and f.label in taken: f.label += "_"
    return out


def module(p, functions, title):
    text = program_(p) + "".join(function_(f, functions) for f in in_order(functions, p))
    return "-- %s\n%s\n%s" % (title, needed(text), text)
