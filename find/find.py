"""find.py <program.elf> <where the AnTT file goes, or -> [--details] [--measure <calls>] [--through] <function: condition; condition ...>...

--measure: also calls each function so many times on the simulated chip, with random arguments and memory.
--details: also says how large the proof is, and how long the search took.
--through: follows every call, with what is known at that call. Without it, each function that is called is proved once,
and counts with its longest time; if there is no answer in this way, the calls are followed after all."""
import os, sys
if os.environ.get("PYTHONHASHSEED") != "0":                      # so that sets have the same order in every run, and the same comes out
    os.execve(sys.executable, [sys.executable, "-P", "-s", os.path.abspath(__file__), *sys.argv[1:]], {**os.environ, "PYTHONHASHSEED": "0"})
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from function import *
import measure, write


def look(p, name, given, through):
    try: return Function(p, name, given, through=through)
    except NoAnswer as e:
        if through or not p.proved: raise
        print("%-14s no answer with a proof for each function that it calls: %s" % (name, e), flush=True)
        return Function(p, name, given, through=True)


def no_answer(f): return "I cannot show %s" % " or ".join(dict.fromkeys(show_fact(w[2]) if w[0] == "so" else "that the times add up" for w in f.wrong))


def main():
    through, details = "--through" in sys.argv, "--details" in sys.argv; elf, out, *todo = [a for a in sys.argv[1:] if a not in ("--through", "--details")]; calls = 0
    if todo and todo[0] == "--measure": calls = int(todo[1]); todo = todo[2:]
    p = Program(elf, [t.partition(":")[0].strip() for t in todo]); done = []
    for t in todo:
        name, _, given = t.partition(":")
        try: f = look(p, name.strip(), [c for c in given.split(";") if c.strip()], through)
        except NoAnswer as e: print("%-14s NO ANSWER: %s" % (name.strip(), e)); continue
        if f.wrong: print("%-14s NO ANSWER: %s" % (name, no_answer(f))); continue
        done.append(f)
        print("%-14s at most %s cycles" % (name, f.limit_text()))
        if details: print("%-14s (%d stops, %d tasks, %d of them different, %d steps far, %.1f s)" % ("", len(f.stops), f.all, len(f.tasks), f.reach, f.seconds))
        for g in f.callees: print("   %s%s: at most %s" % (g.name, g.for_what(), g.limit_text()))
        if calls:
            closest, slowest, above = measure.compared(f, calls=calls)
            print("%-14s %d simulated calls: the slowest took %d cycles, %d were allowed" % ("", calls, *slowest[:2]))
            if closest[:2] != slowest[:2]: print("%-14s the closest to its limit took %d of %d" % ("", *closest[:2]))
            if above: print("%-14s TOO SLOW: %d calls took longer than its limit" % ("", len(above)))
    if out != "-":
        with open(out, "w", encoding="utf-8", newline="\n") as h: h.write(write.module(p, done, "Written by the finder; checked by AnTT."))


if __name__ == "__main__": main()
