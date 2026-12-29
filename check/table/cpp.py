"""cpp.py <Instr.antt>: the definitions in that file as C++ functions, just as they stand there, for table.cpp. The
reader is the one that check/meaning uses."""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "meaning"))
import translate as T


class Cpp(T.Reader):
    def expr(self, bound):
        if self.peek() != ("w", "let"): return self.level(0, bound)
        self.take(); name = self.take()[1]; self.take("=")
        value = self.expr(bound); self.take("in")
        return "[&](auto %s) { return %s; }(%s)" % (name, self.expr(bound | {name}), value)

    def level(self, n, bound):
        if n == len(T.LEVELS): return self.apply(bound)
        left = self.level(n + 1, bound)
        while self.peek()[0] == "s" and self.peek()[1] in T.LEVELS[n]:
            op = self.take()[1]
            right = self.level(n if op in T.RIGHT else n + 1, bound)
            left = {"||": "(%s || %s)", "&&": "(%s && %s)", "+": "plus(%s, %s)", "-": "minus(%s, %s)", "*": "times(%s, %s)",
                    "/": "(%s / %s)", "%": "(%s %% %s)", "^": "power(%s, %s)"}[op] % (left, right)
        return left

    def apply(self, bound):
        form = {"cond": "(%s ? %s : %s)", "eqb": "(%s == %s)", "ltb": "(%s < %s)", "leb": "(%s <= %s)", "not": "(!%s)"}.get(self.peek()[1])
        if not form: return super().apply(bound)
        self.take(); return form % tuple(self.atom(bound) for _ in range(form.count("%s")))

    def atom(self, bound):
        kind, value = self.peek()
        if kind == "w" and value in ("true", "false"): return self.take()[1]
        if kind == "s": self.take("("); inside = self.expr(bound); self.take(")"); return "(%s)" % inside
        return "N(%s)" % super().atom(bound) if kind == "n" else super().atom(bound)


functions = dict(T.BASE); kinds = {}
for whole in T.declarations(open(sys.argv[1], encoding="utf-8").read()):
    typed = re.match(r"unfoldable pub (\w+) :(.*)", whole, re.S)
    if typed: kinds[typed[1]] = {"ℕ": "N", "Bool": "bool"}[typed[2].split("→")[-1].strip()]; continue
    name, rest = whole.split(None, 1); reader = Cpp(T.tokens(rest), {}, functions); names = []
    while reader.peek()[1] != "=": names.append(reader.take()[1])
    reader.take("="); body = reader.expr(set(names)); functions[name] = len(names)
    if reader.peek()[0] != "end": raise SyntaxError("left over in " + name)
    print("static inline %s %s(%s) { return %s; }" % (kinds[name], name, ", ".join("N " + n for n in names), body))
