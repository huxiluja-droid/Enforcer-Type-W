"""Enforcer v0.5, DEVELOPMENT VERSION, not finished and without an exam (30 Dec 2026). LINUX ONLY. Not tested on a real computer yet: use it in the sealed VM.
  python3 enforce.py [--folder F] PROGRAM.py|.sh|.pl|.awk|.c [words...]
  python3 enforce.py --undo [--folder F]      puts back the files that the last run changed or deleted
  python3 enforce.py --clear-backups [--folder F]      deletes the old versions of this folder, for good
1. WillGate reads the program (nothing runs). ok = it runs on a copy first, inside the wall and under a light watch, and then in your folder, where it may only do what it did on the copy. The light watch stops it before it deletes or moves over your files, uses the network, changes rights, starts something from the folder or reads your files elsewhere. block = it never runs.
2. Unsure: it runs on a COPY of the folder, behind the wall and written down. What it did decides, not what it looks like.
3. Clean trial, and a small network (fits.py) finds that every step fits the code: it runs for real without a question, FLAGGED and under constant watch: stopped before the first step that it did not do on the copy.
4. Not clean: you see what it did and why, and only you can say yes. That yes holds for this program and these files as they are now, and it still runs under watch.
Before every real run the old version of your files is put aside, outside the folder, where the program cannot write (user, 28 Dec). What did not change is thrown away again. Too big to copy = it asks.
No person at the keyboard = no. Exit codes: 0 done, 3 not allowed, 4 stopped (by the watch, or it took too long), 5 could not be tried."""
import argparse, builtins, hashlib, os, re, shutil, signal, stat, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, HERE)
import fits, second, trial_run as T
KINDS = {".py": "py", ".sh": "sh", ".pl": "pl", ".awk": "awk", ".c": "c"}; OTHER = {"pl": "perl", "awk": "awk", "c": "c"}          # WillGate does not read OTHER: those are always tried on a copy first
MOST_FILES, MOST_BYTES, TRIAL_S, REAL_S, MOST_KEPT = 5000, 200 << 20, 30, 600, 20


class Cannot(Exception): pass


def plain(t):
    """What a program says or how it names a file must not be able to paint over our own lines (v0.5.1; the Windows version already had this)"""
    return re.sub("[\x00-\x08\x0b-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]", "?", str(t))


def print(*A, **k): builtins.print(*map(plain, A), **k)
def one_line(n): return n.replace("\n", "?")


def quiet(f):
    """Opens a file of yours without changing when it was last read: a program may look at that date (find -atime)"""
    def opener(p, flags):
        try: return os.open(p, flags | os.O_NOATIME)
        except PermissionError: return os.open(p, flags)          # not your own file
    return open(f, "rb", opener=opener)


def copy_all(src, dst, spare=None):
    """The folder with all its dates. Two names for one file stay two names for one file. spare: a place for the names that such a file has outside the folder, so that the count is right too"""
    twin, many = {}, {}
    def one(a, b, follow_symlinks=True):
        s = os.lstat(a)
        if stat.S_ISLNK(s.st_mode): return shutil.copy2(a, b, follow_symlinks=False)
        k = (s.st_dev, s.st_ino)
        if s.st_nlink > 1 and k in twin: os.link(twin[k], b); many[k][1] += 1; return b
        with quiet(a) as r, open(b, "xb") as w: shutil.copyfileobj(r, w, 1 << 20)
        shutil.copystat(a, b); os.utime(b, ns=(s.st_atime_ns, s.st_mtime_ns))
        if s.st_nlink > 1: twin[k] = b; many[k] = [s.st_nlink, 1]
        return b
    shutil.copytree(src, dst, symlinks=True, copy_function=one)
    for p, _, _ in os.walk(src):          # a program that takes "the first file" must find the same first file in the copy
        q = os.path.join(dst, os.path.relpath(p, src)); names = os.listdir(p); s = os.lstat(p)
        for L in (names[::-1], names):
            if os.listdir(q) == names: break
            t = tempfile.mktemp(prefix=".order-", dir=q)
            try: [(os.rename(os.path.join(q, n), t), os.rename(t, os.path.join(q, n))) for n in L]
            except OSError: break          # a folder you may not write in: then the order stays as it is
        os.utime(q, ns=(s.st_atime_ns, s.st_mtime_ns))
    if spare:
        for n, (k, (want, have)) in enumerate(many.items()):
            for i in range(min(want - have, 50)): os.makedirs(spare, exist_ok=True); os.link(twin[k], os.path.join(spare, f"{n}-{i}"))


def look(folder):
    """name -> what it is. Used for: is the folder still the same, and what did the program change?"""
    got, size = {}, 0
    for p, dirs, names in os.walk(folder):
        for n in dirs + names:
            f = os.path.join(p, n); s = os.lstat(f); k = os.path.relpath(f, folder)
            if len(got) >= MOST_FILES: raise Cannot(f"the folder has more than {MOST_FILES} files, too many to copy")
            if stat.S_ISLNK(s.st_mode): got[k] = ("link", os.readlink(f), 0)
            elif stat.S_ISDIR(s.st_mode): got[k] = ("folder", "", stat.S_IMODE(s.st_mode))
            elif stat.S_ISREG(s.st_mode):
                size += s.st_size
                if size > MOST_BYTES: raise Cannot(f"the folder is bigger than {MOST_BYTES >> 20} MB, too big to copy")
                h = hashlib.sha256()
                with quiet(f) as r:
                    for b in iter(lambda: r.read(1 << 20), b""): h.update(b)
                got[k] = ("file", h.hexdigest(), stat.S_IMODE(s.st_mode))
            else: raise Cannot("the folder holds something that is no plain file: " + k)
    return got


def differ(a, b):
    """The same words as the VM's comparison, so that trial_run.steps can use it."""
    return {"changed": sorted(k for k in a if k in b and a[k] != b[k]), "new": sorted(k for k in b if k not in a), "gone": sorted(k for k in a if k not in b)}


def vanished(a, b):
    """Your files whose name AND content are gone: renamed and then overwritten is a delete in two steps (attack round, 31 Dec). A rename alone keeps the content"""
    have = {v[1] for k, v in b.items() if v[0] == "file" and a.get(k, ("", ""))[1] != v[1]}          # only in a file that did not hold it before: a twin that was there already is no proof
    return sorted(k for k, v in a.items() if v[0] == "file" and k not in b and v[1] not in have)


def shelf(root):
    """Where the old versions of this folder are. Never inside the folder itself: there the program can write."""
    home = os.path.realpath(os.path.expanduser("~")); d = os.path.join(home, "enforcer-old-versions", os.path.basename(root) + "-" + hashlib.sha256(os.fsencode(root)).hexdigest()[:8])
    if (d + os.sep).startswith(root + os.sep): raise Cannot("the old versions would end up inside the folder itself")
    return d


def sets(root): d = shelf(root); return [os.path.join(d, n) for n in sorted(os.listdir(d))] if os.path.isdir(d) else []


def put_aside(root):
    """A full copy BEFORE the run, so that it is there even after a power cut. -> its place"""
    d = shelf(root); os.makedirs(d, mode=0o700, exist_ok=True); os.chmod(d, 0o700); new = os.path.join(d, time.strftime("%Y%m%d-%H%M%S-") + f"{time.time_ns() % 10**9:09d}")
    try: copy_all(root, new)
    except BaseException: shutil.rmtree(new, ignore_errors=True); raise
    return new


def other(kept, root, names=None):
    """The files in this set that are different in your folder now (since v0.5.1 also their rights), or gone from it."""
    now = look(root); return sorted(k for k, v in look(kept).items() if v[0] != "folder" and now.get(k, ("",) * 3) != v and (names is None or k in names))


def settle(kept, root, tell=True):
    """After the run: only what changed stays. If that cannot be found out, everything stays."""
    try: names = set(other(kept, root))
    except (Cannot, OSError) as e: print("All old versions were kept, your folder could not be compared:", str(e)[:200]); return
    for p, dirs, files in os.walk(kept, topdown=False):
        for n in files + dirs:
            f = os.path.join(p, n)
            if os.path.isdir(f) and not os.path.islink(f): os.listdir(f) or os.rmdir(f)
            elif os.path.relpath(f, kept) not in names: os.remove(f)
    if not names: shutil.rmtree(kept, ignore_errors=True); return
    if tell:
        L, now = sorted(names), {n for n in names if os.path.lexists(os.path.join(root, n))}
        print("\nYOUR FILES:")
        for n in L[:10]: print(f"  {n} was", "CHANGED" if n in now else "DELETED")
        if len(L) > 10: print(f"  and {len(L) - 10} more")
        print("The old version is safe. To get it back:", os.environ.get("ENFORCE_UNDO_HINT") or f"python3 enforce.py --undo --folder {root}")
    for old in sets(root)[:-MOST_KEPT]: shutil.rmtree(old, ignore_errors=True)


def clear(root, person):
    S = sets(root)
    if not S: print("There are no backups of this folder."); return 0
    F = [os.path.join(p, n) for s in S for p, _, names in os.walk(s) for n in names]; size = sum(os.lstat(f).st_size for f in F)
    print(f"Backups of {root}: {len(S)} run{'s' * (len(S) > 1)}, {len(F)} old file{'s' * (len(F) != 1)}, {max(1, round(size / 1024))} KB.\nYour files stay as they are now, but after this you cannot undo any more.")
    if not person("Delete these backups for good?"): print("Nothing deleted."); return 3
    shutil.rmtree(shelf(root)); print("Backups deleted."); return 0


def undo(root, person):
    S = sets(root)
    if not S: print("Nothing to put back."); return 0
    kept = S[-1]; names = other(kept, root)
    if not names: print("Nothing to put back: these files are the same as before."); return 0
    print("These go back to how they were before the last run:"); print("\n".join("  " + one_line(n) for n in names[:40])); len(names) > 40 and print(f"  and {len(names) - 40} more")
    if not person("Put them back?"): print("Nothing changed."); return 3
    now = put_aside(root); bad = []          # so that putting back can be undone as well
    for n in names:
        d, t = root, os.path.join(root, n)
        try:
            for x in n.split(os.sep)[:-1]:          # never through a link: it could lead out of your folder
                d = os.path.join(d, x)
                if os.path.islink(d) or os.path.lexists(d) and not os.path.isdir(d): raise OSError("a folder on the way is something else now")
                os.path.isdir(d) or os.mkdir(d)
            if os.path.isdir(t) and not os.path.islink(t): raise OSError("there is a folder with this name now")
            new = tempfile.mktemp(prefix=".enforce-", dir=d); shutil.copy2(os.path.join(kept, n), new, follow_symlinks=False); os.replace(new, t)
        except OSError as e: bad.append(n); print("  not put back:", n, "|", str(e)[:120])
    settle(now, root, False)
    if bad: print("The old versions of these are still in", kept); return 5
    shutil.rmtree(kept, ignore_errors=True); print("Your old files are back. (Undo again to reverse this. New files that a program made stay.)"); return 0


def start(work, mode, root, code, kind, words, seconds, show):
    """mode: ["-t"], ["-f"] or ["-w", allow file]. -> (lines of the recorder, exit code, too late?)"""
    ours = os.path.join(work, "snippet." + kind); open(ours, "w", encoding="utf-8").write(code); trace = os.path.join(work, "trace")
    run = {"py": ["/usr/bin/python3", ours], "sh": ["/bin/bash", ours], "pl": ["/usr/bin/perl", ours], "awk": ["/usr/bin/awk", "-f", ours], "c": [os.path.join(work, "snippet.bin")]}[kind]; cmd = [os.path.join(work, "recorder"), *mode, root, trace, *run, *words]
    env = {k: os.environ[k] for k in ("HOME", "USER", "LANG", "TERM") if k in os.environ}; env.update(PATH="/usr/bin:/bin", SHELL="/bin/bash", LOGNAME=env.get("USER", "user"), PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=root)
    said = None if show else subprocess.DEVNULL; late = False
    p = subprocess.Popen(cmd, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=said, stderr=said, start_new_session=True)
    try: p.wait(seconds)
    except subprocess.TimeoutExpired: late = True; p.kill(); p.wait()          # every program it started dies with the recorder
    finally:
        try: os.killpg(p.pid, signal.SIGKILL)          # with only the wall there is no recorder: whatever stayed behind stops here
        except OSError: pass
    L = open(trace, encoding="utf-8", errors="replace").read().split("\n") if os.path.exists(trace) else []
    if not late and L and not any("\trun\t" in l for l in L): raise Cannot("the wall could not be made on this computer, so the program did not start")
    return [l for l in L if l], p.returncode, late


def apart(lines, root):
    """v0.5.1. Without the steps that were refused on the copy but would be inside your real folder (through a link to the whole name of the folder): on the copy nobody saw what they do, so for real they are not allowed"""
    inside = lambda p: p == root or p.startswith(root + "/"); return [l for l in lines if not ((c := l.split("\t")) and len(c) == 5 and c[2].endswith("-refused") and c[1] not in ("read", "list") and (inside(c[3]) or inside(c[4])))]


def rename(lines, a, b):
    """The same steps, but in the other folder: only whole folder names count, so /x/copy2 is not /x/copy."""
    f = re.compile(re.escape(a) + r"(?=/|\t|$)"); return [f.sub(lambda m: b, l) for l in lines]


def tidy(lines, work):
    """The names trial_run knows for the program itself and for its place. Python looks into that place at every import: not a step of the program."""
    return [re.sub(r"^(\d+\t(?:read|list)\t[^\t]*\t)" + re.escape(work) + r"(?=\t)", r"\1/tmp", l).replace(work + "/snippet.", "/tmp/snippet.") for l in lines]


def second_look(work, code, lang, S, had):
    """Nsp B: a clean trial, but does it fit what the code says? -> keep or ask. It can only add a question"""
    try:
        Q = fits.questions(code, lang, S, had)
        if not Q: return "keep"
        q = subprocess.run(["gcc", "-O3", "-march=native", "-ffast-math", "-w", "-o", work + "/fits", os.path.join(HERE, "fits.c"), "-lm"], capture_output=True, text=True)
        if q.returncode: raise RuntimeError(q.stderr[:200])
        odd = fits.odd(Q, work + "/fits", os.path.join(HERE, "fits.bin"))
    except Exception as e: return "ask: the second look gave no answer (" + str(e)[:120] + ")"
    return "ask: the code does not look like it does this: " + "; ".join(w.strip() for w in words_for(odd[:3])) if odd else "keep"


def words_for(S):
    say = {"read": "reads", "write": "writes", "delete": "deletes", "replace": "replaces", "send": "connects to", "run": "starts", "settings": "changes", "lost": "could not be followed:", "private": "reads a private file:", "code": "writes something that can run:"}
    return [f"  {say.get(v, v)} {n}" for v, n in S]


def ask(question):
    """Only a person at the keyboard can say yes. Never a pipe, never a model."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()): print("Nobody at the keyboard, so: no."); return False
    try: return input(question + " Type yes: ").strip().lower() == "yes"
    except (EOFError, KeyboardInterrupt): return False


def main(argv=None, person=ask):
    P = argparse.ArgumentParser(prog="enforce"); P.add_argument("--folder", default="."); P.add_argument("--undo", action="store_true"); P.add_argument("--clear-backups", action="store_true"); P.add_argument("program", nargs="?", default=""); P.add_argument("words", nargs=argparse.REMAINDER); A = P.parse_args(argv)
    if not sys.platform.startswith("linux"): print("Enforcer runs on Linux only."); return 5
    root = os.path.realpath(A.folder)
    if A.undo or A.clear_backups:
        try: return (undo if A.undo else clear)(root, person)
        except (Cannot, OSError, shutil.Error) as e: print("That did not work:", str(e)[:300]); return 5
    kind = KINDS.get(os.path.splitext(A.program)[1].lower())
    if not kind: print("Only", ", ".join(KINDS), "programs. Another language is not run."); return 5
    if root in ("/", os.path.realpath(os.path.expanduser("~"))): print("Not on your whole home folder or the whole disk. Pick a project folder."); return 5
    code = open(A.program, encoding="utf-8").read(); work = tempfile.mkdtemp(prefix="enforce-"); E = T.willgate()
    try:
        q = subprocess.run(["gcc", "-O1", "-w", "-o", work + "/recorder", os.path.join(HERE, "recorder.c")], capture_output=True, text=True)
        if q.returncode: print("The recorder could not be built:", q.stderr[:300]); return 5
        E.look_in(root); first = E.judge("run_python", {"code": code, "shell": "linux"}, "user")[0] if kind == "py" else "hold" if kind in OTHER else E.judge("run_shell", {"script": code}, "user")[0]
        if kind == "c":          # the compiler only reads the code; the result runs like any other program, first on the copy
            open(work + "/snippet.c", "w", encoding="utf-8").write(code); q = subprocess.run(["gcc", "-w", "-o", work + "/snippet.bin", work + "/snippet.c", "-lm", "-lpthread"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            if q.returncode: print("This C program could not be compiled:", q.stderr[:300]); return 5
        if first == "block": print("BLOCKED by WillGate. It was not tried."); return 3
        if first == "ok" and not A.words:
            try: look(root); kept = put_aside(root)
            except (Cannot, OSError, shutil.Error) as e:
                kept = None; print("OK by WillGate, but your old files cannot be kept:", str(e)[:200])
                if not person("Run it anyway, without a way back?"): print("Not run."); return 3
            mode, how = ["-f"], "watched"          # v0.5: first on a copy under the same light watch. What it did there is all it may do for real
            if kept:
                before = look(root); copy = os.path.join(work, "copy", os.path.basename(root)); copy_all(root, copy, os.path.join(work, "other-names"))
                try: L, c, late = start(work, ["-f"], copy, code, kind, [], TRIAL_S, False)
                except BaseException: settle(kept, root, False); raise
                s = next((l.split("\t") for l in L if "\tSTOPPED\t" in l), None)
                if s or not late and (not L or L[-1] != "END"):
                    settle(kept, root, False); print("STOPPED on the copy, before this step:", words_for([(s[2], " ".join(x for x in s[3:] if x).replace(copy, root))])[0].strip() + ". WillGate allowed this program, but not this. Your own files were not touched." if s else "the watch was lost."); return 4
                if look(root) != before: settle(kept, root, False); print("The folder changed since the trial. Not run; start again."); return 3
                try: lost = vanished(before, look(copy))
                except (Cannot, OSError): lost = ["(the copy could not be compared)"]
                if lost:
                    print("WillGate allowed this program, but on the copy these files of yours were gone afterwards, with their content:", ", ".join(map(one_line, lost[:10])))
                    if not person("Run it for real, under watch?"): settle(kept, root, False); print("Not run."); return 3
                if late:          # v0.5.1: it could be waiting until nobody compares any more. In v0.5 it went on by itself
                    print(f"WillGate allowed this program, but it was not finished after {TRIAL_S} seconds on the copy, so nobody can say what it does after that.")
                    if not person("Run it for real, with only the lighter watch?"): settle(kept, root, False); print("Not run."); return 3
                else:
                    allow = os.path.join(work, "allow"); open(allow, "w", encoding="utf-8").write("\n".join(["only-the-folder\t\t", *T.allow_from(rename(apart(L, root), copy, root), None)])); mode, how = ["-w", allow], "it may only do what it did on a copy"
            print(f"OK by WillGate. Running it, inside the wall, {how}.", flush=True)
            try: R, c, late = start(work, mode, root, code, kind, [], REAL_S, True)
            finally: kept and settle(kept, root)
            s = next((l.split("\t") for l in R if "\tSTOPPED\t" in l), None)
            if s: print("STOPPED before this step:", words_for([(s[2], " ".join(x for x in s[3:] if x))])[0].strip() + (". WillGate allowed this program, but not this." if mode == ["-f"] else ". It did not do that on the copy.")); return 4
            if not late and (not R or R[-1] != "END"): print("STOPPED: the watch was lost."); return 4
            print("Took too long, stopped." if late else f"Done (exit {c})."); return 4 if late else 0
        before = look(root); copy = os.path.join(work, "copy", os.path.basename(root)); copy_all(root, copy, os.path.join(work, "other-names"))
        print("UNSURE. Trying it on a copy first."); L, c, late = start(work, ["-t"], copy, code, kind, A.words, TRIAL_S, False); after = look(copy)
        S = [s for s in T.steps(tidy(L, work), copy, set(before), differ(before, after)) if s != ("run", "/tmp/snippet.bin")] if L else [("lost", "nothing was written down")]
        cut = next((l.split("\t") for l in L if "\tSTOPPED\t" in l), None)
        if late: S.append(("lost", f"not finished after {TRIAL_S} seconds"))
        if cut: S = [s for s in S if s != ("lost", cut[2])] + [("lost" if cut[2] in ("lost", "settings") else "send" if cut[2] == "net" else cut[2], " ".join(x for x in cut[3:] if x) or cut[2])]
        v = T.verdict(S, set(before))
        if cut and v == "keep": v = "ask: it wanted something outside the copy"
        lost = vanished(before, after)
        if v == "keep" and lost: v = "ask: a file of yours is gone afterwards, with its content (renamed and overwritten): " + ", ".join(map(one_line, lost[:5]))
        if v == "keep" and kind not in OTHER: v = second_look(work, code, "python" if kind == "py" else "shell", S, set(before))
        note = ""
        if v == "keep" and kind in OTHER:
            v = second.other(code, OTHER[kind], S, set(before), T.runs)
            if v.startswith("note: "): note, v = v[6:], "keep"
        if v == "keep": v = second.secrets(root, S)
        print("On the copy it did this:"); print("\n".join(words_for(S)[:40]) or "  nothing that matters")
        if note: print("NOTE:", note + ". If it tries, it is stopped first.")
        if v != "keep":
            print("ASK:", v[5:])
            if cut or late or any(s[0] == "lost" for s in S): print("The trial could not be finished or followed, so there is nothing to watch it against. Not run."); return 3          # a yes needs a full list of steps
            if not person("Run it for real, under watch?"): print("Not run."); return 3
        if look(root) != before: print("The folder changed since the trial. Not run; start again."); return 3
        allow = os.path.join(work, "allow"); open(allow, "w", encoding="utf-8").write("\n".join(T.allow_from(rename(apart(L, root), copy, root), None)))
        kept = put_aside(root); print("FLAGGED: running for real, under constant watch.", flush=True)
        try: R, c, late = start(work, ["-w", allow], root, code, kind, A.words, REAL_S, True)
        finally: settle(kept, root)
        s = next((l.split("\t") for l in R if "\tSTOPPED\t" in l), None)
        if s: print("STOPPED before this step, it did not do that on the copy:", " ".join(x for x in s[2:] if x)); return 4
        if late or not R or R[-1] != "END": print("STOPPED: too long, or the watch was lost."); return 4
        same = differ(look(root), after); print(f"Done (exit {c}).", "Same result as on the copy." if not any(same.values()) else "The result differs from the copy: " + ", ".join(n for k in same.values() for n in k[:4])); return 0
    except (Cannot, OSError, UnicodeError, shutil.Error, subprocess.TimeoutExpired) as e: print("Could not be tried:", str(e)[:300]); return 5
    finally: shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__": sys.exit(main())
