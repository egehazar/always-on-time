"""find_all.py <how many at once> [file ...]: the finder on all functions in list.txt, or on those of some files. Writes the
proofs to /b/functions/src, wrong ones to /b/functions/wrong/src, and the table to /b/functions/table.md. The same
programs always give the same: so all of it can be compared with what is here. Runs in the container ontime-chip."""
import os, re, sys, signal, time
if os.environ.get("PYTHONHASHSEED") != "0":
    os.execve(sys.executable, [sys.executable, "-P", "-s", os.path.abspath(__file__), *sys.argv[1:]], {**os.environ, "PYTHONHASHSEED": "0"})
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "find"))
OUT = "/b/functions"
LATE = 240                                                       # seconds for one function
WRONG = ["Crc32", "Checksum", "Small", "State", "Floats", "Aes", "Sha1", "MotorControl", "TacleBsort"]      # of these, also proofs of one cycle less


def listed():
    files = {}
    for l in open(os.path.join(HERE, "list.txt"), encoding="utf-8"):
        if l.strip() and l[0] != "#": file, program, calls, todo, what = [x.strip() for x in l.split("|", 4)]; files.setdefault(file, []).append((program, int(calls), todo, what))
    return files


def work(job):
    """One file: its functions, their proofs, and what the simulated chip says."""
    file, all_ = job
    from function import Program, NoAnswer
    from find import look, no_answer
    import measure, write
    class Late(Exception): pass
    def late(*a): raise Late("it takes too long")
    signal.signal(signal.SIGALRM, late)
    p = Program("%s/%s.elf" % (OUT, all_[0][0]), [todo.partition(":")[0].strip() for _, _, todo, _ in all_]); done, rows, said = [], [], []
    for _, calls, todo, what in all_:
        name, _, given = todo.partition(":"); t = time.time(); signal.alarm(LATE)
        try: f = look(p, name, [c for c in given.split(";") if c.strip()], False)
        except (NoAnswer, Late) as e: f = None; why = str(e)
        signal.alarm(0)
        if f is None or f.wrong: said.append("%s: NO ANSWER: %s" % (name, why if f is None else no_answer(f))); continue
        done.append(f); seen = "–"
        if calls:
            _, (slow, limit, _), above = measure.compared(f, calls=calls)
            seen = "{:,}".format(slow) + (" of {:,}".format(limit) if f.limit[1] else "")
            if above: said.append("%s: TOO SLOW: %d calls take longer than its limit" % (name, len(above)))
        rows.append((name, re.sub(r"\d{4,}", lambda m: "{:,}".format(int(m[0])), f.limit_text()), seen, what)); said.append("%s: at most %s cycles; seen: %s; %.0f s" % (name, f.limit_text(), seen, time.time() - t))
    text = write.module(p, done, "%s: written by find/, checked by AnTT." % file)
    wrong = None
    if file in WRONG:
        for f in done: f.first.most = f.first.most[0] - 1, f.first.most[1]; f.limit = f.limit[0] - 1, f.limit[1]; f.check()
        if all(f.wrong for f in done): wrong = write.module(p, done, "%s, with one cycle less for each function. AnTT must refuse it." % file)
        else: said.append("NOT WRONG: with one cycle less it would still be true")
    if file == "Crc32":                                          # and one with an instruction that takes longer: a shift becomes a division
        shift, division = "0x5713, 0x45,", "0x5733, 0x2c5,"; assert text.count(shift) == 1; wrong = wrong, "-- Crc32, with a division in place of a shift. AnTT must refuse it.\n" + text.replace(shift, division).split("\n", 1)[1]
    return file, text, wrong, rows, said


def main():
    from multiprocessing import get_context
    files = listed(); only = sys.argv[2:]; todo = {k: v for k, v in files.items() if not only or k in only}
    order = ["TacleLudcmp", "Filters", "Aes", "TacleFir2dim", "TacleFilterbank", "TacleLms", "TacleSt", "MotorControl"]      # the slow ones first
    jobs = sorted(todo.items(), key=lambda j: order.index(j[0]) if j[0] in order else 99); rows, bad = {}, 0
    for d in ("src", "wrong/src"): os.makedirs(os.path.join(OUT, d), exist_ok=True)
    def put(path, text):
        with open(os.path.join(OUT, path), "w", encoding="utf-8", newline="\n") as h: h.write(text)
    with get_context("spawn").Pool(int(sys.argv[1]), maxtasksperchild=1) as pool:
        for file, text, wrong, r, said in pool.imap_unordered(work, jobs):
            rows[file] = r; put("src/%s.antt" % file, text)
            for name, t in zip((file, "Slower"), wrong if isinstance(wrong, tuple) else (wrong,)):
                if t: put("wrong/src/%s.antt" % name, t)
            for s in said: print("%-20s %s" % (file, s), flush=True); bad += ":" in s and s.split(": ")[1].startswith(("NO ANSWER", "TOO SLOW")) or s.startswith("NOT")
    if only: sys.exit(bad > 0)
    put("src/Lib.antt", "-- The longest time of each function in functions/list.txt, proved. Written by functions/find_all.py.\n" + "".join("pub mod %s\n" % f for f in files))
    put("wrong/src/Lib.antt", "".join("pub mod %s\n" % f for f in WRONG + ["Slower"]))
    put("wrong/antt-project.json", open(os.path.join(HERE, "antt-project.json")).read().replace('"../antt"', '"/p/antt"'))
    head = "| function | what it does | proved limit, in cycles | the slowest simulated call |\n|---|---|---|---|\n"
    put("table.md", head + "".join("| [`%s`](src/%s.antt) | %s | %s | %s |\n" % (n, f, what, limit, seen) for f in files for n, limit, seen, what in rows.get(f, [])))
    print("%d functions in %d files%s" % (sum(map(len, rows.values())), len(files), ", %d lines that are not right" % bad if bad else "")); sys.exit(bad > 0)


if __name__ == "__main__": main()
