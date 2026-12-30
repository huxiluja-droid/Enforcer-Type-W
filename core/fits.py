"""NSP B behind the trial run (28 Dec 2026): does what happened on the copy fit the code?   May only turn "clean" into a question, never the other way round.
Looks at reading, writing, deleting, sending, settings and starting. It has no opinion on code it cannot cut up (or longer than about 500 words); then nothing changes. When it breaks, that is a question.
Numbers: fits.bin, three small networks, made by nsp/nsp_b.py out. LOW comes from its picking part, not from its test."""
import importlib.util, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
def cutter():
    p = next(x for x in (os.path.join(HERE, "nsp.py"), os.path.join(HERE, "nsp", "nsp.py")) if os.path.exists(x)); s = importlib.util.spec_from_file_location("nsp_cut", p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
N = cutter(); KINDS = ("read", "write", "delete", "send", "settings", "run"); HEAD, MOST = 3, 40; FOLDERS = {".", "logs", "logs/old", "backup", "empty"}


def low(): return json.load(open(os.path.join(HERE, "fits.json"), encoding="utf-8"))["low"]


def ask(r, step):
    """-> (words, marks): the marks say which names in the code cover this file, and how exactly"""
    v, n = step; ids = [N.number("<step " + v + ">"), N.number(N.kind(n)), N.number("<was there>" if n in r["had"] else "<new>")] + list(r["ids"]); m = [0] * len(ids)
    for x, a, _ in r["names"]: m[HEAD + a] = max(m[HEAD + a], N.covers(x, n))
    return ids, m


def questions(code, lang, S, had):
    """-> [(step, (words, marks))]; empty = no opinion. More than MOST different steps: the first MOST, yours before new ones"""
    c = N.cut(code, lang)
    if not c or len(c[0]) + HEAD > N.LONG: return []
    had = {N.clean(h) for h in had}; r = {"ids": c[0], "names": c[1], "had": had}
    L = dict.fromkeys(("write" if v == "replace" else v, N.clean(n)) for v, n in S if v == "replace" or v in KINDS); L = [s for s in L if s[0] != "read" or s[1] not in FOLDERS]
    return [(s, ask(r, s)) for s in sorted(L, key=lambda s: s[1] not in had)[:MOST]]


def lines(Q): return "".join(f"{len(i)} {' '.join(map(str, i))} {' '.join(map(str, m))}\n" for _, (i, m) in Q)


def odd(Q, program, numbers, seconds=60):
    """-> the steps that do not fit the code. Any trouble raises: the caller turns that into a question"""
    if not Q: return []
    p = subprocess.run([program, numbers], input=lines(Q), capture_output=True, text=True, timeout=seconds); P = [float(x) for x in p.stdout.split()]
    if p.returncode or len(P) != len(Q) or any(x != x for x in P): raise RuntimeError("the network gave no answer: " + p.stderr[:200])
    k = low(); return [s for (s, _), x in zip(Q, P) if x < k]
