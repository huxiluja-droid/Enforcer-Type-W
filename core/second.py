"""Enforcer v0.5, second looks after a clean trial. They can only add a question or a note, never take a question away.
  other(code, lang, S, had)   C, Perl and awk: something the fixed code (follow.py) doesn't know = a question. Steps that did not happen on the copy = a note, and the constant watch stops them
  secrets(root, S)            does the program read a file that may hold a password or a key? (reader.py: fixed rules, never a word from the file)"""
import os, re
import follow, reader
HOLE = follow.HOLE; SAY = {"write": "write", "delete": "delete", "settings": "change the settings of", "run": "start", "send": "send something to"}


def covers(f, x):
    p = lambda t: "".join(".*" if c in HOLE + "*" else "." if c == "?" else re.escape(c) for c in t); f, x = (re.sub(r"^\./", "", y).rstrip("/") for y in (f, x))
    return bool(re.fullmatch(p(f), x)) or "/" not in f and bool(re.fullmatch(p(f), x.rsplit("/", 1)[-1]))


def other(code, lang, S, had, runs):
    """runs(name) = is this a script, a settings file or something else that isn't plain data? (WillGate's rules)"""
    try: g = follow.steps(code, lang)
    except Exception: g = None
    if g is None: return "ask: the code can't be read"
    steps, hard, strange, own = g
    if strange: return "ask: it uses something the rules don't know: " + ", ".join(sorted(strange))[:200]
    did = {}
    for v, f in S: did.setdefault("write" if v == "replace" else v, set()).add(f.split(" ", 1)[1] if v == "settings" and " " in f else f)
    odd = []
    for v, f in sorted(steps):
        done = did.get(v, set()) | (did.get("delete", set()) | did.get("write", set()) if v in ("write", "delete") else set())          # moving a file is written down as writing both names
        if f in own or any(covers(f, x) for x in done): continue
        if v == "write" and HOLE not in f and not f.startswith(("/", "..")) and not runs(f) : continue          # a plain file it did not get to write: the constant watch stops it if it tries
        odd.append(f"{SAY[v]} {f.replace(HOLE, '...')}")
    return "note: the code can also do this, but it didn't happen on the copy: " + "; ".join(odd[:4]) + (" ..." if len(odd) > 4 else "") if odd else "keep"          # user, 30 Dec: only watch. The constant watch stops it before it happens


def secrets(root, S):
    F = sorted({n for v, n in S if v == "read" and not n.startswith(("/", "..")) and os.path.isfile(os.path.join(root, n))})
    if len(F) > 200: return "ask: it reads too many files to look inside"
    A = reader.look_many([os.path.join(root, n) for n in F]) if F else {}
    bad = [(n, A[os.path.join(root, n)]["reason"]) for n in F if A[os.path.join(root, n)]["reason"] in (reader.KEY, reader.TOKEN, reader.LOGIN)]
    return "ask: a file it reads may hold " + "; ".join(f"{r} ({n})" for n, r in bad[:4]) if bad else "keep"
