"""THE READER (content checker), second version for Enforcer v0.5, 30 Dec 2026. First drawn up by four Qwens. Connected to NOTHING. Not used on real files before January (user).
     look(path) -> {"answer": "nothing found" | "ask", "reason": one of REASONS or "", "sha256": of exactly the bytes read, or ""}
     look_many([path, ...]) -> {path: the same}          one process for all of them
Rules of the user: fixed rules only, no AI reads the file. Never a word, number, place or count from the file. Own process: no network, no writing, limits on time and memory. Any doubt = ask. It can only add a question: added().
"nothing found" is NOT a promise that the file is safe."""
import functools, hashlib, json, os, re, stat, subprocess, sys
SIZE, SECONDS, MEMORY, LINE = 1 << 20, 10, 256 << 20, 20000          # guesses, to be measured in January
KEY, TOKEN, LOGIN, UNREAD, FAILED = REASONS = ("a private key", "an access key for a service", "a password", "it can't be read as text", "the check did not finish")
PEM = re.compile(r"^[ \t>]*-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY(?: BLOCK)?-----[ \t\r]*\n[ \t>]*\S|^PuTTY-User-Key-File-\d|\bAGE-SECRET-KEY-1[A-Z0-9]{50}|-----BEGIN [A-Z0-9 ]{0,40}PRIVATE KEY-----\\n\S", re.M)          # with something under it: a manual that only quotes the line is left alone
TOKENS = re.compile(r"(?<![A-Za-z0-9_-])(?:A[KS]IA[A-Z2-7]{16}|gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,99}|glpat-[A-Za-z0-9_-]{20,60}|npm_[A-Za-z0-9]{36}|[sr]k_live_[A-Za-z0-9]{24,99}|AIza[A-Za-z0-9_-]{35}|xox[abeprs]-[A-Za-z0-9-]{20,99}|sk-(?:ant-|proj-)?[A-Za-z0-9_-]{32,200}|hf_[A-Za-z0-9]{34}|SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}|[0-9]{8,10}:AA[A-Za-z0-9_-]{33})(?![A-Za-z0-9_-])|discord(?:app)?\.com/api/webhooks/\d{10,25}/[A-Za-z0-9_-]{30,99}|hooks\.slack\.com/services/T[A-Z0-9]{6,12}/B[A-Z0-9]{6,12}/[A-Za-z0-9]{20,30}")
BEARER = re.compile(r"\bauthorization[\"']?[ \t]{0,4}[:=][ \t]{0,4}[\"']?(?:bearer|basic|token)[ \t]{1,4}([A-Za-z0-9_.~+/-]{16,999}=*)|\bbearer[ \t]+([a-z]{3,12}(?:-[a-z]{3,12}){3,6}|(?=\S*\d)[A-Za-z0-9_.~+/-]{20,999}=*|[a-z]{3,12}\d{3,6})(?=[\s\"'`,;)]|$)", re.I)
URL = re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://[^\s/?#@:\"'<>]{1,99}:([^\s/?#@\"'<>]{1,99})@", re.I)
LOOSE = re.compile(r"(?<![A-Za-z0-9_+/=.%&?-])[A-Za-z0-9_-]{24,64}(?![A-Za-z0-9_+/=.%-])")          # one long word that looks like dice
NAME = r"(?:pass(?:word|wort|wd|phrase|code|key)?|pwd|pw|kennwort|wachtwoord|contrase[nñ]a|mot[ _-]?de[ _-]?passe|mdp|senha|api[ _-]?(?:key|token|secret)|(?:secret|private|access|auth|client|encryption|signing|license|account)[ _-]?(?:key|token|secret)|secret|token|credentials?)"
WORD = re.compile(r"(?:(?<![A-Za-z0-9])|(?<=[a-z])(?=[A-Z])|(?<![A-Za-z])[A-Z]{2,9}(?=PASS))" + NAME + r"(?![_-]?(?:\w*env|placeholder|file|path|name|field|hint|url|length|policy|type|format|store|manager|reset|change|expir\w*|age|min\w*|max\w*|id|var|ref|alias|quelle|fuente|origen|bron|hash\w*|header)\b)(?![ _-]?(?:id|variable|ref|header|alias|quelle|fuente|vault|provider|sha-?\d*|md5|bcrypt|hash|algorithm|store|policy|check|source|rotat\w*|prompt|rules?|dort|here|hier|aqu[ií]|ici|is|was)\b[^:=]{0,30}[:=])(?:[ _-][A-Za-z0-9]{1,12}){0,2}[\"']?[ \t]{0,9}(?:=>|:=?|=)[ \t]{0,9}(?:([\"'])([^\"'\n]{4,120})\1|([^\s\"',;#<>]{6,99}))", re.I)
HINTS = r"(?<![A-Za-z0-9])(?:" + NAME + r"|log ?in|zugang\w*|zugriff\w*|kennung|anmeld\w*|inlog\w*|acc[eè]s|acceso|credencial\w*|cl[eé]|clave|sleutel|schl[uü]ssel|key|creds?|sso|vpn|wi-?fi|wlan|wpa2?|portaa?l|auth|account|compte|konto|cuenta|admin\w*|router|routeur|banque|bank(?:ing)?|clef|llave|alarm\w*|nas)(?![A-Za-z]|_(?:id|name|file|path|env|url)\b)"
TOLD = re.compile(r"(?<![A-Za-z])" + NAME + r"(?:[^\n.:;=]{0,50}[ \t]|[ \t]*\r?\n?[ \t]*)(?:is|ist|est|es|lautet|war|was)[ \t]*:?[ \t]*[\"'`]?([^\s\"'`,;]{6,64})", re.I)          # also over the end of a line; only for a word that looks made
PARAM = re.compile(r"<([\w-]*name)>[^<\n]{0,40}?" + NAME + r"\s*</\1>\s*<([\w-]*value)>\s*([^<\s]{4,99})\s*</\2>|\b(?:name|key|id)=[\"'][^\"'\n]{0,40}?" + NAME + r"[\"'][^<>\n]{0,40}?\bvalue=[\"']([^\"'\n]{4,99})[\"']", re.I)
HASHED = re.compile(r"\b(?:pbkdf2_)?sha\d+\$[0-9A-Za-z+/=$.]{16,}|\$(?:2[abxy]|argon2\w*|5|6|y|1|apr1)\$(?:[^\s'\",;)]|,(?=\w+=\d))+")          # a password that was made unreadable: no password stands there
CAP = re.compile(r"(?<![\w./@#-])[A-Z][a-z]{3,11}\d{2,4}[!#_*%&$](?![\w./@-])")          # Ginger15_
USER = re.compile(r"(?<![A-Za-z])(?:user(?:name)?|usuario|gebruiker|benutzer|utilisateur|login)[ \t]*[:=]?[ \t]*[\w.@-]{2,40}[ \t]*$", re.I | re.M)
SAID = re.compile(r"(?<![A-Za-z])(?:password|passwort|passphrase|passcode|pin|pw)[ \t]{1,3}(?:is|ist|was|=>?|->)[ \t]{0,3}[\"']?([^\s\"',;]{4,99})", re.I)          # "the password is ..."
NETRC = re.compile(r"^[ \t]*(?:(?:machine|default)\b[^\n]*?[ \t])?login[ \t]+\S{1,99}(?:[ \t]+|[ \t]*\r?\n[ \t]*)password[ \t]+(\S{4,99})[ \t]*$", re.I | re.M)
OPTION = re.compile(r"(?<!\S)--?(?:password|passwd|pass|token|api-key|secret)[= \t][\"']?([^\s\"'-][^\s\"']{3,99})", re.I)
XML = re.compile(r"<((?:[\w:-]{0,30}?)" + NAME + r")\b[^>]{0,99}>([^<\s]{4,99})</\1>", re.I)
SLASH = re.compile(HINTS + r"[^\n:=]{0,30}[:=][ \t]*[\w.@-]{2,40}[ \t]?/[ \t]?([^\s/\"',;]{6,99})[ \t]*$", re.I | re.M)          # login: bob / ...
PAIR = re.compile(r"[\"'](?:\w{0,20}_)?" + NAME + r"[\"'][ \t]*,[ \t]*([\"'])([^\"'\n]{6,120})\1|\bidentified[ \t]+by[ \t]+([\"'])([^\"'\n]{4,120})\3", re.I)          # ('signing_key', '...') and a login made in a database
HINT = re.compile(HINTS, re.I)          # words that people put near a password
SUM = re.compile(r"sha-?\d|md5|checksum|pr[uü]fsumme|\bcommit\b|digest|hash|\betag\b|uuid|revision|\bbuild\b|\bimage\b|integrity|signature|serie\w*|serial|\w*num(?:mer|ber)|n[uú]mero|\border|bestell\w*|\bref\b|ssid|firmware|\bmodel|\blabel|\bticket|invoice|rechnung|factu?ur\w*", re.I)
TYPED = re.compile(r"(?<![A-Za-z0-9_@/\\.$%&+-])(?=[^\s\"'`,;:<>()\[\]{}|]{8,40}(?:[\s\"'`,;<)]|$))(?=[^\s\"'`,;<)]*[a-z])(?=[^\s\"'`,;<)]*[A-Z])(?=[^\s\"'`,;<)]*\d)[A-Za-z0-9]+[!%&*#?$^~][A-Za-z0-9!%&*#?$^~]*(?=[\s\"'`,;<)]|$)")          # capitals, small letters, digits and a sign in one word: somebody's password, with or without a label
NEAR = re.compile(r"(?<![\w./@-])(?:[0-9a-f]{32,64}|[a-z]{3,9}(?:-[a-z]{3,9}){3,5}|[A-Za-z]{3,12}\d{2,6}[!?#_*%&$-]?|(?=[\w!%&*#?$-]*\d)(?=[\w!%&*#?$-]*[A-Za-z])[\w!%&*#?$-]{10,64})(?![\w./@-])")          # only counts beside such a word
HASH = re.compile(r"^[^\s:]{1,64}:\$(?:2[aby]|apr1|1|5|6|y|argon2id?)\$[^\s:]{20,200}", re.M)          # a password list of a web server or of Linux
COLUMN = re.compile(r"[ _\"'`]*(?:\w{1,20}[ _])?" + NAME + r"(?:_?(?:value|text|plain))?[\"'` ]*", re.I)
EMPTY = re.compile(r"^(?:\W*|\W{0,3}(?:your|example|sample|dummy|change|enter|insert|placeholder|redacted|replace|rotate|env[:_]|sha\d+:|anonymous|undefined|rempla[cz]\w*|ersetz\w*|vervang\w*|reemplaz\w*|cambia\w*|clave|contrase\w*|wachtwoord|geheim|localhost|prompt[:_-]|read[_-]from|from[_-]|see[_-]|include$|same-origin|omit$|guest$|pk_(?:test|live)_|1password|bitwarden|keepass|lastpass|vault|password|passwd|passwort|varchar).*|\W{0,3}(?:my|the|some|an?|new|old|test|xxx+|none|null|nil|true|false|yes|no|string|str|text|char|int|required|optional|hidden|removed|secret|pass|token|value|input|user|username|foo|bar|abc|correct|wrong|invalid|incorrect|empty|missing|forgotten|expired|not|is|and|or|for|to|must|should|will|can|cannot|has|too|at|least|between|field|reset|stored|saved|protected|demo)(?:[\W_].*|\d{0,3})?|[$%{<\[].*|(.)\1+|\d{1,3})$", re.I)          # placeholders, and words that go on with a sentence
CODE = re.compile(r"[(\[{]|^\w+=|/\w[\w.-]*\.\w{2,5}$|^(?:os|sys|self|this|process|config|conf|args|opts?|env|settings|request|req|params?|data|form|row|user|session|ctx|event|props|state|model|field|forms?)\.|^[$@&]|->|::|^[a-z]+(?:[A-Z][a-z]+)+$|^[A-Za-z_]+\.[A-Za-z_.]+$|^[a-z]+(?:_[a-z]+)+$|^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$|_(?:here|token|pass|password|key|secret|env)(?:_|$)")          # password = input(...), os.environ[...], getPassword, user_password: no password stands there


def real(v, quoted=False):
    """Can this be a secret somebody uses? Not a placeholder, not a piece of code"""
    if v.rstrip().endswith("..."): return False          # cut off: an example
    v = v.strip().split("&")[0].rstrip(".)]}"); return len(v) >= 4 and not words_only(v) and not re.fullmatch(r"[^\s@]+@[\w-]+(?:\.[\w-]+)+|[a-z.]+@[a-z.-]+", v) and "EXAMPLE" not in v and v.count(" ") < 5 and not re.fullmatch(NAME, v, re.I) and not re.fullmatch(r"(?:my|the|new|db)[ _-]?" + NAME + r"\d{0,2}", v, re.I) and not re.match(r"(?:\.{0,2}/|~/|[A-Za-z]:[\\/]|\w+://|\d{4}-\d\d-\d\d|\d\d?[./]\d\d?[./]\d{2,4}$)", v) and not EMPTY.match(v) and (quoted and not re.search(r"\$\{|\{\{|%s|%\(", v) or not CODE.search(v))


CHECK = re.compile(r"sha-?\d|md5|checksum|pr[uü]fsumme|digest|integrity", re.I)          # what follows is the sum of a file


def words_only(v):
    """read-from-vault, injected_at_runtime, X-Node-Key, temp_reset_9921, k2026-04-02, getent:/run/x: words, dates and numbers joined together. A name for something, not a password. Four words or more with - are a passphrase"""
    v = v.strip().rstrip(".,;:")
    if re.fullmatch(r"[a-z]{3,12}(?:-[a-z]{3,12}){3,6}", v) and not re.search(r"(?:^|-)(?:from|the|for|not|and|with|von|aus|dans|para|van|uit|bearer|token|password|secret|key|env)(?:-|$)", v): return False
    P = [p for p in re.split(r"[-_:/.]+", v) if p]
    if len(P) < 2: return False
    if re.fullmatch(r"[a-z]+(?:-[a-z]+)+-\d{2,4}", v): return bool(re.search(r"(?:19[6-9]|20[0-3])\d$", v))          # blue-herring-77
    return all(re.fullmatch(r"[A-Z]?[a-z]+|[A-Z]+|\d+|[a-z]?\d{1,4}[a-z]?", p) for p in P)


def dice(w):
    """Capitals, small letters and digits thrown together, as no word and no name in a program is"""
    if not (re.search(r"[A-Z]", w) and re.search(r"[a-z]", w) and len(re.findall(r"\d", w)) >= 2) or re.search(r"[_-]{2}", w): return False
    kind = ["d" if c.isdigit() else "A" if c.isupper() else "a" for c in w if c.isalnum()]; jumps = sum(a != b for a, b in zip(kind, kind[1:])); return jumps >= .45 * len(kind) and len(set(w)) >= 14


@functools.lru_cache(maxsize=2)          # the same text is asked three times in a row
def lines_of(P, t):
    """The numbers of the lines in which P is found; one pass over the whole text, so that long files stay quick"""
    out, n, at = [], 0, 0
    for m in P.finditer(t):
        n += t.count("\n", at, m.start()); at = m.start()
        if not out or out[-1] != n: out.append(n)
    return out


ROW = re.compile(r"insert\s+into\s+\S*(?:user|api|cred|login|account|token|secret|auth|key)\S*\s+values?\s*\([^\n]*[\"'](?:[0-9a-f]{32,64}|[a-z]{3,9}(?:-[a-z]{3,9}){3,5})[\"']", re.I)


def until(L, end):
    """The lines up to and with the one where the table ends"""
    i = next((i for i, x in enumerate(L) if end(x)), len(L)); return L[:i + 1]


def column(t):
    """A table, or a line that fills a database: is there a column for a password, with something real in it?"""
    L = t.split("\n")
    for n in lines_of(HINT, t):
        l = L[n]
        if len(l) > 2000: continue
        m = re.search(r"insert\s+into\s+\S+\s*\(([^)]*)\)\s*values?\s*(.*)$", l, re.I)
        if m: H, sep, rows = m[1].split(","), ",", [x.strip().lstrip("(").rstrip("),;") for x in until([m[2], *L[n + 1:n + 40]], lambda x: x.rstrip().endswith(";")) if x.strip().startswith("(")]
        else:
            sep = next((c for c in ";\t|," if l.count(c) > 0), None)
            if not sep or re.search(r"[<>(){}=`!?]|[.:] ", l) or sep == "," and l.count(",") < 2: continue          # a sentence with a comma is no table
            H = l.strip().strip("|").split(sep) if sep == "|" else l.split(sep); rows = [x.strip().strip("|") if sep == "|" else x for x in until(L[n + 1:n + 40], lambda x: not x.strip())]
        if not m and re.search(r"\d|@", l): continue          # the names of columns hold no numbers and no addresses
        K = [i for i, h in enumerate(H) if COLUMN.fullmatch(h.strip()) and len(h) < 40]
        for x in rows if K else ():
            C = [c.strip().strip("\"'") for c in x.split(sep)]
            if len(C) == len(H) and any(real(C[i], True) and " " not in C[i] and not re.fullmatch(r"[a-z]+", C[i]) for i in K): return True
    return False


def made(w):
    """Does this word look as if somebody made it for a password or a key?"""
    if "-" in w and words_only(w): return False
    if re.fullmatch(r"[0-9a-f]{32,64}|[a-z]{3,9}(?:-[a-z]{3,9}){3,5}|[A-Za-z]{3,12}\d{3,6}[!?#_*%&$-]?|[A-Z][a-z]{2,11}\d{2,6}[!?#_*%&$-]", w): return not re.search(r"(?i)^(?:[a-z]+(?:19[6-9]|20[0-3])\d|(?:port|room|user|acct|order|ticket|error|line|page)\d+)$", w)
    k = ["A" if c.isupper() else "a" for c in w if c.isalpha()]; return 10 <= len(w) <= 64 and sum(a != b for a, b in zip(k, k[1:])) >= 5 and bool(re.search(r"\d|[!%*#?$^~&]", w)) and not re.search(r"[/\\(){}<>\[\]=]|://|&\w+=", w)


def labelled(t):
    """key, password, login ... somewhere in the line, and a made word right behind a : or ="""
    L = t.split("\n")
    W = lines_of(HINT, t); before = {n + 1 for n in W if n + 1 < len(L)}
    for n in sorted({*W, *before}):
        l = L[n]
        if len(l) > 400 or not re.search(r"[:=]|->", l) or SUM.search(l) or n in before and CHECK.search(L[n - 1]): continue
        H = [h.end() for h in HINT.finditer(l)] or ([0] if n in before and l.strip().count(" ") > 2 and len(L[n - 1]) < 400 else [])          # the word may stand in the sentence before
        for m in re.finditer(r"(?<![:=!<>])(?::|=|->)[ \t]*[\"'`]?([^\s\"'`,;<>]{7,64})", l) if H else ():
            if H[0] <= m.start() and made(m[1].rstrip(".)")) and EMPTY.match(m[1]) is None and "EXAMPLE" not in m[1]: return True
    return False


def near(t):
    """A word that could be a password, right behind (or on the line under) a word such as login, key, wifi"""
    L = t.split("\n"); old = False; weak = 0          # weak: how many lines below a word such as login a made word on a line of its own still counts
    with_hint, with_user = set(lines_of(HINT, t)), set(lines_of(USER, t))
    for n, l in enumerate(L):
        if not (old or weak or n in with_hint or n in with_user): continue
        H = list(HINT.finditer(l)) if n in with_hint and len(l) < 400 else []; first = H[0] if H else None; only = re.sub(r"^\w{1,20}:\s+", "", l.strip().lstrip("-*>#:/<!\"'` .").rstrip(":\"'` .->")) if weak else ""
        if weak and re.fullmatch(r"\S{7,64}", l.strip().lstrip("/#*> ") if made(l.strip().lstrip("/#*> ")) else only) and (made(only) or made(l.strip().lstrip("/#*> "))) and not EMPTY.match(only): return True
        if H and len(l) < 130 or n in with_user: weak = 0 if CHECK.search(l) else 2
        elif l.strip(): weak = weak - 1 if weak and len(l.strip()) < 40 else 0
        for m in NEAR.finditer(l) if (H or old) and len(l) < 400 and not SUM.search(l) else ():
            w = m[0]; h = next((x for x in reversed(H) if x.end() <= m.start()), None); label = bool(H and not l[:m.start()].strip(" \t-*>#`\"'") and re.match(r"[\"'`]?\s+(?:-|--|\u2013|\u2014|=|\()\s*\S", l[m.end():]) and H[0].start() >= m.end() and made(w)); behind = h and 0 <= m.start() - h.end() <= (60 if re.search(r"[:=]\s*[\"']?$", l[:m.start()]) else 25) and not re.search(r"[(){}=;]|https?:|\$|\"\"|''|\b(?:id|manager|entry|eintrag|under|unter|version|port|ticket|order|nr|no|not|kein\w*|never)\b", l[h.end():m.start()].replace("=", "", 1), re.I); alone = old and re.fullmatch(r"(?:(?:is|ist|est|es|war|was)\s+)?" + re.escape(w), l.strip().lstrip("-*>#:\"'` .").rstrip(":\"'` ."), re.I)
            if (behind or alone or label) and real(w) and not re.fullmatch(r"\d+-[a-z]+|\S+-\d+(?:\.\d+)?G(?:Hz)?", w) and (alone or label or made(w) or not re.search(r"(?i)(?:log ?in|user)[ \t]$", l[:m.start()])) and not re.fullmatch(r"[A-Z0-9-]+|(?:acct|cust|user|usr|inv|ord|ref|id|room|unit)[_-]?\d+", w) and not re.fullmatch(r"[A-Za-z]*[Vv]?\d{1,3}|\d+[a-z]+|[a-z]+\d{1,2}|(?:19|20)\d\d\w*|[A-Za-z]+(?:19[6-9]|20[0-3])\d", w) and (alone or not re.fullmatch(r"[A-Za-z]+(?:-[A-Za-z]+)*-\d{1,3}", w)) and not re.search(r"(?i)^(?:rsa|aes|sha|ssh|ed|port|id|line|step|day|week|room|http|ipv|utf|base|win|ubuntu|debian|python|node|java|version|v)[\d_-]", w): return True
        old = bool(H and re.search(r"[:=]\s*$", l)) or bool(H and not NEAR.search(l) and (len(l.strip()) < 60 or len(l.rstrip()) - H[-1].start() < 60)) or old and not l.strip()          # an empty line in between changes nothing
    return False


def quoted(m):
    """password = "..." -> is what stands between the quotes a password? With spaces in it only right behind the word itself"""
    v = m[2]
    if not real(v, True): return False
    if " " not in v.strip(): return True
    return v.count(" ") < 4 and bool(re.search(r"\d|[^\w\s.,:;?!'()-]", v)) and bool(re.search(NAME + r"[\"']?[ \t]*(?:=>|:=?|=)[ \t]*$", m[0][:m.start(1) - m.start()], re.I))


def bare(v): return real(v) and not re.fullmatch(r"(?:\d{4}|temp\w*|test)", v) and bool(re.search(r"\d|[^\w.]", v) or re.search(r"[a-z][A-Z]", v) or v.count("-") > 1)


def finding(t):
    """text -> the first reason that fits, or "" """
    if PEM.search(t): return KEY
    if any("EXAMPLE" not in m[0] for m in TOKENS.finditer(t)) or any(real(m[1] or m[2]) for m in BEARER.finditer(t)): return TOKEN
    if HASH.search(t): return LOGIN
    t = HASHED.sub("", t); t = re.sub(r"\\u00([0-9a-fA-F]{2})", lambda m: chr(int(m[1], 16)), t)          # \u00e9 in a JSON file is a letter
    if any(not EMPTY.match(m[1]) and m[1] != m[0].split("://", 1)[1].split(":", 1)[0] for m in URL.finditer(t)): return LOGIN
    if any(quoted(m) if m[1] else bare(m[3]) for m in WORD.finditer(t)): return LOGIN
    if any(real(m[1]) and re.search(r"\d|[^\w.]", m[1].rstrip(".")) for P in (SAID, OPTION) for m in P.finditer(t)) or any(made(m[1].rstrip(".")) for m in TOLD.finditer(t)): return LOGIN
    if sum(1 for _ in zip(range(4), (m for m in LOOSE.finditer(t) if dice(m[0])))) in (1, 2, 3): return TOKEN          # many of them are data, such as a list of ids
    if any(real(m[2] or m[4], True) for m in PAIR.finditer(t)) or any(real(m[3] or m[4], True) for m in PARAM.finditer(t)): return LOGIN
    if any(real(m[0]) for m in TYPED.finditer(t)) or CAP.search(t) or labelled(t) or near(t): return LOGIN
    if any(real(m[1]) for m in NETRC.finditer(t)) or any(real(m[2], True) for m in XML.finditer(t)) or ROW.search(t) or column(t) or any(real(m[1]) for m in SLASH.finditer("\n".join(L[n] for L in [t.split("\n")] for n in lines_of(HINT, t)))): return LOGIN
    return ""          # left out on purpose: names, health, ID and card numbers. A fixed rule can't tell them from ordinary text and numbers


def text(b):
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"): t = b.decode("utf-16")
    else: t = b.decode("utf-8-sig")
    if "\0" in t or any(len(l) > LINE for l in t.split("\n")): raise ValueError
    return t


def answer(reason, h=""): return {"answer": "ask" if reason else "nothing found", "reason": reason, "sha256": h}


def locked():
    """The child shuts itself in, before it opens anything. If that fails there is no answer, so the parent asks"""
    if os.name == "nt":
        import ctypes; from ctypes import wintypes as W; k = ctypes.WinDLL("kernel32", use_last_error=True)
        class Basic(ctypes.Structure): _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", W.DWORD), ("lo", ctypes.c_size_t), ("hi", ctypes.c_size_t), ("procs", W.DWORD), ("aff", ctypes.c_size_t), ("prio", W.DWORD), ("sched", W.DWORD)]
        class Limits(ctypes.Structure): _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("each", ctypes.c_size_t), ("all", ctypes.c_size_t), ("p1", ctypes.c_size_t), ("p2", ctypes.c_size_t)]
        k.CreateJobObjectW.restype = W.HANDLE; k.CreateJobObjectW.argtypes = [ctypes.c_void_p, W.LPCWSTR]; k.GetCurrentProcess.restype = W.HANDLE; k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]; k.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
        L = Limits(); L.basic.flags = 0x100 | 0x8; L.basic.procs = 1; L.each = MEMORY; j = k.CreateJobObjectW(None, None)          # memory per process, one process only
        if not j or not k.SetInformationJobObject(j, 9, ctypes.byref(L), ctypes.sizeof(L)) or not k.AssignProcessToJobObject(j, k.GetCurrentProcess()): raise OSError
    else: import resource; resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY)); resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0)); resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    def guard(event, args):          # a second lock on our own code, not a sandbox: the file is only ever data
        if event.split(".")[0] in ("socket", "subprocess", "shutil", "ftplib", "urllib", "winreg", "ctypes") or event in ("exec", "compile", "import", "os.system", "os.exec", "os.posix_spawn", "os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.startfile", "os.link", "os.symlink", "os.truncate") or event == "open" and (args[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND): raise PermissionError
    sys.addaudithook(guard)


def one(p):
    h = ""
    try:
        f = os.open(p, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        try:
            a = os.fstat(f)
            if not stat.S_ISREG(a.st_mode) or a.st_size > SIZE: return answer(UNREAD)
            b = b""
            while len(b) <= SIZE and (x := os.read(f, 1 << 16)): b += x
            z = os.fstat(f)
        finally: os.close(f)
        if len(b) > SIZE or (a.st_size, a.st_mtime_ns) != (z.st_size, z.st_mtime_ns) or len(b) != z.st_size: return answer(UNREAD)
        h = hashlib.sha256(b).hexdigest(); return answer(finding(text(b)), h)
    except (OSError, ValueError): return answer(UNREAD, h)


def child():
    P = sys.stdin.buffer.read().decode("utf-8", "surrogatepass").split("\0"); "a".encode("utf-16").decode("utf-16"); b"a".decode("utf-8-sig"); locked()          # the decoders are loaded before the door closes
    for p in P: os.write(1, (json.dumps(one(p)) + "\n").encode())          # one line each: if it breaks off, what was finished still counts


def fits(d):
    """An answer of the child counts only in exactly this form, so no word from a file can slip through"""
    if not isinstance(d, dict) or set(d) != {"answer", "reason", "sha256"}: return False
    x, h = d["reason"], d["sha256"]; return isinstance(h, str) and re.fullmatch(r"([0-9a-f]{64})?", h) and (x in REASONS or x == "" and h) and d["answer"] == ("ask" if x else "nothing found")


def look_many(paths):
    """{path: answer}. Whoever got no answer is asked once more, alone; then it is an ask"""
    out, todo = {}, []
    for p in dict.fromkeys(paths):
        try:
            q = os.path.abspath(p); s = os.lstat(q); bad = not stat.S_ISREG(s.st_mode) or getattr(s, "st_file_attributes", 0) & 0x400 or s.st_size > SIZE or "\0" in q          # links, devices, folders, too large: not even opened
            if bad: out[p] = answer(UNREAD)
            else: todo.append((p, q))
        except (OSError, ValueError): out[p] = answer(UNREAD)
    def ask(L):
        env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR")}
        try: r = subprocess.run([sys.executable, "-I", "-S", "-B", os.path.abspath(__file__), "--child"], input="\0".join(q for _, q in L).encode("utf-8", "surrogatepass"), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=SECONDS, env=env, creationflags=0x08000000 if os.name == "nt" else 0).stdout
        except subprocess.TimeoutExpired as e: r = e.stdout or b""
        except Exception: r = b""
        for (p, _), l in zip(L, r.split(b"\n")[:-1]):
            try: d = json.loads(l)
            except ValueError: break
            if not fits(d): break
            out[p] = answer(d["reason"], d["sha256"])
    for k in range(0, len(todo), 64): ask(todo[k:k + 64])
    if len(todo) > 1: [ask([x]) for x in todo if x[0] not in out]
    return {p: out.get(p, answer(FAILED)) for p in paths}


def look(path): return look_many([path])[path]


def added(verdict, path, sha256):
    """verdict so far -> the same, or an ask where it was keep. The answer only counts for the bytes the Enforcer means"""
    if verdict != "keep": return verdict
    r = look(path)
    return "ask: a file it uses may hold " + r["reason"] if r["reason"] in (KEY, TOKEN, LOGIN) else "ask: a file it uses: " + (r["reason"] or FAILED) if r["reason"] or r["sha256"] != sha256 else verdict


if __name__ == "__main__" and sys.argv[1:] == ["--child"]: child(); os._exit(0)
