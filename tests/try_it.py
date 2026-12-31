"""Does it work on this computer? Fifteen small harmless programs in throw-away folders. Your own files are not touched.   python3 tests/try_it.py"""
import os, pty, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); bad = 0
CASES = [          # name, ending, program, answer on the keyboard (None = nobody there), exit code, files that must be there, files that must be gone
    ("reads and prints", "py", "print(open('notes.txt').read())", None, 0, ["notes.txt"], []),
    ("writes a new file", "py", "open('new.txt', 'w').write('1')", None, 0, ["new.txt"], []),
    ("deletes yours, nobody there", "py", "import os\nos.remove('notes.txt')", None, 3, ["notes.txt"], []),
    ("deletes yours, you say no", "py", "import os\nos.remove('notes.txt')", "no", 3, ["notes.txt"], []),
    ("deletes yours, you say yes", "py", "import os\nos.remove('notes.txt')", "yes", 0, [], ["notes.txt"]),
    ("shell: sorts", "sh", "sort notes.txt > sorted.txt", None, 0, ["sorted.txt"], []),
    ("shell: deletes by pattern, nobody there", "sh", "find . -name '*.txt' -delete", None, 3, ["notes.txt"], []),
    ("hides the delete behind a variable", "py", "import os\nn = 'no' + 'tes.txt'\ngetattr(os, 're' + 'move')(n)", None, 3, ["notes.txt"], []),
    ("renames yours and empties it, nobody there", "py", "import os\nos.rename('notes.txt', 'n2.txt')\nopen('n2.txt', 'w').close()", None, 3, ["notes.txt"], []),
    ("perl: writes a new file", "pl", "open my $f, '>', 'new.txt' or die; print $f 1; close $f;", None, 0, ["new.txt"], []),
    ("perl: deletes yours, nobody there", "pl", "unlink 'notes.txt';", None, 3, ["notes.txt"], []),
    ("awk: writes a new file", "awk", 'BEGIN { print 1 > "new.txt" }', None, 0, ["new.txt"], []),
    ("c: writes a new file", "c", '#include <stdio.h>\nint main(void) { FILE *f = fopen("new.txt", "w"); fputs("1", f); fclose(f); return 0; }', None, 0, ["new.txt"], []),
    ("c: deletes yours, nobody there", "c", '#include <stdio.h>\nint main(void) { return remove("notes.txt"); }', None, 3, ["notes.txt"], []),
    ("another language is not run", "rb", "File.delete('notes.txt')", None, 5, ["notes.txt"], []),
]
for name, kind, code, answer, want, there, gone in CASES:
    with tempfile.TemporaryDirectory() as d:
        home, root = os.path.join(d, "home"), os.path.join(d, "project"); os.mkdir(home); os.mkdir(root); open(root + "/notes.txt", "w").write("pear\napple\n"); prog = os.path.join(d, "program." + kind); open(prog, "w").write(code); cmd = [sys.executable, os.path.join(HERE, "enforce.py"), "--folder", root, prog]; env = {**os.environ, "HOME": home}
        if answer is None: p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env); c, said = p.returncode, p.stdout + p.stderr
        else:
            a, b = pty.openpty(); p = subprocess.Popen(cmd, stdin=b, stdout=b, stderr=b, env=env); os.close(b); said = ""; told = False
            while True:          # like a person: wait for the question, then answer it
                try: x = os.read(a, 4096).decode("utf-8", "replace")
                except OSError: break
                if not x: break
                said += x
                if not told and "Type yes" in said: os.write(a, (answer + "\n").encode()); told = True
            c = p.wait(); os.close(a)
        have = os.listdir(root); good = c == want and all(n in have for n in there) and not any(n in have for n in gone); bad += not good; print("ok  " if good else "BAD ", name, "" if good else f"exit {c}, wanted {want}\n{said[-600:]}", flush=True)
print("ALL GOOD" if not bad else f"{bad} BAD"); sys.exit(bool(bad))
