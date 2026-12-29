"""Turns the definitions of an AnTT file into Python functions, so that what is compared with the chip
is what the proofs say, and not a second description. It knows just as much of the language as
Instr.antt and Meaning.antt use, and stops at anything else.

    names = translate.load(["antt/src/Instr.antt", "antt/src/Meaning.antt"])
    names["meaning"](pc, code)

A constructor becomes a tuple with its name in front: ("compute", rd, ("add",), ("reg", 5), ("num", 1))."""
import re

TOKEN = re.compile(r"\s*(?:(0x[0-9a-fA-F]+|0b[01]+|\d+)|([A-Za-z_][A-Za-z_0-9?']*(?:\.\d+)?)|(\|\||&&|[-+*/%^()\[\],=:∷→×]))")
LEVELS = [["∷"], ["||"], ["&&"], ["+", "-"], ["*", "/", "%"], ["^"]]
RIGHT = {"∷", "||", "&&", "^"}


def tokens(text):
    out, at = [], 0
    text = text.rstrip()
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m: raise SyntaxError("cannot read: " + text[at:at + 60])
        out.append(("n", int(m[1], 0)) if m[1] else ("w", m[2]) if m[2] else ("s", m[3]))
        at = m.end()
    return out


class Reader:
    def __init__(self, toks, constructors, functions):
        self.t, self.i, self.c, self.f = toks, 0, constructors, functions

    def peek(self): return self.t[self.i] if self.i < len(self.t) else ("end", None)

    def take(self, want=None):
        t = self.peek(); self.i += 1
        if want is not None and t[1] != want: raise SyntaxError("expected %r, found %r" % (want, t))
        return t

    def expr(self, bound):
        if self.peek() == ("w", "let"):
            self.take(); name = self.take()[1]; self.take("=")
            value = self.expr(bound); self.take("in")
            return "(lambda %s: %s)(%s)" % (name, self.expr(bound | {name}), value)
        return self.level(0, bound)

    def level(self, n, bound):
        if n == len(LEVELS): return self.apply(bound)
        left = self.level(n + 1, bound)
        while self.peek()[0] == "s" and self.peek()[1] in LEVELS[n]:
            op = self.take()[1]
            right = self.level(n if op in RIGHT else n + 1, bound)
            left = {"∷": "[%s] + %s", "||": "(%s or %s)", "&&": "(%s and %s)", "+": "(%s + %s)", "-": "_minus(%s, %s)",
                    "*": "(%s * %s)", "/": "_div(%s, %s)", "%": "_mod(%s, %s)", "^": "(%s ** %s)"}[op] % (left, right)
        return left

    def starts(self):
        k, v = self.peek()
        return k == "n" or k == "w" and v not in ("in", "let") or k == "s" and v in "(["

    def apply(self, bound):
        k, v = self.peek()
        if k == "w" and v not in bound:
            self.take()
            args = []
            n = self.c.get(v, self.f.get(v))
            if n is None: raise SyntaxError("unknown name " + v)
            while len(args) < n and self.starts(): args.append(self.atom(bound))
            if len(args) != n: raise SyntaxError("%s wants %d things" % (v, n))
            if v == "cond": return "(%s if %s else %s)" % (args[1], args[0], args[2])
            if v in self.c: return "(%s,)" % ", ".join([repr(v)] + args)
            return "%s(%s)" % (v, ", ".join(args)) if n else v
        return self.atom(bound)

    def atom(self, bound):
        k, v = self.take()
        if k == "n": return str(v)
        if k == "w":
            base = v.split(".")[0]
            if base in bound: return base + "".join("[%s]" % p for p in v.split(".")[1:])
            if self.c.get(v) == 0: return "(%r,)" % v
            if self.f.get(v) == 0: return v
            raise SyntaxError("cannot stand here: " + v)
        if v == "(":
            e = self.expr(bound)
            if self.peek()[1] == ",":
                parts = [e]
                while self.peek()[1] == ",": self.take(); parts.append(self.expr(bound))
                self.take(")"); return "(%s)" % ", ".join(parts)
            self.take(")"); return e
        if v == "[":
            parts = []
            while self.peek()[1] != "]":
                parts.append(self.expr(bound))
                if self.peek()[1] == ",": self.take()
            self.take("]"); return "[%s]" % ", ".join(parts)
        raise SyntaxError("unexpected %r" % v)

    def pattern(self, place, tests, names):
        k, v = self.take()
        if k == "w" and v in self.c:
            tests.append("%s[0] == %r" % (place, v))
            if self.c[v]: raise SyntaxError("needs brackets: " + v)
        elif k == "w": names[v] = place
        elif v == "[": self.take("]"); tests.append("%s == []" % place)
        elif v == "(":
            k, v = self.take()
            if v in self.c:
                tests.append("%s[0] == %r" % (place, v))
                for i in range(self.c[v]): self.pattern("%s[%d]" % (place, i + 1), tests, names)
            else:
                self.take("∷"); tests.append("%s != []" % place)
                names[v] = place + "[0]"; names[self.take()[1]] = place + "[1:]"
            self.take(")")
        else: raise SyntaxError("pattern %r" % v)


BASE = {"cond": 3, "eqb": 2, "ltb": 2, "leb": 2, "not": 1, "true": 0, "false": 0, "bit_and": 2, "bit_or": 2, "bit_xor": 2,
        "bit_not": 2}


def load(files, change=None):
    names = {
        "eqb": lambda a, b: a == b, "ltb": lambda a, b: a < b, "leb": lambda a, b: a <= b, "true": True, "false": False,
        "bit_and": lambda a, b: a & b, "bit_or": lambda a, b: a | b, "bit_xor": lambda a, b: a ^ b,
        "bit_not": lambda w, a: a % 2 ** w ^ 2 ** w - 1,
        "_minus": lambda a, b: max(a - b, 0), "_div": lambda a, b: a // b if b else 0, "_mod": lambda a, b: a % b if b else a}
    constructors, functions = {"none": 0, "some": 1}, dict(BASE)
    for file in files:
        text = open(file, encoding="utf-8").read()
        if change: text = change(file, text)
        text = re.sub(r"--.*", "", text)
        parts, now = [], []
        for line in text.split("\n"):                   # a declaration begins at the margin
            if line.strip() and not line[0].isspace(): parts.append(now); now = []
            now.append(line)
        parts.append(now)
        clauses = {}
        for part in parts:
            whole = "\n".join(part).strip()
            if not whole or whole.startswith("from "): continue
            if re.match(r"(pub )?data ", whole):
                for line in whole.split("\n")[1:]:
                    if not line.strip(): continue
                    who, kind = line.split(":", 1)
                    # how many things a constructor takes: the arrows, or the names in the brackets
                    n = sum(len(g.split(":")[0].split()) for g in re.findall(r"\(([^()]*:[^()]*)\)", kind))
                    n += len([x for x in re.sub(r"\([^()]*\)", "", kind).split("→") if x.strip()]) - 1
                    for c in who.split(): constructors[c] = n
                continue
            if re.match(r"((abbrev|unfoldable) )?(pub )?[\w?']+ :", whole): continue      # a type
            name = whole.split()[0]
            clauses.setdefault(name, []).append(tokens(whole[len(name):]))
        for name, list_ in clauses.items():             # how many things each function takes
            r = Reader(list_[0], constructors, {}); n = 0
            while r.peek()[1] != "=": r.pattern("_", [], {}); n += 1
            functions[name] = n
        for name, list_ in clauses.items():
            n = functions[name]; src = "def %s(%s):\n" % (name, ", ".join("_%d" % i for i in range(n)))
            for toks in list_:
                r = Reader(toks, constructors, functions); tests, bound = [], {}
                for i in range(n): r.pattern("_%d" % i, tests, bound)
                r.take("="); body = r.expr(set(bound))
                if r.peek()[0] != "end": raise SyntaxError("left over in %s: %r" % (name, r.t[r.i:r.i + 5]))
                head = "(lambda %s: %s)(%s)" % (", ".join(bound), body, ", ".join(bound.values())) if bound else body
                src += "    if %s: return %s\n" % (" and ".join(tests) or "True", head)
            src += "    raise ValueError(%r)\n" % name
            exec(src, names)
            if n == 0: names[name] = names[name]()
    return names
