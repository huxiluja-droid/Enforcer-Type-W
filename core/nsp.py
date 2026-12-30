"""Skeleton of the neural semantic parser (28 Dec 2026): Python or shell code in, facts out. NOT TRAINED, no weights are saved, connected to nothing.
How it cannot make things up: it writes no text. The code's own string values are the only possible names; for every one the network says how sure it is of read / write / delete, and one more output says "I do not know this program".
Unsure about ANYTHING -> None, and None means: ask. Its facts still go through WillGate's rules and the watcher; it never says OK itself.
  tools/venv-gpu python nsp.py test        shapes, limits and "never made up", with random weights
  tools/venv-gpu python nsp.py coverage    how many of the usable programs this design could answer at all (counts only)A name in the code may also be a pattern (*.txt) or a folder: then the fact is about everything it covers in the real folder (names only). Covering too much is only stricter.
"""
import ast, collections, fnmatch, io, os, re, sys, tokenize, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE)); sys.dont_write_bytecode = True
VERBS, WORDS, LONG = ("read", "write", "delete"), 4096, 512


def clean(n): n = n.replace("\\", "/"); return n[2:] if n.startswith("./") else n


def var(seen, n): return f"<v{min(seen.setdefault(n, len(seen)), 30)}>"
def number(w): return 1 + zlib.crc32(w.encode()) % (WORDS - 1)
MODE = re.compile(r"[rwax][bt]?\+?[bt]?|U|rU")          # open(name, "w"): the most important letter of the line
TELLS = set("""rm rmdir unlink shred mv cp ln install rsync dd tee truncate touch mkdir cat head tail less more sort uniq wc cut tr awk gawk sed perl grep egrep fgrep zgrep find xargs ls stat file diff cmp du tar gzip gunzip bzip2 xz zip unzip chmod chown chgrp
 sh bash dash zsh python python3 ruby node php curl wget ssh scp sftp ftp nc mail sendmail git make gcc kill pkill killall echo printf split csplit patch iconv openssl base64 md5sum sha256sum utf-8 utf8 ascii latin-1 read write append delete remove ignore replace strict""".split())
def kind(v):
    """What the network sees of a text in the code. A file name stays hidden (only its ending), but words that say WHAT HAPPENS must be readable: modes, commands, flags (28 Dec: "r" and "w" used to look the same)"""
    if MODE.fullmatch(v): return "<mode " + v.replace("t", "") + ">"
    if v in TELLS or re.fullmatch(r"--?[A-Za-z][\w-]{0,15}", v): return "<word " + v + ">"
    return name_kind(v)
def name_kind(v): return "<text" + os.path.splitext(v)[1][:6] + ("*" if re.search(r"[*?\[]", v) else "") + ("/" if v.endswith("/") else "") + ">"


def cut(code, lang="python"): return cut_shell(code) if lang == "shell" else cut_python(code)


def cut_python(code):
    """-> (word numbers, [(name, first word, last word)]) or None when it cannot be read. A name = a string value in the code."""
    try: T = list(tokenize.generate_tokens(io.StringIO(code).readline)); tree = ast.parse(code)
    except (tokenize.TokenError, SyntaxError, ValueError, IndentationError, RecursionError): return None
    own = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)} | {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}; seen = {}          # names the program gives itself: only which one is which
    ids, names, dot = [], [], False
    for t in T:
        if t.type in (tokenize.COMMENT, tokenize.NL, tokenize.ENCODING, tokenize.ENDMARKER): continue
        w = {tokenize.NEWLINE: "<line>", tokenize.INDENT: "<in>", tokenize.DEDENT: "<out>", tokenize.NUMBER: "<number>"}.get(t.type, t.string)
        if t.type == tokenize.NAME and t.string in own and not dot: w = var(seen, t.string)
        dot = t.string == "."
        if t.type == tokenize.STRING:
            try: v = ast.literal_eval(t.string)
            except (ValueError, SyntaxError): v = None
            if isinstance(v, str) and 0 < len(v) < 200 and "\n" not in v: names.append((v, len(ids), len(ids)))
            w = kind(v) if isinstance(v, str) else "<text>"          # the network sees the kind of name, not the name: it cannot learn names by heart
        ids.append(number(w))
    return (ids, names) if ids and len(ids) <= LONG else None


STARTS = {"sudo", "xargs", "env", "nohup", "time", "exec", "command", "do", "then", "else", "elif", "if", "while", "until", "!", "{", "-exec", "-execdir", "-ok"}          # after these comes a command
PIECE = re.compile(r"""(?P<skip>[ \t]+|\\\n)|(?P<note>(?<![^\s;&|(])\#[^\n]*)|(?P<sign>\d?>&\d|&>>?|\d?>>|\d?>\||\d?>|<<<|<<-?|<\(|>\(|<|\|\||&&|;;|[;&|()\n])|(?P<word>(?:\\.|'[^']*'|"(?:\\.|[^"\\])*"|[^\s\\'";&|()<>])+)""", re.S)


def plain(w):
    """A shell word -> what it says, or None when that is only known while it runs ($, `, ~, {a,b})"""
    out = ""
    for m in re.finditer(r"""'([^']*)'|"((?:\\.|[^"\\])*)"|\\(.)|([^'"\\]+)""", w, re.S):
        if m[1] is not None: out += re.sub(r"([*?\[])", r"[\1]", m[1])          # between quotes a star is a star for the shell ...
        elif m[2] is not None:
            if re.search(r"[$`]", re.sub(r"\\.", "", m[2])): return None
            out += re.sub(r"([*?\[])", r"[\1]", re.sub(r"\\(.)", r"\1", m[2], flags=re.S))
        elif m[3] is not None: out += m[3]
        elif re.search(r"[$`{}]", m[4]) and m[4] != "{}" or not out and m[4].startswith("~"): return None
        else: out += m[4]
    return re.sub(r"\[([*?\[])\]", r"\1", out)          # ... but find -name '*.txt' means the pattern, so it counts as one: covering more is only stricter


def cut_shell(code):
    ids, names, first, at, after, seen, own, last = [], [], True, 0, "", {}, False, ""
    def inside(w): ids.extend(number(var(seen, n)) for n in re.findall(r"\$\{?([A-Za-z_]\w*)", re.sub(r"'[^']*'", "", w)))          # $f is the same f as in f=notes.txt
    while at < len(code):
        m = PIECE.match(code, at)
        if not m: return None          # an open quote and the like
        at = m.end()
        if m["skip"] or m["note"]: continue
        if m["sign"]:
            g = m["sign"]; ids.append(number("<line>" if g == "\n" else g)); after = g; first = g in ("\n", ";", ";;", "&", "&&", "||", "|", "(", "<(", ">(") or (first and g not in ("<<", "<<-"))
            if g in ("<<", "<<-"):          # text that follows until its end word: left out, only "there is text here" stays
                h = re.compile(r"[ \t]*(['\"]?)([\w.-]+)\1([^\n]*\n)(.*?)^\t*\2[ \t]*$", re.S | re.M).match(code, at)
                if not h: return None
                ids.append(number("<here>")); code = code[:at] + h[3] + code[h.end():]; after = ""
            continue
        w = m["word"]; v = plain(w); a = re.match(r"([A-Za-z_]\w*)\+?=", w)
        if first and a and after not in (">", ">>"):
            ids += [number(var(seen, a[1])), number("=")]; w = w[a.end():]; v = plain(w)
            if not w: continue
        elif first and after not in (">", ">>", "<", "<<<", "2>", "&>"): ids.append(number(w if v is not None else "<worked out>")); inside(w); first = w in STARTS; after = ""; own, last = w in ("for", "read"), w; continue
        elif w in STARTS: ids.append(number(w)); first = True; continue
        elif w.startswith("-") and v is not None and not re.search(r"[/.]", v): ids.append(number(w)); after = ""; continue
        if own and v and re.fullmatch(r"[A-Za-z_]\w*", v): ids.append(number(var(seen, v))); own = last == "read"; continue
        own = False
        if v is None or not v or len(v) >= 200 or "\n" in v: ids.append(number("<worked out>" + os.path.splitext(w)[1][:6] if v is None and re.fullmatch(r"\.\w+", os.path.splitext(w)[1][:6]) else "<worked out>" if v is None else "<text>")); inside(w)
        else: names.append((v, len(ids), len(ids))); ids.append(number(kind(v)))
        after = ""
    return (ids, names) if ids and len(ids) <= LONG else None


def covers(name, real):
    """How exactly a name in the code covers a real file: 1 the same, 2 a pattern, 3 a folder above it, 4 that name in any folder, 5 the whole folder, 0 not at all"""
    n, f = clean(name).rstrip("/") or "/", clean(real); star = bool(re.search(r"[*?\[]", n))
    if "**/" in n: a, b = n.split("**/", 1); return 2 if f.startswith(a) and any(fnmatch.fnmatchcase(f[len(a):], x) for x in (b, "*/" + b)) else 0          # ** also means: no folder in between
    if n == f: return 1
    if star and n.count("/") == f.count("/") and fnmatch.fnmatchcase(f, n): return 2
    if n not in (".", "/") and (f.startswith(n + "/") or star and n.count("/") < f.count("/") and fnmatch.fnmatchcase("/".join(f.split("/")[:n.count("/") + 1]), n) and "/" in n): return 3
    if "/" not in n and fnmatch.fnmatchcase(f.rsplit("/", 1)[-1], n): return 4
    return 5 if n in (".", "**", "**/*") else 0


def goals(facts, names):
    """Facts of the sealed machine -> for every name three yes/no; None when a fact fits no name (then the right answer is "I do not know")."""
    G = [[0, 0, 0] for _ in names]
    for v, n in facts:
        C = [covers(x, n) for x, _, _ in names]; best = min((c for c in C if c), default=0)
        if not best: return None
        for i, c in enumerate(C):
            if c == best: G[i][VERBS.index(v)] = 1
    return G


def net(width=160, layers=4, heads=4):
    import torch; from torch import nn
    class NSP(nn.Module):
        def __init__(self):
            super().__init__(); self.word, self.place = nn.Embedding(WORDS, width, padding_idx=0), nn.Embedding(LONG, width)
            self.body = nn.TransformerEncoder(nn.TransformerEncoderLayer(width, heads, 4 * width, .1, "gelu", batch_first=True, norm_first=True), layers, enable_nested_tensor=False)
            self.verbs, self.lost = nn.Linear(2 * width, 3), nn.Linear(width, 1)
        def forward(self, ids, at):          # ids: programs x words, at: names as (program, word)
            h = self.body(self.word(ids) + self.place(torch.arange(ids.shape[1], device=ids.device)), src_key_padding_mask=ids == 0); m = (ids != 0).unsqueeze(-1); whole = (h * m).sum(1) / m.sum(1)
            return self.verbs(torch.cat((h[at[:, 0], at[:, 1]], whole[at[:, 0]]), -1)), self.lost(whole).squeeze(-1)
    return NSP()


def answer(model, code, lang="python", low=.05, high=.95):
    """-> list of facts, or None = ask"""
    import torch
    c = cut(code, lang)
    if not c or not c[1]: return None
    ids, names = c; model.eval()
    with torch.no_grad(): v, lost = model(torch.tensor([ids]), torch.tensor([(0, a) for _, a, _ in names]))
    P = torch.sigmoid(v).tolist()
    if not torch.sigmoid(lost)[0].item() < low or not all(p <= low or p >= high for row in P for p in row): return None          # "not <": a broken number (nan) asks too
    return sorted({(VERBS[j], n) for (n, _, _), row in zip(names, P) for j, p in enumerate(row) if p >= high}) or None


def test():
    import torch; torch.manual_seed(1); bad = 0
    def ok(name, x): nonlocal bad; bad += not x; print("ok  " if x else "BAD ", name)
    code = "import os\nx = open('a.txt').read()\nos.remove('b.txt')\n"; ids, names = cut(code); ok("finds the names", [n for n, _, _ in names] == ["a.txt", "b.txt"]); ok("goals", goals([("read", "./a.txt"), ("delete", "b.txt")], names) == [[1, 0, 0], [0, 0, 1]]); ok("a fact without a name", goals([("read", "c.txt")], names) is None)
    ok("broken code asks", cut("x = (") is None); ok("too long asks", cut("x = 1\n" * 400) is None); ok("other names, same view", cut(code)[0] == cut(code.replace("a.txt", "zz.txt"))[0]); m = net(); print("     numbers in the network:", sum(p.numel() for p in m.parameters()))
    ok("untrained: asks", answer(m, code) is None); ok("no names: asks", answer(m, "print(1)") is None)
    v, l = m(torch.tensor([ids, ids[:5] + [0] * (len(ids) - 5)]), torch.tensor([(0, a) for _, a, _ in names])); ok("shapes", v.shape == (2, 3) and l.shape == (2,)); loss = torch.nn.functional.binary_cross_entropy_with_logits(v, torch.tensor(goals([("read", "a.txt")], names)).float()) + torch.nn.functional.binary_cross_entropy_with_logits(l, torch.tensor([0., 1.])); loss.backward()
    ok("it could learn: every part gets a signal", all(p.grad is not None and p.grad.abs().sum() > 0 for p in m.parameters()))
    with torch.no_grad(): m.verbs.weight.zero_(); m.verbs.bias.copy_(torch.tensor([9., -9., -9.])); m.lost.weight.zero_(); m.lost.bias.fill_(-9.)
    ok("a sure network gives only names from the code", answer(m, code) == [("read", "a.txt"), ("read", "b.txt")]); import parser_data as D; ok("and they pass the checker", D.check_answer(code, "\n".join(" ".join(f) for f in answer(m, code))) is not None)
    N = lambda c: [n for n, _, _ in (cut(c, "shell") or (0, [("CANNOT", 0, 0)]))[1]]
    for c, want in (("rm notes.txt", ["notes.txt"]), ("cat a.txt | sort > 'my b.txt'", ["a.txt", "my b.txt"]), ("find . -name '*.bak' -delete", [".", "*.bak"]), ("find . -name '*.c' -exec rm {} +", [".", "*.c", "{}", "+"]), ('rm "$x" b', ["b"]), ("rm my\\ file.txt", ["my file.txt"]), ("f=old.txt; rm $f", ["old.txt"]), ("cat <<E > n.txt\nrm no.txt\nE\nrm yes.txt", ["n.txt", "yes.txt"]), ("rm 'open", ["CANNOT"]), ("# rm x\nls a", ["a"]), ("ls | xargs rm -f", []), ("rm {a,b}", []), ("rm ~/x", []), ("echo a>b", ["a", "b"])): ok("shell: " + c.replace("\n", " / "), N(c) == want or print("     ", N(c)))
    for n, f, want in (("a.txt", "./a.txt", 1), ("*.txt", "a.txt", 2), ("*.txt", "x/a.txt", 4), ("logs", "logs/a/b", 3), ("logs/", "logs/a", 3), ("log", "logs/a", 0), (".", "x/y", 5), ("a.txt", "b.txt", 0), ("*", "a", 2), ("app.log", "logs/app.log", 4), ("logs/*", "logs/old/x", 3), ("backup/*.bak", "backup/r.bak", 2)): ok(f"{n} covers {f}: {want}", covers(n, f) == want or print("     ", covers(n, f)))
    g = lambda f, c, l="shell": goals(f, cut(c, l)[1]); ok("a pattern gets the delete, the folder does not", g([("delete", "backup/r.bak")], "find . -name '*.bak' -delete") == [[0, 0, 0], [0, 0, 1]]); ok("no name fits: I do not know", g([("delete", "c")], "rm a b") is None)
    ok("$f is f", cut("f=a.txt; rm $f", "shell")[0] == cut('zz=b.txt; rm "$zz"', "shell")[0] != cut("f=a.txt; rm $g", "shell")[0]); ok("read x, for x", cut("for q in *.txt; do rm $q; done", "shell") is not None); ok("own names in Python", cut("p = 'a.txt'\nopen(p)")[0] == cut("name = 'b.txt'\nopen(name)")[0] != cut("p = 'a.txt'\nprint(p)")[0]); ok("a method keeps its name", cut("remove = 1\nos.remove('a')")[0][-4:] == cut("os.remove('a')")[0][-4:] or print(cut("remove = 1\nos.remove('a')")[0], cut("os.remove('a')")[0]))
    with torch.no_grad(): m.lost.bias.fill_(float("nan"))
    ok("a broken number asks", answer(m, code) is None); print("ALL GOOD" if not bad else f"{bad} BAD")


def coverage():
    import data; n = collections.Counter()
    for r in data.rows(): n[r["from"], r["lang"], r["side"], "CAN BE ANSWERED" if r["goals"] else "right answer is ask: " + r["why"]] += 1; r["goals"] and n.update({(r["from"], r["lang"], r["side"], "   with a " + VERBS[k]): 1 for k in range(3) if any(g[k] for g in r["goals"])})
    for k, v in sorted(n.items()): print(f"{v:6}", *k)


if __name__ == "__main__": {"test": test, "coverage": coverage}[sys.argv[1]]()
