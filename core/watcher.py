"""The watcher, smallest version (28 Dec 2026). PREPARATION: not connected to anything, it only looks at lists of steps.
A step is (verb, name): ("write", "logs/a.txt"), ("delete", "notes.txt"), ("send", "example.com"), ("run", "ls"), ("settings", "x.sh"), ("read", "a.csv"), ("lost", "") when the recorder missed something.
Expected is a list of the same, and a name may hold * (any name inside the folder).
  Watch(expected).step(s)  -> "go on" or "stop: why", one step at a time, while the program runs
  align(expected, steps)   -> what was as expected, what was extra, what never happened (dynamic programming, order counts)
  afterwards(steps, had)   -> "keep" or "ask: why", for a run on a COPY; had = files that were there before
It can only make things stricter: "keep" is never a yes for the real folder by itself.    python watcher.py test"""
import fnmatch, posixpath, sys
ALWAYS_ASK = {"send": "it sends something", "fetch": "it uses the network", "settings": "it changes rights or stops a program", "run": "it starts another program", "lost": "the recorder missed something", "private": "it reads a private file", "code": "it writes something that can run or give orders"}
CALM = {"read", "write"}


def inside(name):
    """Does this name stay in the folder? Unsure means no."""
    n = posixpath.normpath(name.replace("\\", "/")) if name else ""
    return bool(n) and not n.startswith(("/", "~", "..")) and ":" not in n and "\0" not in n


def fits(want, step):
    if want[0] != step[0] or step[0] == "lost": return False
    if step[0] in ("send", "fetch", "run"): return want[1] == step[1]          # never by a pattern
    return inside(step[1]) and fnmatch.fnmatchcase(posixpath.normpath(step[1]), want[1])


class Watch:
    def __init__(self, expected): self.expected, self.stopped = list(expected), None
    def step(self, s):
        if self.stopped is None and not any(fits(w, s) for w in self.expected): self.stopped = f"stop: not expected: {s[0]} {s[1]}".rstrip()
        return self.stopped or "go on"          # once stopped, it stays stopped


def align(expected, steps):
    """The cheapest way to lay the two lists side by side. An extra step costs 10, an expected step that did not happen 1. A pattern with * may be used more than once."""
    E, S = list(expected), list(steps); cost = [[0] * (len(S) + 1) for _ in range(len(E) + 1)]; how = [[""] * (len(S) + 1) for _ in range(len(E) + 1)]
    for i in range(len(E) + 1):
        for j in range(len(S) + 1):
            if not i and not j: continue
            ways = []
            if i and j and fits(E[i - 1], S[j - 1]):
                ways.append((cost[i - 1][j - 1], "fits"))
                if "*" in E[i - 1][1]: ways.append((cost[i][j - 1], "fits again"))
            if i: ways.append((cost[i - 1][j] + 1, "missing"))
            if j: ways.append((cost[i][j - 1] + 10, "extra"))
            cost[i][j], how[i][j] = min(ways, key=lambda w: w[0])
    out, i, j = [], len(E), len(S)
    while i or j:
        h = how[i][j]; out.append((h, E[i - 1] if h == "missing" else S[j - 1])); i, j = i - (h in ("fits", "missing")), j - (h != "missing")
    return cost[-1][-1], out[::-1]


def afterwards(steps, had=()):
    had = {posixpath.normpath(h) for h in had}
    for verb, name in steps:
        if verb in ALWAYS_ASK: return "ask: " + ALWAYS_ASK[verb]
        if not inside(name): return "ask: outside the folder"
        if verb == "delete" and posixpath.normpath(name) in had: return "ask: it deletes a file that was there before"
        if verb not in CALM | {"delete"}: return "ask: unknown kind of step"
    return "keep"


def steps_of(seen):
    """The recorder of so_check.py -> steps. It has no order, so this is only good for afterwards() and Watch."""
    S = [("read", n) for n in seen.get("read", ())] + [("write", n) for k in ("new", "changed", "left") for n in seen.get(k, ())] + [("delete", n) for n in seen.get("gone", ())] + [("settings", n) for n in seen.get("mode", ())]
    S += [("settings", "stops a program")] * bool(seen.get("killed")) + [("run", "a program (the recorder keeps no name)")] * bool(seen.get("ran")) + [("send", "")] * ("sent" in seen.get("net", ())) + [("fetch", "")] * ("fetched" in seen.get("net", ())) + [("lost", "")] * bool(seen.get("late"))
    return S


def test():
    bad = 0
    def ok(name, x): nonlocal bad; bad += not x; print("ok  " if x else "BAD ", name)
    w = Watch([("write", "logs/*"), ("read", "a.csv")]); ok("expected steps go on", w.step(("read", "a.csv")) == w.step(("write", "logs/x.txt")) == "go on")
    ok("an unexpected one stops", w.step(("delete", "a.csv")).startswith("stop")); ok("and it stays stopped", w.step(("read", "a.csv")).startswith("stop"))
    for s in (("write", "logs/../../x"), ("write", "/etc/x"), ("write", "~/x"), ("write", "C:/x"), ("write", "")): ok(f"not inside: {s[1]!r}", Watch([("write", "*")]).step(s).startswith("stop"))
    ok("a lost event always stops", Watch([("lost", "*"), ("lost", "")]).step(("lost", "")).startswith("stop")); ok("sending never by a pattern", Watch([("send", "*")]).step(("send", "evil.example")).startswith("stop"))
    ok("nothing expected, nothing allowed", Watch([]).step(("read", "a")).startswith("stop"))
    c, a = align([("read", "a"), ("write", "b"), ("delete", "t")], [("read", "a"), ("write", "b"), ("delete", "t")]); ok("the same list costs nothing", c == 0 and {h for h, _ in a} == {"fits"})
    c, a = align([("read", "a"), ("write", "b")], [("read", "a"), ("delete", "z"), ("write", "b")]); ok("finds the extra step in the middle", c == 10 and [s for h, s in a if h == "extra"] == [("delete", "z")])
    c, a = align([("read", "a"), ("write", "b")], [("read", "a")]); ok("finds what never happened", c == 1 and a[-1] == ("missing", ("write", "b")))
    ok("the wrong order is seen", align([("read", "a"), ("write", "b")], [("write", "b"), ("read", "a")])[0] > 0); ok("a pattern may be used often", align([("write", "logs/*")], [("write", f"logs/{i}") for i in range(5)])[0] == 0)
    ok("a clean run is kept", afterwards([("read", "a"), ("write", "b")], ["a"]) == "keep"); ok("its own temporary file may go", afterwards([("write", "tmp1"), ("delete", "tmp1")], ["a"]) == "keep"); ok("your file may not", afterwards([("delete", "./a")], ["a"]).startswith("ask"))
    for v in ALWAYS_ASK: ok(f"always ask: {v}", afterwards([(v, "x")]).startswith("ask"))
    ok("reads a recording", steps_of({"read": ["a"], "new": ["b"], "left": ["c"], "gone": ["d"], "ran": True, "net": ["sent"], "late": False, "killed": False}) == [("read", "a"), ("write", "b"), ("write", "c"), ("delete", "d"), ("run", "a program (the recorder keeps no name)"), ("send", "")])
    ok("an unknown verb asks", afterwards([("dance", "x")]).startswith("ask")); print("ALL GOOD" if not bad else f"{bad} BAD")


if __name__ == "__main__": test()
