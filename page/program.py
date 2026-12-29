"""program.py <guard.bin> <folder with the wrong versions> <out.js>: the controller's machine code as a table
that the page can carry out. What each instruction does, and what it costs, comes from the definitions in
antt/src, so the page runs what the proof is about."""
import json, os, re, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "../check/meaning"))
import translate
src = os.path.join(here, "../antt/src/")
D = translate.load([src + "Instr.antt", src + "Meaning.antt"])
BASE = 0x20080000

def row(pc, code):
    """what it does, then what the timing rule asks of it: the register that it loads, those that it needs,
    1 if it is a jump or branch that costs a cycle however it goes (2: only if it goes), its size, its division"""
    m = D["meaning"](pc, code); on = pc + D["size"](code); to = (pc + D["distance"](code)) % 2 ** 32
    arg = lambda a: ["r", a[1]] if a[0] == "reg" else ["n", a[1]]
    op = {"compute": lambda: ["=", m[1], m[2][0], *arg(m[3]), *arg(m[4])],
          "load": lambda: ["<", m[1], m[2], m[3][0], m[4], m[5]],
          "store": lambda: [">", m[1], m[2], m[3], m[4]],
          "branch": lambda: ["?", m[1][0], int(m[2]), m[3], m[4], to - BASE],
          "jump": lambda: ["!", m[1], to - BASE]}[m[0]]()
    turns = 1 if D["always_jumps"](code) or D["may_jump"](code) and D["backward"](code) else 2 if D["may_jump"](code) else 0
    return [on, D["loads"](code), D["needs1"](code), D["needs2"](code), turns, D["divides"](code)] + op

def table(image, only=None):
    """the instructions that can be reached from the first one"""
    half = lambda a: image[a - BASE] | image[a - BASE + 1] << 8
    out, todo = {}, [BASE]
    while todo:
        pc = todo.pop()
        if pc in out: continue
        code = half(pc)
        if D["wide"](code): code |= half(pc + 2) << 16
        assert D["supported"](code), hex(pc)
        out[pc] = r = row(pc, code)
        if r[6] == "?": todo += [r[0], r[11] + BASE]
        elif r[6] == "!": todo += [r[8] + BASE]
        else: todo += [r[0]]
    return out

right = table(open(sys.argv[1], "rb").read())
data = {"right": right}
for n in ("late", "deaf", "button", "order", "forgets"):
    t = table(open("%s/%s.bin" % (sys.argv[2], n), "rb").read())
    assert t.keys() == right.keys()
    data[n] = {pc: r for pc, r in t.items() if r != right[pc]}            # only what is different
print(len(right), "instructions;", {n: [hex(k) for k in t] for n, t in data.items() if n != "right"})
print(sorted({r[8] for r in right.values() if r[6] == "="}), sorted({r[9] for r in right.values() if r[6] == "<"}), sorted({r[7] for r in right.values() if r[6] == "?"}))
short = lambda t: {format(pc - BASE, "x"): [r[0] - BASE] + r[1:] for pc, r in sorted(t.items())}
text = json.dumps({n: short(t) for n, t in data.items()}, separators=(",", ":"))
open(sys.argv[3], "w", newline="\n").write("const PROGRAMS = " + re.sub(r'"([0-9a-f]+)":\[', r'\n"\1":[', text) + ";\n")
