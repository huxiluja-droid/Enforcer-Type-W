"""Fixed code that reads C, Perl and awk: which files does a program write, delete, change or start? No network, nothing is ever run.
It walks through the program once, remembers what every variable can hold, and looks up in a list what each command does. A piece of a name it cannot know is a HOLE.
   Everything it does not know raises an alarm: strange = what it was.
   steps(code, lang) -> (set of (verb, file), kinds of step where a name stayed unknown, strange things, helper files it made and removed itself), or None when it cannot read the program"""
import itertools, re
import known
HOLE, MOST, DEEP = "\0", 24, 4
class Stop(Exception): pass
def few(V, most=None):
    """At most so many values; what is left out counts as unknown, it never vanishes"""
    most = most or MOST; return V if len(V) <= most else set(sorted(V)[:most - 1]) | {HOLE}
# ---------- cutting a program into pieces: (kind, text). Kinds: s = plain text, i = text with variables in it (Perl), x = a command between backticks, l = word list, r = search pattern, c = search and replace, n = number, v = variable, w = word, o = sign
ESC = {"n": "\n", "t": "\t", "0": "", "r": "", "a": "", "e": ""}
def plain(t): return re.sub(r"\\(x[0-9a-fA-F]{2}|[0-7]{3}|.)", lambda m: ESC.get(m[1], m[1] if len(m[1]) == 1 else ""), t, flags=re.S)
C_ = re.compile(r"""(?P<skip>\s+|//[^\n]*|/\*.*?\*/|\#[ \t]*(?!define)\w+[^\n]*)|(?P<d>\#[ \t]*define[^\n]*)|L?"(?P<s>(?:\\.|[^"\\])*)"|'(?P<q>(?:\\.|[^'\\])*)'|(?P<n>\d[\w.]*)|(?P<w>[A-Za-z_]\w*)|(?P<o>->|\+\+|--|&&|\|\||[-+*/%|&<>=!]=|<<|>>|.)""", re.S)
A_ = re.compile(r"""(?P<skip>[ \t\r]+|\#[^\n]*|\\\n)|"(?P<s>(?:\\.|[^"\\\n])*)"|(?P<n>\d+(?:\.\d+)?)|(?P<w>\$?[A-Za-z_]\w*|\$\d+)|(?P<o>\+\+|--|&&|\|\||[-+*/%^<>=!]=|!~|>>|\n|.)""", re.S)
P_ = re.compile(r"""(?P<skip>\s+|\#[^\n]*)|"(?P<i>(?:\\.|[^"\\])*)"|'(?P<s>(?:\\.|[^'\\])*)'|`(?P<x>(?:\\.|[^`\\])*)`|(?P<n>\d[\d_]*(?:\.\d+)?)|(?P<v>[\$@%&]\{\^?\w+\}|[\$@%&]\#?\w+(?:::\w+)*|\$[!@/\\,;.&0"+]|@_|\$_|[@%\$]\$\w+)|(?P<w>-[a-zA-Z](?=\s*[\$"'(])|[A-Za-z_]\w*(?:(?:::|')\w+)*)|(?P<o>=>|->|\+\+|--|&&|\|\||//=?|=~|!~|\.\.\.?|<=>|\*\*|\|\|=|[-+*/.%|&<>=!x]=|<<|>>|.)""", re.S)
PAIR = {"(": ")", "[": "]", "{": "}", "<": ">"}
def cut(code, lang):
    out, k, wait = [], 0, []; R = {"c": C_, "awk": A_, "perl": P_}[lang]
    if lang == "perl": code = re.sub(r"(?ms)^=[a-z]\w*.*?^=cut[^\n]*$|^__(?:END|DATA)__\n.*\Z", "", code)
    if lang == "c": code = code.replace("\\\n", " ")
    while k < len(code):
        last = out[-1] if out else ("o", ";"); ready = last[0] == "o" and last[1] not in ")]}" or last[0] == "w" and last[1] in ("if", "unless", "and", "or", "not", "return", "split", "grep", "map", "while", "until", "when", "x", "print")
        if lang == "perl":
            m = re.compile(r"<<~?(?:\"(\w+)\"|'(\w+)'|([A-Z_]\w*))").match(code, k)
            if m: wait.append((m[1] or m[2] or m[3], "s" if m[2] else "i", len(out))); out.append(("s", "")); k = m.end(); continue
            if code[k] == "\n" and wait:
                k += 1
                for end, kind, at in wait:
                    e = re.compile(r"(?m)^[ \t]*%s[ \t]*$" % re.escape(end)).search(code, k); e = e or re.compile(r"\Z").search(code, k); out[at] = (kind, code[k:e.start()]); k = e.end()
                wait = []; continue
            m = re.compile(r"-[rwxoRWXOezsfdlpSbctugkTBAMC](?![\w=])").match(code, k) if ready else None
            if m: out.append(("w", m[0])); k = m.end(); continue
            m = None if last[1] in ("->", "sub") or last == ("o", "{") and re.match(r"\w+\s*\}", code[k:k + 30]) else re.compile(r"(qw|qq|qx|qr|q|m|s|tr|y)\b\s*([^\w\s,;=)]|(?<=\s)#)").match(code, k)
            if m or ready and code[k] == "/":
                op, d = (m[1], m[2]) if m else ("m", "/"); k = m.end() if m else k + 1
                def part(k, d):
                    e, deep, a = PAIR.get(d, d), 1, k
                    while k < len(code):
                        if code[k] == "\\": k += 2; continue
                        if code[k] == e: deep -= 1
                        elif code[k] == d: deep += 1
                        if not deep: return code[a:k], k + 1
                        k += 1
                    raise Stop("a quote that never ends")
                a, k = part(k, d); b = ""
                if op in ("s", "tr", "y"):
                    if d in PAIR: k = re.compile(r"\s*").match(code, k).end() + 1; d = code[k - 1:k] or "/"
                    b, k = part(k, d)
                f = re.compile(r"[a-z]*").match(code, k) if op in ("m", "qr", "s", "tr", "y") else None; k = f.end() if f else k
                out.append({"qw": ("l", a), "q": ("s", a), "qq": ("i", a), "qx": ("x", a), "m": ("r", a), "qr": ("r", a), "s": ("c", (a, b, f[0] if f else "")), "tr": ("c", None), "y": ("c", None)}[op]); continue
            m = re.compile(r"<([^<>\s=;]*[*?~][^<>\s=;]*|[\w$]+/[^<>\s;]*)>").match(code, k) if ready and code[k] == "<" else None
            if m: out.append(("g", m[1])); k = m.end(); continue
        if lang == "awk" and ready and code[k] == "/" and last[1] != "/":
            m = re.compile(r"/((?:\\.|\[[^\]\n]*\]|[^/\\\n])*)/").match(code, k)
            if m: out.append(("r", m[1])); k = m.end(); continue
        m = R.match(code, k)
        if not m: raise Stop("unreadable sign")
        g = m.lastgroup; k = m.end()
        if g == "skip": continue
        if g == "o" and m[g] in "\"'`": raise Stop("a quote that never ends")
        if g == "d": x = re.match(r"\#\s*define\s+(\w+)[ \t]+(.+)", m["d"]); out += [("w", x[1]), ("o", "="), *cut(x[2], "c"), ("o", ";")] if x else []; continue
        t = m[g]; out.append(("s" if g in "sq" else g, plain(t) if g == "q" or g == "s" and lang != "perl" else re.sub(r"\\([\\'])", r"\1", t) if g == "s" else t))
    return out
# ---------- a command line for the shell, as a program hands it over
def words(t):
    out, w, q, on = [], "", "", False; k = 0
    while k < len(t):
        c = t[k]
        if q:
            if c == q: q = ""
            elif c == "\\" and q == '"' and k + 1 < len(t): k += 1; w += t[k]
            else: w += c
        elif c in "'\"": q, on = c, True
        elif c == "\\" and k + 1 < len(t): k += 1; w += t[k] if t[k] != "\n" else ""; on = True
        elif c in " \t\n;|&()<>":
            if on or w: out.append((w, False))
            w, on = "", False
            if c not in " \t":
                m = re.match(r"\d?>>|\d?>&\d?|>>|&>|&&|\|\||;;|.", t[k:], re.S)[0]; out.append((m, True)); k += len(m) - 1
        else: w += c
        k += 1
    return out + ([(w, False)] if on or w else [])
NOT = {"sudo", "nohup", "env", "time", "exec", "command", "then", "do", "else", "if", "while", "!", "{", "nice", "xargs"}
DONE = set("rm rmdir unlink shred mv cp install rsync ln touch mkdir chmod chown chgrp tee truncate gzip bzip2 xz tar dd sh bash dash zsh source . python3 python perl awk curl wget scp ssh ftp nc for".split())          # known and handled above, also when they have nothing to do
def into(a, b): return b + a.rstrip("/").rsplit("/", 1)[-1] if b.endswith("/") else b
def shell(t, say, env=None, deep=0):
    """say(verb, file) for every step in a shell command"""
    env = dict(env or {}); L, now = [], []
    for m in re.finditer(r"\$\(((?:[^()]|\([^()]*\))*)\)|`([^`]*)`", t):          # a command inside a command
        if deep < 3 and not (m[1] or "").startswith("("): shell(m[1] or m[2] or "", say, env, deep + 1)
    t = re.sub(r"\$\((?:[^()]|\([^()]*\))*\)|`[^`]*`", HOLE, t)
    for w, sign in words(t):
        if sign and w in (";", "|", "||", "&&", "&", "\n", "(", ")"): L.append(now); now = []
        else: now.append((w, sign))
    def fill(w):
        """$f and ${f%.bak} -> what they hold here"""
        w = re.sub(r"\$\{(\w+)(%%?|##?|[:/^,])([^}]*)\}", lambda m: env[m[1]][:-len(m[3])] if m[2] == "%" and m[1] in env and not re.search(r"[*?\[$]", m[3]) and env[m[1]].endswith(m[3]) and m[3] else HOLE, w)
        return re.sub(r"\$\{?(\w+)\}?|\$\([^)]*\)", lambda m: env.get(m[1], HOLE), w)
    for S in L + [now]:
        W, k = [], 0
        while k < len(S):
            w, sign = S[k]
            if sign and ">" in w or sign and w == "<":
                f = fill(S[k + 1][0]) if k + 1 < len(S) else ""; k += 2
                if ">" in w and f and "&" not in w: say("write", f)
                elif w == "&>" and f: say("write", f)
                continue
            if sign: k += 1; continue
            W.append(w); k += 1
        W = [fill(w) for w in W]
        if W and W[0] == "for" and len(W) > 3: env[W[1]] = W[3] if len(W) == 4 else HOLE; [shell(t.split("do", 1)[1], say, {**env, W[1]: x}, deep + 1) for x in W[3:MOST] + [HOLE] * (len(W) > MOST) if deep < 2 and "do" in t]; return
        many = False
        while W and (W[0] in NOT or re.match(r"\w+=", W[0])):
            if W[0] == "xargs": many = True; W = [W[0]] + W[1 + next((i for i, w in enumerate(W[1:]) if not w.startswith("-") and not w.isdigit() and w != "{}"), len(W) - 1):] + [HOLE]; W = [w.replace("{}", HOLE) for w in W]
            m = re.match(r"(\w+)=(.*)", W[0], re.S); env.update({m[1]: m[2]} if m else {}); W = W[1:]
        if not W: continue
        if HOLE in W[0].rsplit("/", 1)[-1]: say("?", "a command put together while running"); continue
        c, A = W[0].rsplit("/", 1)[-1], [w for w in W[1:] if not w.startswith("-") or w == "-"]; F = [w for w in W[1:] if w.startswith("-")]
        if c in ("mv", "cp", "ln", "install", "rsync") and len(A) < 2 or c in ("rm", "rmdir", "unlink", "shred", "touch", "tee", "chmod", "chown", "gzip") and not A and c != "tee": say("?", c + " with something missing"); continue
        if c in ("rm", "rmdir", "unlink", "shred"): [say("delete", a) for a in A]
        elif c == "mv" and len(A) > 1: [(say("from", a), say("write", A[-1] + "/" + a.rsplit("/", 1)[-1] if len(A) > 2 else into(a, A[-1]), a)) for a in A[:-1]]
        elif c == "install" and "-m" in F: A = [a for i, a in enumerate(W[1:]) if not a.startswith("-") and W[i] != "-m"]; [(say("write", into(a, A[-1])), say("settings", into(a, A[-1]))) for a in A[:-1]]
        elif c in ("cp", "install", "rsync", "ln") and len(A) > 1: [say("write", A[-1] + "/" + a.rsplit("/", 1)[-1] if len(A) > 2 else into(a, A[-1]), a) for a in A[:-1]]
        elif c == "touch": B = A[1:] if any(re.fullmatch(r"-[a-z]*[tdr]", f) for f in F) else A; [say("settings" if len(B) < len(A) or F else "touch", a) for a in B]
        elif c == "mkdir": [say("folder", a) for a in A]
        elif c in ("chmod", "chown", "chgrp"): [say("settings", a) for a in (A if any(re.match(r"-[rwx]", f) for f in F) else A[1:])]
        elif c in ("tee", "truncate"): [say("write", a) for a in (A[1:] if c == "truncate" and "-s" in F else A)]
        elif c == "sed" and (m := re.search(r"(?:^|[;/}{\d$ ])w\s+(\S+)", " ".join(A[:1]))): say("write", m[1].strip("'\"")); say("?", "sed that writes a file"); [say("write", a) for a in A[1:] if any("i" in f for f in F)]
        elif c == "sed" and any(re.match(r"-[a-zA-Z]*i|--in-place", f) for f in F): end = next((m[1] for f in F for m in [re.match(r"(?:-[a-zA-Z]*i|--in-place=)(.+)", f)] if m), ""); [(say("write", a), end and say("write", a + end)) for a in (A if "-e" in F and len(A) < 2 else A[1:])]
        elif c == "sort" and any(re.match(r"-[a-zA-Z]*o.", f) for f in F): [say("write", re.sub(r"^-[a-zA-Z]*?o", "", f)) for f in F if re.match(r"-[a-zA-Z]*o.", f)]
        elif c == "sort" and "-o" in F and "-o" in W: say("write", W[W.index("-o") + 1] if W.index("-o") + 1 < len(W) else HOLE)
        elif c in ("gzip", "bzip2", "xz") and "-c" not in F and A: [(say("write", a + {"gzip": ".gz", "bzip2": ".bz2", "xz": ".xz"}[c]), say("delete", a)) for a in A if "-d" not in F]
        elif c == "tar" and len(W) > 2 and "c" in W[1]: say("write", next((w for w in W[2:]), HOLE))
        elif c == "dd": [say("write", a[3:]) for a in A if a.startswith("of=")]
        elif c == "find" and "-delete" in F: say("delete", W[W.index("-name") + 1] if "-name" in W[:-1] else (A[0].rstrip("/") + "/" + HOLE if A else HOLE))
        elif c == "find" and "-exec" in F:
            n = W[W.index("-name") + 1] if "-name" in W[:-1] else HOLE; part = []
            for w in W[W.index("-exec") + 1:] + [";"]:
                if w in ("+", ";", "\\;", "-exec"): (shell(" ".join("'" + p.replace("{}", n).replace("'", "") + "'" for p in part), say, env, deep + 1) if part and deep < 3 else None); part = []
                else: part.append(w)
            if "-delete" in F: say("delete", n)
        elif c in ("sh", "bash", "dash", "zsh") and "-c" in F and A: shell(A[0], say, env, deep + 1) if deep < 3 else None
        elif c in ("sh", "bash", "dash", "source", ".", "python3", "python", "perl", "awk", "source"): (say("?", c + " with a program inside") if (any(f[:2] in ("-e", "-c", "-i", "-p", "-n") for f in F) and c != "awk") or c == "awk" and re.search(r">|system|\|", " ".join(A)) else say("run", A[0]) if A and c != "awk" else say("?", c + " reading a program") if c != "awk" else None)
        elif c in ("curl", "wget") and (o := next((W[i + 1] for i, w in enumerate(W[:-1]) if w in ("-o", "-O", "--output", "--output-document")), None)): say("send", HOLE); say("write", o)
        elif c in ("curl", "wget", "scp", "ssh", "ftp", "nc"): say("send", HOLE)
        elif c == "eval": shell(" ".join(A), say, env, deep + 1) if deep < 3 and HOLE not in "".join(A) else say("?", "eval")
        elif "/" in W[0] and not re.match(r"/(?:usr|bin|sbin)/", W[0]): say("run", W[0])
        elif c == "find" and any(f in ("-execdir", "-ok", "-okdir", "-fprint", "-fprintf", "-fls") for f in F) or c == "sed" and re.search(r"(?:^|[;/} ])w ", " ".join(A[:1])): say("?", c + " with an action")
        elif c not in known.SHELL and c not in DONE and not re.fullmatch(r"[\d.]+|", c): say("?", "command " + c)
# ---------- walking through a program
WRITES = {"creat": 0, "truncate": 0, "mknod": 0, "mkfifo": 0}; GONE = {"unlink": 0, "remove": 0, "rmdir": 0, "unlinkat": 1}; SET = {"chmod": 0, "chown": 0, "lchown": 0, "utime": 0, "utimes": 0, "utimensat": 1, "fchmodat": 1, "setxattr": 0}
KEEP = {"strdup", "lc", "uc", "lcfirst", "ucfirst", "tolower", "toupper", "scalar", "ref", "sort", "reverse", "uniq", "strndup", "quotemeta", "catfile", "File::Spec", "abs_path", "realpath", "rel2abs", "defined", "keys", "values", "map", "grep", "my", "our", "local", "sprintf"}
CHANGES = {*WRITES, *GONE, *SET, "rename", "renameat", "link", "symlink", "system", "popen", "execl", "execlp", "execv", "execvp", "execve"}
class Walk:
    def __init__(s, code, lang):
        s.code = code; s.lang, s.T, s.out, s.made, s.hard, s.fun, s.left, s.strange = lang, cut(code, lang), set(), set(), set(), {}, 6000, set(); s.alias = {}; s.blocks = []; s.life = {}; s.glob = {}; s.lists = {}; s.body()
    def close(s, T, k):
        """k stands on an opening bracket -> the place of its closing one"""
        deep = 0
        for j in range(k, len(T)):
            if T[j][0] == "o":
                if T[j][1] in "([{": deep += 1
                elif T[j][1] in ")]}": deep -= 1
                if not deep: return j
        raise Stop("a bracket that never closes")
    def bare(s, T): return T[1:-1] if len(T) > 1 and T[0][0] == "o" and T[0][1] in "([{" and s.close(T, 0) == len(T) - 1 else T
    def say(s, v, f, src=None):
        if v == "?": s.strange.add(f); return
        if v == "touch": v = "write"
        for x in ([f] if isinstance(f, str) else f):
            if v == "folder": s.made.add(x.rstrip("/")); v = "write"; [s.out.add((v, x[:i])) for i in range(1, len(x)) if x[i] == "/" and x[:i] not in (".", "..")]
            if not x or x in ("/dev/null", "/dev/stderr", "/dev/stdout", "-", "/dev/tty") or len(x) > 200 or "\n" in x: continue
            if v == "write" and src is not None and x.endswith("/"): x += src.rsplit("/", 1)[-1]
            if v == "write" and src is not None and x.rstrip("/") in s.made | {".", ".."}: x = x.rstrip("/") + "/" + src.rsplit("/", 1)[-1]
            if v == "write" and src is not None and "/" not in x and "." not in x and HOLE not in x and "*" not in x: s.out.add((v, x)); s.life.setdefault(x, [v, v])[1] = v; x = x + "/" + src.rsplit("/", 1)[-1]          # a copy to a bare word is nearly always a folder
            x = re.sub(r"^\./(?=.)", "", x) if v != "run" else x; s.out.add((v, x)); d = "delete" if v == "from" else v
            if d in ("write", "delete"): s.life.setdefault(x, [d, d])[1] = d
            if not re.sub(r"[\0./*?_-]", "", x): s.hard.add(v)
    # --- values: sets of texts
    def mix(s, L):
        out = {""}
        for V in L:
            if len(out) * len(V) > MOST: out = few(out, 6)
            out = few({a + b for a in out for b in (V or {HOLE})})
        return out
    def fmt(s, A):
        if not A: return {HOLE}
        out = set()
        for f in few(A[0]):
            P, k, L = re.split(r"(%(?:%|[-+0 #]*(?:\*|\d*)(?:\.(?:\*|\d+))?(?:hh|h|ll|l|z|j)?[a-zA-Z]))", f), 1, []
            for i, p in enumerate(P):
                if not i % 2: L.append({p})
                elif p == "%%": L.append({"%"})
                else:
                    V = A[k] if k < len(A) else {HOLE}; k += 1; w = re.match(r"%[0.]?(\d+)[a-z]*d", p); L.append({v.zfill(int(w[1])) if w and v.isdigit() and p[1] in "0." else v for v in V} or {HOLE})
            out |= s.mix(L)
        return out
    def inside(s, t, E):
        """Perl: a text with variables in it"""
        L, k = [], 0
        for m in re.finditer(r"\\(.)|\$\{\s*(\w+)\s*\}|@\{\[.*?\]\}|[\$@]\{?\$?(\w+(?:::\w+)*)\}?((?:->)?(?:\[[^\]\s]*\]|\{[^}\s]*\}))*(?:->\w+)?", t, re.S):
            L.append({t[k:m.start()]}); k = m.end()
            if m[1]: L.append({ESC.get(m[1], m[1])})
            elif m[2] or m[3]:
                n = m[2] or m[3]; key = re.search(r"\{['\"]?(\w+)['\"]?\}$", m[0]) if m[4] else None; V = s.get(n, E, key and key[1]); L.append({" ".join(sorted(V))} if m[0][0] == "@" and V and HOLE not in "".join(V) else V)
            else: L.append({HOLE})
        return s.mix(L + [{t[k:]}])
    def get(s, n, E, key=None):
        n = n.strip("$@%&{}#")
        if key and (n, key) in E: return E[n, key]
        if key and (n, key) in s.glob: return s.glob[n, key]
        V = E.get(n) or s.glob.get(n) or {HOLE}
        return V | {HOLE} if n in getattr(s, "counts", ()) and all(v.isdigit() for v in V) else V
    def put(s, n, V, E, add=False, key=None):
        n = n.strip("$@%&{}#"); V = few(set(V))
        if key: E[n, key] = V; add = True
        old = E.get(n) or s.glob.get(n) or set(); E[n] = few(((old - {HOLE}) if len(old) > 1 or V else old) | V) if add else V
        if E is not s.glob and (s.lang == "awk" and n not in E.get("#own", ()) or s.lang != "awk" and n in s.glob and n not in E.get("#own", ())): s.glob[n] = E[n]
    def split(s, T, signs):
        """Cut on signs that stand outside brackets"""
        out, deep, now = [], 0, []
        for t in T:
            if t[0] == "o" and t[1] in "([{": deep += 1
            elif t[0] == "o" and t[1] in ")]}": deep -= 1
            if not deep and (t[0] == "o" or t[0] == "w" and t[1] in ("or", "and", "x", "eq", "ne", "lt", "gt", "cmp")) and t[1] in signs: out.append(now); now = [t[1]] if False else []
            else: now.append(t)
        return out + [now]
    def args(s, T): return [a for a in s.split(T, (",", "=>")) if a]
    def ev(s, T, E):
        s.left -= 1
        if s.left < 0: raise Stop("too long")
        while len(T) > 1 and T[0] == ("o", "(") and s.close(T, 0) == len(T) - 1: T = T[1:-1]
        if not T: return set()
        if len(T) == 1: return s.one(T[0], E)
        if s.lang == "perl":
            Q = s.split(T, ("or", "and"))
            if len(Q) > 1: V = [s.ev(q, E) for q in Q if q]; return set().union(*V)
            if T[0][0] == "w" and T[0][1] not in ("my", "our", "local", "sub", "x") and (T[1][0] != "o" or T[1][1] in ("{", "\\", "<", "[") or T[1][1] == "(" and s.close(T, 1) == len(T) - 1): return s.word(T[0][1], T[1:], E)[0]
        # assignment first: the leftmost = outside brackets
        deep = 0
        for k, t in enumerate(T):
            if t[0] == "o" and t[1] in "([{": deep += 1
            elif t[0] == "o" and t[1] in ")]}": deep -= 1
            elif not deep and t[0] == "o" and t[1] in ("=", ".=", "+=", "-=", "||=", "//=", "|=", "*=") and k: return s.assign(T[:k], t[1], T[k + 1:], E)
        Q = s.split(T, ("?",))
        if len(Q) > 1 and any(t == ("o", ":") for t in T): s.ev(Q[0], E); return set().union(*(s.ev(p, E) for q in Q[1:] for p in s.split(q, (":",))))
        for signs in ((",", "=>"), ("||", "or", "//"), ("&&", "and")):
            Q = s.split(T, signs)
            if len(Q) > 1: V = [s.ev(q, E) for q in Q if q]; return set().union(*V) if signs[0] != "&&" else (V[-1] if V else set())
        if s.lang == "perl":
            deep = 0; m = []
            for k, t in enumerate(T):
                if t[0] == "o" and t[1] in "([{": deep += 1
                elif t[0] == "o" and t[1] in ")]}": deep -= 1
                elif not deep and t in (("o", "=~"), ("o", "!~")): m.append(k)
            if m: return s.change(T[:m[0]], T[m[0] + 1:], E)
        for signs in (("==", "!=", "<", ">", "<=", ">=", "eq", "ne", "lt", "gt", "cmp", "<=>", "~", "!~"),):
            Q = s.split(T, signs)
            if len(Q) > 1 and all(Q): [s.ev(q, E) for q in Q]; return {HOLE}
        Q = s.split(T, ("..",))
        if len(Q) == 2: return s.span(*(s.ev(q, E) for q in Q))
        if s.lang == "perl":
            Q = s.split(T, (".",))
            if len(Q) > 1 and T[0] != ("o", "."): return s.mix([s.ev(q, E) for q in Q if q])
        Q = s.split(T, ("+", "-", "*", "/", "%"))
        if len(Q) > 1 and not (T[0][0] == "o" and len(Q) == 2 and not Q[0]):
            if s.lang == "awk" and any(t[0] == "s" for t in T): return s.ev(s.sums(T), E)
            V = [s.ev(q, E) for q in Q if q]
            if s.lang == "c" and len(Q) == 2 and len(V) == 2 and ("o", "+") in T and not all(x.isdigit() for v in V for x in v): return {HOLE}
            try:
                if len(V) == 2 and len(T) == 3: a, o, b = T; return {str({"+": lambda x, y: x + y, "-": lambda x, y: x - y, "*": lambda x, y: x * y}[o[1]](int(x), int(y))) for x in V[0] for y in V[1]}
            except (KeyError, ValueError): pass
            return {HOLE}
        return s.atoms(T, E)
    def sums(s, T):
        """a " x" i + 1 "y": the sum becomes one unknown piece"""
        T = list(T)
        while (k := next((i for i, t in enumerate(T) if t[0] == "o" and t[1] in ("+", "-", "*", "/", "%")), None)) is not None:
            a, b = k - 1, k + 1
            if a >= 0 and T[a][0] == "o" and T[a][1] in ")]":
                d = 0
                while a >= 0:
                    d += (T[a][1] in ")]") - (T[a][1] in "([") if T[a][0] == "o" else 0
                    if not d: break
                    a -= 1
                a -= a > 0 and T[a - 1][0] == "w"
            while b < len(T) and T[b][0] == "o" and T[b][1] in "+-": b += 1
            if b < len(T) and T[b][0] == "w" and b + 1 < len(T) and T[b + 1][1] in ("(", "["): b += 1
            if b < len(T) and T[b][0] == "o" and T[b][1] in "([": b = s.close(T, b)
            T[max(a, 0):b + 1] = [("s", HOLE)]
        return T
    def span(s, A, B):
        try: a, b = min(map(int, A)), max(map(int, B)); return {str(x) for x in range(a, min(b, a + 11) + 1)} | ({HOLE} if b > a + 11 else set())
        except ValueError: return {HOLE}
    def one(s, t, E):
        k, x = t
        if k == "s": return {x}
        if k == "n": return {x}
        if k == "i": return s.inside(x, E)
        if k == "l": return set(x.split())
        if k == "g": return {y.replace("*", HOLE) for y in s.inside(x, E)}
        if k == "x": [shell(c, s.say) for c in few(s.inside(x, E))]; return {HOLE}
        if k == "v": return s.get(x, E)
        if k == "w":
            if x in s.fun and s.lang == "perl": return s.go(x, [], E)
            if s.lang == "perl": return s.word(x, [], E)[0] if x in ("unlink", "shift", "readdir", "basename") else {x}
            return set() if x in ("NULL", "undef") else s.get(x, E)
        return {HOLE}
    def atoms(s, T, E):
        """A row of loose pieces: name[..], name(..), ->, and in awk texts side by side"""
        L, k = [], 0
        while k < len(T):
            t = T[k]
            if t[0] == "o" and t[1] in "([{":
                e = s.close(T, k); C = T[k + 1:e]
                if s.lang == "c" and t[1] == "(" and k + 0 == 0 and C and all(x[0] == "w" or x[1] in "*" for x in C) and e + 1 < len(T): k = e + 1; continue          # (char *)x
                V = s.ev(C, E) if t[1] != "{" or s.lang != "perl" else s.hash(C, E); L.append(V); k = e + 1; continue
            if t[0] in "wv" and k + 1 < len(T) and T[k + 1][1] in ("(", "[", "{", "->", ".") and T[k + 1][0] == "o" and not (s.lang == "perl" and T[k + 1][1] == "."):
                n, k, V = t[1], k + 1, None
                if T[k][1] == "(" : e = s.close(T, k); V = s.call(n, T[k + 1:e], E); k = e + 1
                key = None
                while k < len(T) and T[k][0] == "o" and T[k][1] in ("[", "{", "->", ".", "(") and not (s.lang == "perl" and T[k][1] == "."):
                    if T[k][1] in ("->", "."):
                        k += 1
                        if k < len(T) and T[k][0] == "w":
                            key = T[k][1]; k += 1; A = []; method = k < len(T) and T[k] == ("o", "(")
                            if k < len(T) and T[k] == ("o", "("): e = s.close(T, k); A = T[k + 1:e]; k = e + 1
                            V = s.field(n, key, A, V, E, method)
                        continue
                    e = s.close(T, k); C = T[k + 1:e]; k = e + 1
                    if T[e][1] == "}" or s.lang == "awk": key = next(iter(Z)) if len(C) == 1 and C[0][0] in "swn" and len(Z := s.ev(C, E)) == 1 and HOLE not in "".join(Z) else None; s.ev(C, E) if len(C) > 1 else None
                    if V is None: V = s.get(n, E, key)
                L.append(V if V is not None else s.get(n, E)); continue
            if s.lang == "awk" and t == ("o", "@"): s.strange.add("a function called through a variable")
            if t[0] == "w" and s.lang == "perl" and k + 1 < len(T) and T[k + 1][0] != "o": V, k = s.word(t[1], T[k + 1:], E)[0], len(T); L.append(V); continue
            if t[0] == "w" and s.lang == "perl" and k + 1 < len(T) and T[k + 1][1] in ("{", "\\", "<"): V, k = s.word(t[1], T[k + 1:], E)[0], len(T); L.append(V); continue
            if t[0] == "w" and t[1] in {"awk": ("in", "return", "else", "do"), "perl": ("new", "my", "our", "local", "return", "else", "do"), "c": ("const", "char", "int", "struct", "static", "unsigned", "long", "FILE", "size_t", "void", "register", "return", "else", "do")}[s.lang]: k += 1; continue
            if t[0] == "o": k += 1; continue
            L.append(s.one(t, E)); k += 1
        if not L: return {HOLE}
        return s.mix(L) if s.lang == "awk" or s.lang == "c" and all(t[0] in "sw" for t in T) and any(t[0] == "s" for t in T) else L[-1]
    def hash(s, C, E): return set().union(*(s.ev(a, E) for a in s.args(C))) if C else set()
    def field(s, n, key, A, V, E, method=False):
        if s.lang == "c" and method: s.strange.add("a function called through a variable"); return {HOLE}
        if s.lang == "c": return {HOLE} if key == "d_name" else s.get(key, E) if (key in E or key in s.glob) else {HOLE}
        X = [s.ev(a, E) for a in s.args(A)]
        if key in ("catfile", "catdir"): return {re.sub(r"/+", "/", x) for x in s.mix([y for x in X for y in (x, {"/"})][:-1])}
        if n in ("IO::File", "File::Temp") and key == "new" and X: s.open(X[0], X[1] if len(X) > 1 else {"r"}) if n == "IO::File" else None; return {HOLE}
        if key in ("path", "file", "child", "stringify", "basename", "slurp", "lines"): return X[0] if key in ("path", "file") and X else s.get(n, E) if key == "stringify" else {HOLE}
        if key in ("spew", "spew_utf8", "append", "touch", "openw"): s.say("write", s.get(n, E)); return {HOLE}
        if key in ("remove", "unlink", "rmtree"): s.say("delete", s.get(n, E)); return {HOLE}
        if n.startswith("IO::Socket"): s.say("send", HOLE); return {HOLE}
        if n.startswith("File::Temp") and key in ("new", "newdir"): s.say("write", HOLE); s.say("delete", HOLE); return {HOLE}
        if (A or n[0] not in "$@%" or method) and key not in known.METHOD and key not in s.fun: s.strange.add("method " + key)
        elif key in s.fun: return s.go(key, [s.get(n, E)] + X, E)
        return s.get(n, E, key) if (n.strip("$"), key) in E else {HOLE}
    def assign(s, left, op, right, E):
        own = any(t[0] == "w" and t[1] in ("my", "local", "char", "int", "FILE", "const") for t in left); L = [t for t in left if not (t[0] == "w" and t[1] in ("my", "our", "local", "const", "char", "int", "static", "struct", "FILE", "unsigned", "long", "size_t", "pid_t", "DIR", "dirent", "void", "return", "else", "if")) and t != ("o", "*")]
        if s.lang == "c" and right and right[0] == ("o", "{") and s.close(right, 0) == len(right) - 1:
            R = right[1:-1]; V = s.hash([t for t in R if t[1] not in "{}" or t[0] != "o"], E)
        elif len(L) > 2 and L[0] == ("o", "("):          # my ($a, $b) = @_;
            N = [t[1] for t in L if t[0] == "v"]; X = E.get("#args") if right in ([("v", "@_")],) else [s.ev(a, E) for a in s.args(s.bare(right))]
            if len(N) > 1 and right and right != [("v", "@_")] and right[0] != ("o", "(") and (len(X or ()) == 1 or right[0][0] == "w"): X = [{HOLE}] * len(N)
            for i, n in enumerate(N): s.put(n, X[i] if X and i < len(X) and n[0] == "$" else set().union(*X[i:]) if X and n[0] in "@%" and X[i:] else {HOLE}, E); E.setdefault("#own", set()).add(n.strip("$@%")) if own else None
            return {HOLE}
        elif right == [("v", "@_")] and L and L[0][1][0] == "@": V = set().union(*E.get("#args", [{HOLE}]))
        elif right and right[0][0] == "c" : V = {HOLE}
        else: V = s.ev(right, E)
        if not L or L[0][0] not in "wv": return V
        n = L[0][1]; key = None
        if s.lang == "c" and left[0] == ("o", "*") and n in s.alias: s.put(s.alias[n], {HOLE}, E); return V
        if s.lang == "c" and ("o", "*") in left[1:] and right and right[0][0] == "w" and right[0][1] in E and right[0][1] != n and (len(right) == 1 or right[1][1] in "+-"): s.alias[n] = right[0][1]
        if s.lang == "c" and right and right[0][1] in ("strchr", "strrchr", "strstr", "strpbrk", "index", "rindex") and len(right) > 2 and right[2][0] == "w": s.alias[n] = s.alias.get(right[2][1], right[2][1])
        if s.lang == "c" and L[0][0] == "w" and len(L) > 2 and L[1][1] in (".", "->"): n = L[2][1]
        if own: E.setdefault("#own", set()).add(n.strip("$@%"))
        some = len(L) > 1 and L[1][1] in ("[", "{") and not own
        if some and s.lang != "c" and (x := s.ev(L[2:s.close(L, 1)], E)) and len(x) == 1: key = next(iter(x))
        if s.lang == "c" and some and right and right[0][0] == "n" and right[0][1] == "0" or s.lang == "c" and some and V == {""}:          # the end of a text; where exactly, is only known when it cuts off a line end
            if not any(t[1] in ("strcspn", "0") for t in left) and not (len(left) == 4 and left[2][0] == "n"): s.put(L[0][1], s.get(L[0][1], E) | {HOLE}, E)
            return V
        if s.lang == "c" and some and all(len(v) < 2 for v in V): V = {HOLE}          # one letter in a text: from here on it can be anything
        if op == ".=": V = s.mix([s.get(n, E), V]) | s.again(n, E)
        elif s.lang != "c" and any(t[0] in "wv" and t[1].strip("$") == n.strip("$") for t in right) and any(t[0] in "si" or t == ("o", ".") for t in right) or s.lang == "awk" and len(right) > 1 and right[0][1] == n and right[1][0] in "sw": V = V | s.again(n, E)
        elif op in ("+=", "-=", "*=", "|="): V = {HOLE} if op != "|=" else V
        if s.lang == "perl" and right and right[0] == ("o", "{") and n[0] in "$%" or s.lang == "perl" and n[0] == "%":
            A = s.args(s.bare(right)) if right and right[0][1] in ("(", "{") else []
            for a, b in zip(A[::2], A[1::2]):
                if len(a) == 1 and a[0][0] in "swi": E[n.strip("$%"), a[0][1]] = s.ev(b, E)
            E[n.strip("$%"), "#keys"] = {a[0][1] for a in A[::2] if len(a) == 1}
            V = set().union(*(s.ev(b, E) for b in A[1::2])) if A else V
        s.put(n, V, E, add=some or op in ("||=", "//=") or E.get("#else"), key=key); return V
    def change(s, left, right, E):
        L = [t for t in left if not (t[0] == "w" and t[1] == "my") and t[1] not in ("(", ")") or t[0] != "o" and t[1] != "my"]
        V = s.ev(left, E)
        if right and right[0][0] == "c" and right[0][1] and L:
            a, b, f = right[0][1]
            try:
                a = re.sub(r"\\z|\\Z", r"$", a); b2 = s.inside(b, {**E, **{str(i): {f"\1{i}"} for i in range(1, 6)}}) if "e" not in f else {HOLE}
                W = {re.sub(a, lambda m, r=r: re.sub("\1(\\d)", lambda q: m[int(q[1])] or "", r), v, count=0 if "g" in f else 1, flags=re.I if "i" in f else 0) for v in V for r in b2}
                if any(HOLE in v and v in W for v in V): W |= {HOLE}          # it may have changed the piece we cannot see
            except (re.error, IndexError): W = {HOLE}
            if "r" in f: return W
            n = next((t[1] for t in L if t[0] == "v"), None); s.put(n, W, E) if n else None; return W
        return {HOLE}
    # --- steps
    def open(s, F, M):
        for m in M:
            if "\0" in m: s.hard.add("write"); continue
            if re.search(r"[wa+>]", m.split(":")[0].split(",")[0]) and not m.strip().startswith("<"): s.say("write", F)
            if "|" in m: [shell(f, s.say) for f in few(F)]
    def program(s, X):
        """execl("cp", "cp", a, b, NULL) and system LIST"""
        for f in few(X[0], 4) if X else []:
            if f in ("sh", "/bin/sh", "bash", "/bin/bash") and len(X) > 2 and any("-c" in x for x in X): [shell(c, s.say) for c in few(X[-1])]; continue
            A = [sorted(few(x, 6)) for x in X[1:]]; line = lambda c: " ".join("'" + w.replace("'", "") + "'" for w in c)
            [shell(line((f, *c)), s.say) for c in itertools.islice(itertools.product(*A), 60)] if A else shell(line((f,)), s.say)
    def call(s, n, C, E):
        A = s.args(C); own = s.fun.get(n)
        if own:
            back = {}; V = s.go(n, [s.ev(a, E) for a in A], E, back)
            for i, W in back.items(): s.dest(A[i], W, E) if i < len(A) else None          # a text that the function filled in for us
            return V
        if s.lang == "perl": return s.word(n, C, E)[0]
        if n in ("sprintf", "snprintf", "asprintf") and s.lang == "c":
            k = 2 if n == "snprintf" else 1; V = s.fmt([s.ev(a, E) for a in A[k:]]); s.dest(A[0], V, E) if A else None; return {HOLE}
        if n in ("strcpy", "strncpy", "strlcpy", "stpcpy", "memcpy", "strcat", "strncat", "strlcat") and len(A) > 1:
            V = s.ev(A[1], E); V = V | {HOLE} if n in ("memcpy", "strncpy") and not any(t[1] in ("sizeof", "1") for a in A[2:] for t in a) else V; V = s.mix([s.ev(A[0], E), V]) | (s.again(A[0][-1][1], E) if A[0] else set()) if "cat" in n else V; s.dest(A[0], V, E); return V
        if n in ("fgets", "getline", "scanf", "fscanf", "read", "fread", "sscanf", "gets", "getcwd", "strftime", "readlink") and s.lang == "c":
            [s.dest(a, {HOLE}, E) for a in (A[1:] if "scanf" in n else A[:1])]; return {HOLE}
        X = [s.ev(a, E) for a in A]
        if s.lang == "awk":
            if n == "system": [shell(c, s.say) for c in few(X[0])] if X else None; return {HOLE}
            if n == "sprintf": return s.fmt(X)
            if n == "split" and len(A) > 1 and A[1]:
                sep = A[2][0][1] if len(A) > 2 and len(A[2]) == 1 else None; V = {y for x in X[0] for y in (x.split() if sep in (None, " ") else re.split(re.escape(sep) if len(sep) == 1 else sep, x) if sep else x)}; s.put(A[1][0][1], V or {HOLE}, E); return s.span({"1"}, {str(len(V))})
            if n in ("sub", "gsub", "gensub") and len(A) > 2:
                a = A[0][0][1] if len(A[0]) == 1 and A[0][0][0] in "rs" else None
                try: W = {re.sub(a, re.sub(r"(?<!\\)&", lambda m: "\\g<0>", r).replace("\\&", "&"), v, count=0 if n != "sub" else 1) for v in X[-1] if a for r in X[1]} or {HOLE}
                except re.error: W = {HOLE}
                if any(HOLE in v and v in W for v in X[-1]): W |= {HOLE}
                if n != "gensub" and len(A[2]) and A[2][0][0] == "w": s.put(A[2][0][1], W, E)
                return W
            if n in ("toupper", "tolower"): return {x.upper() if n == "toupper" else x.lower() for x in X[0]} if X else {HOLE}
            if n in KEEP: return X[0] if X else {HOLE}
            if n == "substr" and len(X) == 3 and all(len(x) == 1 for x in X):
                try: a, b, c = (next(iter(x)) for x in X); return {a[int(b) - 1:int(b) - 1 + int(c)]} if HOLE not in a else {HOLE}
                except ValueError: return {HOLE}
            var = any(s.T[i][1] == n and s.T[i + 1][1] == "=" for i in range(len(s.T) - 1)) and not any(t[1].startswith("@") for t in s.T)          # line = line (d < 10 ? " " : ""): a variable gets a value, a function never can. So this glues text together; the text itself stays unknown
            if n not in known.AWK and not var: s.strange.add("function " + n)
            return {HOLE}
        if n in ("fopen", "freopen", "fopen64") and len(X) > 1: s.open(X[0], X[1]); return {HOLE}
        if n in ("open", "open64", "openat") and X:
            k = n == "openat"; W = {t[1] for a in A[1 + k:] for t in a}; s.say("write", X[k]) if W & {"O_WRONLY", "O_RDWR", "O_CREAT", "O_TRUNC", "O_APPEND"} else None; return {HOLE}
        if n in ("system", "popen") and X: [shell(c, s.say) for c in few(X[0])]; return {HOLE}
        if n.startswith("exec") and len(n) < 8 and X:
            if n[4:5] == "v": V = E.get("#list", {}).get(A[1][0][1]) if len(A) > 1 and A[1] else None; s.program(V or X[:1])
            else: s.program([X[0]] + [x for a, x in zip(A[2:], X[2:]) if not any(t[1] == "NULL" for t in a) and a != [("n", "0")]])
            return {HOLE}
        for D, v in ((WRITES, "write"), (GONE, "delete"), (SET, "settings")):
            if n in D and len(X) > D[n]: s.say(v, X[D[n]]); return {HOLE}
        if n in ("rename", "link", "symlink", "renameat") and len(X) > 1: [(s.say("from", {a}) if n.startswith("rename") else None) for a in X[0]]; s.say("write", X[1]); return {HOLE}
        if n in ("mkdir", "mkdirat") and X: s.say("folder", X[0]); return {HOLE}
        if n in ("socket", "connect", "sendto", "send", "getaddrinfo", "gethostbyname"): s.say("send", HOLE); return {HOLE}
        if n not in known.C and n not in KEEP and n not in s.hold: s.strange.add("function " + n)
        if n in KEEP: return X[0] if X else {HOLE}
        return {HOLE}
    def dest(s, a, V, E):
        for t in a:
            if t[1] in s.alias: s.put(s.alias[t[1]], {HOLE}, E)          # writing through a pointer into another text
        if any(t == ("o", "+") for t in a): V = {HOLE}          # somewhere in the middle
        n = [t[1] for t in a if t[0] == "w"]
        if n: s.put(n[-1], V, E); E.setdefault("#filled", set()).add(n[-1])
    def go(s, n, X, E, back=None):
        """An own function: walk through it with these values"""
        N, B = s.fun[n]
        if E.get("#deep", 0) >= DEEP: return {HOLE}
        F = {"#deep": E.get("#deep", 0) + 1, "#args": X, "#own": set(N), "#back": set()}
        for i, p in enumerate(N): F[p] = X[i] if i < len(X) else ({HOLE} if s.lang != "awk" else set())
        if s.lang == "perl": F["_"] = {HOLE}
        s.run(B, F)
        if back is not None and s.lang == "c": back.update({i: F[p] for i, p in enumerate(N) if p in F.get("#filled", ())})
        return F["#back"] or {HOLE}
    def word(s, n, T, E):
        """Perl: a command with what follows it"""
        if T and T[0] == ("o", "(") and s.close(T, 0) == len(T) - 1: T = T[1:-1]
        cut_ = n.rsplit("::", 1)[-1]
        if n in s.fun: return s.go(n, [s.ev(a, E) for a in s.args(T)], E), 0
        if n in ("map", "grep", "sort", "first", "any") and T:
            if T[0] == ("o", "{"):
                e = s.close(T, 0); V = s.ev(T[e + 1:] if T[e + 1:e + 2] != [("o", ",")] else T[e + 2:], E)
                if n != "map": return V if n != "grep" else s.sieve(V, T[1:e]), 0
                E2 = {**E, "_": V}; Q = [q for q in s.split(T[1:e], (";",)) if q]; [s.line(q, E2) for q in Q[:-1]]; return s.ev(Q[-1], E2) if Q else set(), 0
            A = s.args(T); V = set().union(*(s.ev(a, E) for a in A[1:])) if len(A) > 1 else s.ev(T, E); return (s.sieve(V, A[0]) if n == "grep" and len(A) > 1 else V), 0
        if n == "shift":
            X = E.get("#args"); V = X.pop(0) if X else {HOLE}; return V, 0
        A = s.args(T); F = A[0] if A else []
        if n == "open" or n == "sysopen":
            X = [s.ev(a, E) if i or n == "sysopen" else set() for i, a in enumerate(A)]
            if n == "sysopen": W = {t[1] for a in A[2:] for t in a}; s.say("write", X[1]) if len(X) > 2 and W & {"O_WRONLY", "O_RDWR", "O_CREAT"} else None
            elif len(X) > 2:
                for m in X[1]:
                    if "|" in m: s.program(X[2:]) if len(X) > 3 else [shell(c, s.say) for c in X[2]]
                    elif re.match(r"\s*\+?>|\s*\+<", m): s.say("write", X[2])
            elif len(X) == 2:
                for x in X[1]:
                    m = re.match(r"\s*(\+?>>?|\+<)\s*(.*)", x, re.S); s.say("write", {m[2].strip()}) if m else shell(x.strip(" |"), s.say) if "|" in x else None
            return {HOLE}, 0
        X = [s.ev([t for t in a if t != ("o", "\\")], E) for a in A] if n not in ("unlink", "my") or A else []
        V = set().union(*X) if X else E.get("_", {HOLE})
        if cut_ in ("unlink", "rmdir", "remove_tree", "rmtree", "remove"): s.say("delete", V if cut_ in ("unlink", "rmdir") else {x.rstrip("/") for x in V}); return {HOLE}, 0
        if cut_ in ("rename", "move", "mv") and len(X) > 1: s.say("from", X[0]); [s.say("write", X[1], a if cut_ != "rename" else None) for a in X[0]]; return {HOLE}, 0
        if cut_ in ("copy", "cp", "link", "symlink", "syscopy") and len(X) > 1: [s.say("write", X[1], a) for a in X[0]]; return {HOLE}, 0
        if cut_ in ("chmod", "utime", "chown") and len(X) > 1: s.say("settings", set().union(*X[1 if cut_ == "chmod" else 2:]) or {HOLE}); return {HOLE}, 0
        if cut_ == "truncate" and X: s.say("write", X[0]) if HOLE not in X[0] else None; return {HOLE}, 0
        if cut_ in ("write_file", "store", "nstore", "append_file", "DumpFile", "write_text", "lock_store") and X: s.say("write", X[1] if "store" in cut_ and len(X) > 1 else X[0]); return {HOLE}, 0
        if cut_ in ("system", "exec", "readpipe"):
            if len(X) > 1 or F and F[0][0] in "vl" and F[0][1][:1] == "@": s.program(X if len(X) > 1 else E.get("#list", {}).get(F[0][1].strip("@")) or X)
            else: [shell(c, s.say) for c in few(V)]
            return {HOLE}, 0
        if cut_ in ("mkdir", "make_path", "mkpath"): s.say("folder", X[0] if cut_ == "mkdir" and X else V); return {HOLE}, 0
        if cut_ == "glob": return {y for x in V for y in (x.replace("*", HOLE).split() if "{" not in x else [HOLE])}, 0
        if cut_ in ("sprintf",): return s.fmt(X), 0
        if cut_ == "chr": return {chr(int(x)) if x.isdigit() and 31 < int(x) < 127 else HOLE for x in V}, 0
        if cut_ == "join" and any(t[0] == "v" and t[1][0] == "@" or t[0] == "w" and t[1] in ("map", "grep", "sort", "reverse", "split", "keys", "values") for a in A[1:] for t in a): return {HOLE}, 0          # how many there are, and in which order, is not known
        if cut_ == "join" and len(X) > 1: return s.mix([y for x in X[1:] for y in (x, X[0])][:-1]) if len(X) > 2 else ({HOLE} if len(X[1]) > 1 else X[1]), 0
        if cut_ == "basename" and X: E2 = {x.rstrip("/").rsplit("/", 1)[-1] for x in X[0]}; return ({re.sub("(?:" + "|".join(q if "\\" in q else re.escape(q) for q in set().union(*X[1:])) + ")$", "", x) for x in E2} if len(X) > 1 else E2), 0
        if cut_ == "dirname" and X: return {x.rsplit("/", 1)[0] if "/" in x else "." for x in X[0]}, 0
        if n in ("find", "finddepth") and T and T[0] == ("o", "{"):          # find({ wanted => sub {...} }, '.')
            C = T[1:s.close(T, 0)]; [s.run(C[i + 2:s.close(C, i + 1)], {**E, "_": {HOLE}}) for i, t in enumerate(C[:-1]) if t == ("w", "sub") and C[i + 1] == ("o", "{")]; return {HOLE}, 0
        if cut_ in ("push", "unshift") and F: v = next((t[1] for t in F if t[0] == "v"), None); s.put(v, set().union(*X[1:]) if X[1:] else set(), E, add=True) if v else None; return {HOLE}, 0
        if cut_ == "keys" and F: return E.get((F[-1][1].strip("%$@{}"), "#keys")) or s.glob.get((F[-1][1].strip("%$@{}"), "#keys")) or {HOLE}, 0
        if cut_ in ("return",): E.setdefault("#back", set()).update(V if T else set()); return V, 0
        if cut_ in ("uc", "lc", "ucfirst", "lcfirst"): return {{"uc": x.upper(), "lc": x.lower(), "ucfirst": x[:1].upper() + x[1:], "lcfirst": x[:1].lower() + x[1:]}[cut_] for x in V}, 0
        if cut_ in KEEP or cut_ in ("not",): return V, 0
        if cut_ == "split" and len(X) > 1: return {HOLE} if any(HOLE in x for x in X[1]) else {y for x in X[1] for y in x.split()}, 0
        if cut_ in ("readdir", "localtime", "time", "strftime", "readline"): return {HOLE}, 0
        if cut_ in ("tempfile", "tempdir", "tmpnam"): s.say("write", HOLE); s.say("delete", HOLE); return {HOLE}, 0
        if cut_ in ("mkfifo", "mknod", "creat", "sysopen", "dbmopen"): s.say("write", V); return {HOLE}, 0
        if cut_ in ("socket", "connect", "send", "getprint", "getstore", "mirror", "gethostbyname", "inet_aton"): s.say("send", HOLE); return {HOLE}, 0
        if cut_ in ("open2", "open3"): s.program(X[2 if cut_ == "open2" else 3:]); return {HOLE}, 0
        if cut_ == "syscall" or cut_ == "require" and T and T[0][0] != "w" and T[0][0] != "n": s.strange.add(cut_); return {HOLE}, 0
        if cut_ == "eval" and T and T[0] not in (("o", "{"), ("n", "0")): s.strange.add("eval of a text"); return {HOLE}, 0
        if cut_ == "do" and T and T[0][0] in "siv": s.say("run", V); return {HOLE}, 0
        if cut_ not in known.PERL and n not in known.MODS and not (n.isupper() or n[0].isupper() and not T): s.strange.add("function " + n)
        return {HOLE}, 0
    def sieve(s, V, T):
        """grep { /\\.txt$/ }: an unknown name that ends in .txt"""
        e = next((m[1] for t in T if t[0] == "r" for m in [re.search(r"\\(\.\w+)\)?\$$", t[1])] if m), None); return {x + e if x.endswith(HOLE) else x for x in V} if e else V
    def body(s):
        T, k, rest = s.T, 0, []; W = [t[1] if t[0] in "wv" else "" for t in T]; s.packs = {T[i + 1][1] for i, t in enumerate(T[:-1]) if t == ("w", "package")}; s.hold = set()
        head = set()
        for i, t in enumerate(T):          # numbers in the head of a for loop are handled there
            if t == ("w", "for") and i + 1 < len(T) and T[i + 1] == ("o", "("): head |= set(range(i + 1, s.close(T, i + 1)))
        s.counts = {T[j][1].strip("$") for i, t in enumerate(T) if t[0] == "o" and t[1] in ("++", "--", "+=", "-=") and i not in head for j in ((i - 1, i + 1) if t[1] in ("++", "--") else (i - 1,)) if 0 <= j < len(T) and T[j][0] in "wv"}
        for i, t in enumerate(T):          # a changing command that is handed on instead of called; code from elsewhere
            after = T[i + 1][1] if i + 1 < len(T) else ""
            if s.lang == "c" and t[0] == "w" and t[1] in CHANGES and after != "(": s.strange.add(t[1] + " handed on")
            if s.lang == "c" and t[1] in ("asm", "__asm__", "syscall", "dlopen", "dlsym"): s.strange.add(t[1])
            if s.lang == "c" and t == ("o", "(") and after == "*" and T[i + 2:i + 3] and T[i + 2][0] == "w" and [x[1] for x in T[i + 3:i + 5]] == [")", "("] and not (i and T[i - 1][0] == "w"): s.strange.add("a function called through a variable")
            if s.lang == "perl" and t[0] == "v" and t[1][0] == "&" and t[1].strip("&{}") not in {T[j + 1][1] for j in range(len(T) - 1) if T[j] == ("w", "sub")}: s.strange.add("a function called through a variable")
            if s.lang == "perl" and t == ("o", "&") and after in ("{", "$"): s.strange.add("a function called through a variable")
        if s.lang == "c" and re.search(r'(?m)^\s*#\s*include\s*"', s.code): s.strange.add("code from another file")
        while k < len(T):
            if s.lang == "perl" and T[k] == ("w", "sub") and k + 1 < len(T) and T[k + 1][0] == "w":
                j = k + 2
                while j < len(T) and T[j] != ("o", "{"): j += 1
                e = s.close(T, j); s.fun[T[k + 1][1]] = ([t[1].strip("$@%") for t in T[k + 2:j] if t[0] == "v" and len(t[1]) > 1], T[j + 1:e]); k = e + 1; continue
            if s.lang == "awk" and T[k][1] in ("function", "func") and k + 2 < len(T) and T[k + 2] == ("o", "("):
                e = s.close(T, k + 2); N = [t[1] for t in T[k + 3:e] if t[0] == "w"]; j = e + 1
                while T[j][1] == "\n": j += 1
                f = s.close(T, j); s.fun[T[k + 1][1]] = (N, T[j + 1:f]); k = f + 1; continue
            if s.lang == "c" and T[k][0] == "w" and k + 1 < len(T) and T[k + 1] == ("o", "("):
                e = s.close(T, k + 1)
                if e + 1 < len(T) and T[e + 1] == ("o", "{") and T[k][1] not in ("if", "while", "for", "switch"):
                    f = s.close(T, e + 1); N = [next((t[1] for t in reversed(a) if t[0] == "w"), "_") for a in s.args(T[k + 2:e])]; s.fun[T[k][1]] = (N, T[e + 2:f]); k = f + 1; rest.append(("o", ";")); continue
            rest.append(T[k]); k += 1
        E = s.glob; s.run(rest, E)
        if s.lang == "c":
            if "main" in s.fun: s.go("main", [{HOLE}, {HOLE}], E)
            else: [s.go(f, [], E) for f in s.fun]
        elif s.lang == "perl" :
            for f, (N, B) in s.fun.items():          # handed over by name: find(\&wanted, ".")
                if any(t[0] == "v" and t[1] == "&" + f for t in rest) : s.go(f, [], E)
    def again(s, n, E):
        """In a loop, and the text was not started anew inside it: it keeps growing"""
        n = n.strip("$@%"); return {HOLE} if any(o and o[2] and (o[0].get(n) or o[1].get(n)) is not None and (o[0].get(n) or o[1].get(n)) == (E.get(n) or s.glob.get(n)) for o in s.blocks) else set()
    def both(s, old, E):
        """After an if or a loop a name holds what it held before, or what it got inside"""
        for A, B in ((old[0], E), (old[1], s.glob)):
            for n, V in A.items():
                if isinstance(V, set) and n in B and B[n] != V and not (isinstance(n, str) and n[0] == "#"): B[n] = few(V | B[n])
    def run(s, T, E):
        """Statement by statement"""
        k, now, blocks = 0, [], []; T = T + [("o", ";")]
        while k < len(T):
            t = T[k]
            if t[0] == "o" and t[1] in ("(", "["): e = s.close(T, k); now += T[k:e + 1]; k = e + 1; continue
            if t == ("o", "{") and now and not (now[0][1] in ("if", "while", "for", "foreach", "else", "elsif", "do", "unless", "until", "BEGIN", "END", "switch") or s.lang == "awk") and (s.lang == "perl" or now[-1] == ("o", "=") or now[-1][1] in ("]",)):
                e = s.close(T, k); C = T[k + 1:e]
                if s.lang == "perl" and now[-1][1] in ("map", "grep", "sort", "first", "any", "all", "none"): now += T[k:e + 1]
                elif s.lang == "perl" and any(x == ("o", ";") for x in C) or now[-1] == ("w", "sub"): s.run(C, {**E, "_": {HOLE}}) if now[-1] == ("w", "sub") or now[-1][1] in ("eval", "do") else s.run(C, E); now += [("n", "0")]
                else: now += T[k:e + 1]
                k = e + 1; continue
            if t[0] == "o" and (t[1] in (";", "{", "}") or t[1] == "\n" and not (now and now[-1][0] == "o" and now[-1][1] in (",", "&&", "||"))):
                if t[1] == "{": blocks.append((dict(E), dict(s.glob), now[0][1] in ("while", "until", "for", "foreach", "do")) if now and now[0][1] in ("if", "elsif", "else", "unless", "while", "until", "for", "foreach", "do") or s.lang == "awk" and now and now[-1] == ("o", ")") else None); s.blocks.append(blocks[-1])
                if now: s.line(now, E, k + 1 < len(T))
                if t[1] == "}" and blocks: old = blocks.pop(); s.blocks.pop(); old and s.both(old, E)
                now = []; k += 1; continue
            if t[1] == "else" and t[0] == "w" and now: s.line(now, E, True); now = [t]; k += 1; continue
            now.append(t); k += 1
    def line(s, T, E, more=False):
        if T and T[0] == ("w", "else") and len(T) > 1 and T[1][1] not in ("if", "{") and not E.get("#in"): old = (dict(E), dict(s.glob)); E["#in"] = True; s.line(T, E, more); E["#in"] = False; s.both(old, E); return
        E["#else"] = False
        while T and (T[0][0] == "w" and T[0][1] in ("else", "do", "BEGIN", "END", "static", "extern") or T[0][1] in (")", "\n", "!")):
            if T[0][1] == "else": E["#else"] = True
            T = T[1:]
        if not T: return
        h = T[0][1]
        if T[0][0] == "w" and h in ("for", "foreach", "while", "if", "elsif", "unless", "until", "switch"):
            j = next((i for i, t in enumerate(T) if t == ("o", "(")), None)
            if j is None: return
            e = s.close(T, j); C, rest = T[j + 1:e], T[e + 1:]
            if h in ("for", "foreach"):
                P = s.split(C, (";",))
                if len(P) == 3 and not P[0]: [s.put(t[1], {HOLE}, E) for t in P[1] if t[0] in "wv" and all(v.isdigit() for v in s.get(t[1], E) if v != HOLE)]          # for (; i < n; i++)
                elif len(P) == 3:
                    s.ev(P[0], E); a = [t for t in P[0] if t[0] in "wv" and t[1] not in ("int", "my", "size_t", "long", "unsigned")]; Q = s.split(P[1], ("<", "<=", ">", ">=", "!="))
                    if a and len(Q) != 2: s.put(a[0][1], {HOLE}, E)
                    if a and len(Q) == 2:
                        up = s.ev(Q[1], E) if Q[1] else {HOLE}; low = s.get(a[0][1], E); V = s.span(low, {str(int(x) - (("o", "<") in P[1])) if x.lstrip("-").isdigit() else x for x in up}); s.put(a[0][1], V or {HOLE}, E)
                elif s.lang == "awk" and ("w", "in") in C: s.put(C[0][1], {HOLE}, E)
                elif s.lang == "perl": v = next((t[1] for t in T[1:j] if t[0] == "v"), "$_"); s.put(v, s.ev(C, E), E)
            else:
                m = [t for t in C if t == ("o", "=")]
                if h == "while" and s.lang == "perl" and (("o", "<") in C or any(t[0] == "w" and t[1] == "readdir" for t in C) and not m): E["_"] = {HOLE}
                if s.lang == "awk":
                    s.pipe(C, E); [s.pipe(C[i + 1:s.close(C, i)], E) for i, t in enumerate(C) if t == ("o", "(") and ("w", "getline") in C[i:s.close(C, i)]]
                s.ev(C, E)
            if rest: old = (dict(E), dict(s.glob), h in ("for", "foreach", "while", "until")); s.blocks.append(old); s.line(rest, E); s.blocks.pop(); s.both(old, E)
            return
        if s.lang == "awk":
            if h in ("print", "printf") or any(t == ("o", "|") for t in T) or ("w", "getline") in T: return s.pipe(T, E)
            if h == "return": E.setdefault("#back", set()).update(s.ev(T[1:], E)) if T[1:] else None; return
            if h == "delete": return
        if s.lang == "perl":
            deep = 0
            for i, t in enumerate(T):          # do this if that
                if t[0] == "o" and t[1] in "([{": deep += 1
                elif t[0] == "o" and t[1] in ")]}": deep -= 1
                elif not deep and i and t[0] == "w" and t[1] in ("if", "unless", "for", "foreach", "while", "until"):
                    if t[1] in ("for", "foreach"): V = s.ev(T[i + 1:], E); old = E.get("_"); E["_"] = V; s.line(T[:i], E); E["_"] = old or {HOLE}
                    else: s.ev(T[i + 1:], E); past = (dict(E), dict(s.glob)); s.line(T[:i], E); s.both(past, E)
                    return
            if h == "return": E.setdefault("#back", set()).update(s.ev(T[1:], E)) if T[1:] else None; return
            if h in ("use", "require") and len(T) > 1 and T[1][0] == "w" and T[1][1] not in known.MODS and not re.match(r"v\d", T[1][1]) and T[1][1] not in s.packs: s.strange.add("library " + T[1][1])
            if h in ("use", "no", "package", "require", "last", "next"): return
            if T[0] == ("o", "*") and ("o", "=") in T: s.strange.add("a name put on another command")
            for q in s.split(T, ("or", "and")):
                if not q: continue
                if q[0][0] == "w" and q[0][1] in ("print", "printf", "say", "die", "warn", "close", "my") and ("o", "=") not in q: [s.ev(a[s.close(a, 0) + 1 if a[0] == ("o", "{") else 1 if a[0][0] == "v" and len(a) > 1 and a[1][0] != "o" else 0:], E) for a in s.args(q[1:])]; continue
                L = [("o", "=")]; m = [i for i, t in enumerate(q) if t in L]
                if m and q[0][0] == "v" and q[0][1][0] == "@" or m and len(q) > 1 and q[1][0] == "v" and q[1][1][0] == "@": E.setdefault("#list", {})[next(t[1] for t in q if t[0] == "v").strip("@")] = [x for a in s.args(s.bare(q[m[0] + 1:])) for x in ([{w} for w in a[0][1].split()] if len(a) == 1 and a[0][0] == "l" else [s.ev(a, E)])]
                if len(q) == 1 and q[0][0] == "w": s.word(q[0][1], [], E); continue
                s.ev(q, E)
            return
        if h == "return": E.setdefault("#back", set()).update(s.ev(T[1:], E)) if T[1:] else None; return
        m = next((i for i, t in enumerate(T) if t == ("o", "=")), None)
        if m and T[m + 1:m + 2] == [("o", "{")]: n = next((t[1] for t in T[:m] if t[0] == "w" and t[1] not in ("char", "const", "static", "struct", "int")), None); E.setdefault("#list", {})[n] = [s.ev(a, E) for a in s.args(T[m + 2:-1]) if a and not any(t[1] == "NULL" for t in a)]
        if m and T[0][0] == "w" and len(T) > 1 and T[0][1] in ("char", "const", "int", "FILE", "size_t", "long", "unsigned", "struct", "pid_t") or m:
            for q in s.args(T): s.ev(q, E)
            return
        if h in ("char", "int", "struct", "FILE", "const", "size_t", "typedef", "long", "unsigned"): return
        s.ev(T, E)
    def pipe(s, T, E):
        """awk: print x > file, print x | "command", "command" | getline, getline line < file"""
        if ("w", "getline") in T:
            Q = s.split(T, ("|",)); G = [i for i, t in enumerate(T) if t == ("w", "getline")][0]
            if len(Q) > 1: [shell(c, s.say) for c in few(s.ev(Q[0], E))]
            if G + 1 < len(T) and T[G + 1][0] == "w": s.put(T[G + 1][1], {HOLE}, E)
            else: E["$0"] = {HOLE}
            return
        for q in s.split(T, ("|",))[1:2]: [shell(c, s.say) for c in few(s.ev(q, E))] if q else None; T = s.split(T, ("|",))[0]
        if T and T[0][1] in ("print", "printf"):
            Q = s.split(T, (">", ">>"))
            if len(Q) > 1 and Q[-1]: s.say("write", s.ev(Q[-1], E)); T = Q[0]
            [s.ev(a, E) for a in s.args(T[1:])]
        elif T: s.ev(T, E)
def steps(code, lang):
    try: w = Walk(code, lang)
    except (Stop, RecursionError, IndexError, StopIteration, ValueError, KeyError, TypeError, AttributeError) as e: return None
    D = lambda v: "delete" if v == "from" else v          # after a rename the old name is gone
    return {(D(v), f) for v, f in w.out}, set(map(D, w.hard)), w.strange, {f for f, l in w.life.items() if l == ["write", "delete"] and HOLE not in f and "*" not in f}
