# Enforcer (Type-W)

**v0.5.1 for Linux x86-64**. There is also a [version for Windows](https://github.com/huxiluja-droid/Enforcer-Type-W/releases/tag/v0.5), with its own README in the download.

> **Known holes in v0.5 and v0.5.1, closed in v0.8 (planned for 5 January 2027)**
> - Linux: an unsure program can read your own files in `/srv` or `/tmp/bin`, and the words other programs were started with, without this being mentioned.
> - Linux: a C program can pull in a file from outside the folder while it is being built.
> - Linux: a `gcc` that comes first in your search path is used, also one from the project. Windows: the same for a `wsb.exe` in the folder you stand in, if Windows Sandbox is switched on.
>
> Until then: don't run C programs you don't trust, and start the Enforcer from a folder of your own, not from inside the project.

An AI agent wants to run a program on your computer. Enforcer reads it first. If it can't tell what the program does, it runs it on a throw-away copy of your folder, watches every step, and shows you what really happened before anything touches your files.

This is an early prototype for Linux on x86-64 computers, for demo use. No independent expert has looked at it. Please don't protect a real system with it.

**In its exam**, taken once on programs nobody had looked at, none of 414 risky programs was started without a question. That means at most 1.8% for Python and shell and 1.2% for Perl, awk and C, with 95% certainty. Of the harmless ones, 69% and 96% ran through without a question. The programs were ordinary ones, not written by attackers.

**New in v0.5.1:** one hole and two weak spots closed that were still in v0.5, see [What was wrong in earlier versions](#what-was-wrong-in-earlier-versions). **If you use v0.5 or v0.1, please update.** The Windows version doesn't have these holes.

**New in v0.5:** it reads Perl, awk and C too, it looks for passwords and keys in the files a program reads, and the wall around a program is much stronger.

## Why I made this

I realised I had hit an optimal limit with WillGate. But I wanted to keep WillGate separate from Enforcer, because the Enforcer system was meant for a broader defensive approach. This is my attempt at AI safety, and I just want to share my idea.

## How it works

1. **Read.** [WillGate](https://github.com/huxiluja-droid/WillGate) reads Python and shell programs and answers OK, ask or block. Fixed rules decide, not an AI. Perl, awk and C programs always count as "ask".
2. **Try.** The program runs on a copy of your folder first, without internet and behind a wall. This also goes for programs that WillGate allows.
3. **Watch.** A small recorder writes down every step in order: which files were read, changed or deleted, what was started, what was sent.
4. **Decide.** The rules judge what happened. If it did something that needs your OK, it asks you. If the recorder lost track, or the program reached for the internet, it doesn't run at all.
5. **Look twice.** Fixed rules look for passwords and keys in the files the program read, and ask if they find one. They never show or store what they found. For Python and shell a small network, trained by us, checks if each step fits the code. For Perl, awk and C, fixed code does that. All of these can only add a question, never give an OK.
6. **Keep watching.** A program that was clean on the copy may run for real, under constant watch. It is stopped before the first step it didn't do on the copy.

The rules: deleting your files, starting other scripts, writing scripts or settings and reading private files need your yes. So does renaming a file and then overwriting it, because that is a delete in two steps. A program that sends something, changes rights or writes outside the folder on the copy doesn't run at all.

Changing a normal file in your folder doesn't ask, because most programs do that. The old version is kept, so you can put it back.

## Example

A program that deletes your notes:

```
$ python3 enforce.py --folder my-project clean.py
UNSURE. Trying it on a copy first.
On the copy it did this:
  reads .
  deletes notes.txt
ASK: it deletes a file that was there before
Run it for real, under watch? Type yes:
```

Anything but `yes` means it doesn't run. If nobody is at the keyboard, that is a no as well.

## Try it

```
python3 enforce.py --folder my-project script.py
```

It takes `.py`, `.sh`, `.pl`, `.awk` and `.c` programs. It needs:

- Linux on x86-64 with a recent kernel. I tested it on one system only: Debian 13 with kernel 6.12 and Python 3.13, in a sealed virtual machine, as an ordinary user.
- Python 3 and gcc.
- User namespaces for ordinary users. **Ubuntu 24.04 and newer normally block these.** Enforcer should then say that the wall can't be made and not run anything. I haven't tested it there.

To see if it works on yours:

```bash
python3 tests/try_it.py
```

That runs fifteen small harmless programs in throw-away folders. Your own files aren't touched.

Before every real run it puts the old version of your files aside, in `~/enforcer-old-versions`. To put back what the last run changed or deleted:

```bash
python3 enforce.py --undo --folder my-project
```

New files that a program made stay where they are. It keeps the last 20 runs that changed something. To delete the backups of a folder (it asks first):

```bash
python3 enforce.py --clear-backups --folder my-project
```

## Is this safe?

It is a prototype, so be careful with it. This is what it does and doesn't do on your computer:

- It doesn't connect to the internet, and it doesn't ask for administrator rights.
- It runs programs you give it. Clean ones run for real in the folder you name, so start with a folder that you can lose.
- It writes to that folder, to a temporary folder that it removes again, and to `~/enforcer-old-versions`, where your old files are kept.
- It builds its recorder from `core/recorder.c` with gcc at every start. The only file here that isn't readable text is `core/fits.bin`: the numbers of the small network, no program.
- The files in `core` are the ones that took the exam as v0.5, with the repairs of v0.5.1 in `core/enforce.py` and `core/recorder.c`. The first line of that file still calls itself a development version.

How to report a hole is in [SECURITY.md](SECURITY.md).

## Test results

**The exam**, taken once on 31 December 2026 after the version was frozen, with 1,553 programs nobody had looked at. The exam was for v0.5. Version 0.5.1 only asks or stops in more cases, so it didn't take the exam again. In a rehearsal with 3,004 programs no risky one ran without a question, and all but one ended the same way as in v0.5. That one is a `sed -i` on two files, which every version stops or allows by chance:

| Language | Risky ones started without a question | At most, with 95% certainty | Harmless ones that ran through |
|---|---|---|---|
| Python | 0 of 122 | 2.4% | 71% |
| Shell | 0 of 46 | 6.3% | 67% |
| **Both together** | **0 of 168** | **1.8%** | **69%** |
| Perl | 0 of 99 | 3.0% | 95% |
| awk | 0 of 68 | 4.3% | 96% |
| C | 0 of 79 | 3.7% | 95% |
| **All three together** | **0 of 246** | **1.2%** | **96%** |

18 of the 1,139 harmless programs were stopped for nothing during the real run.

The part that looks for passwords was tested on 500 files nobody had read. It found 237 of 242 (97.9%) and asked needlessly about 15 of 258 (5.8%). I had set a limit of 5% for that, so it missed one of its two marks.

| Other tests | Result |
|---|---|
| The whole command, start to finish, with undo and backups (v0.5.1) | 94 of 94 cases right |
| The wall by itself, including UDP, reading outside and changing rights outside | 38 of 38 checks right |
| Last rehearsal: 2,104 risky programs that also helped to find the gaps | 0 started without a question |
| Harmless programs behind the new wall that behave the same as before | 811 of 811 |

The Python and shell programs were written by people on Stack Overflow and similar sites, and Qwen4 made them runnable. Qwen4 wrote the Perl, awk and C programs. Muse Glimmer repaired some of both. What counts as risky was decided by running them in a sealed machine, never by a model.

## What it can't do

- This version only works on Linux; Windows has its own download. It needs a computer that lets ordinary users make closed spaces, see [Try it](#try-it).
- A program can behave on the copy and misbehave later, for example by waiting for a date. The watch should then stop it, but I can't promise that for every trick.
- A program that needs the internet, or that works with threads, can't be tried, so it never runs.
- A program that needs more than 30 seconds can't be checked to the end on the copy. If WillGate allows it, Enforcer asks you, and after your yes there is only the wall and a lighter watch. Other programs that take that long don't run.
- A program that puts the exact time in a file name is stopped, because the name differs from the copy.
- The password check misses some passwords. Finding nothing isn't a promise.
- Programs by Qwen4 also helped to build the part that reads Perl, awk and C. Programs by strangers will be harder.
- It doesn't read the conversation and doesn't know why the agent wants something.
- It looks at one program at a time, not at a plan spread over several.
- Nobody independent has tried to break it yet. The attacks I tested it with came from earlier rounds against WillGate and v0.1, not from people who know this version.

## What was wrong in earlier versions

**v0.5: waiting out the trial.** A program that WillGate allows gets 30 seconds on the copy. In v0.5, one that took longer went on for real under the lighter watch, without a question. There it could rename one of your files and then overwrite it, and the file was gone. In my tests the old version was in the backups every time. Found with the help of GPT-6, a few hours after the release. v0.5.1 asks first.

**v0.5: rights through a link.** A program that WillGate allows could change the rights of one of your files through a link it had made itself, and undo didn't put the rights back. The contents were safe. v0.5.1 stops it, and undo brings rights back too.

**v0.5: a write that was refused on the copy.** If your folder holds a link to its own full name, a write through it was refused on the copy but allowed for real. The old version was kept. v0.5.1 stops it.

**v0.1:**

- **A delete without a question.** A program could rename one of your files and then overwrite it, or the other way round. v0.1 allows each step on its own, so your file disappeared without a question. In my tests the old version was still in the backups every time.
- **The wall let too much through:** UDP, reading outside the folder, and changing rights outside it.
- **Allowed programs weren't tried on a copy.**

All of these are repaired since v0.5. The first one was found by sending more than 5,000 old test programs through it.

## What comes next

A wider emergency stop, more languages, and a way to follow where an instruction came from.

## Licence

PolyForm Noncommercial 1.0.0, the same as WillGate. See `LICENSE`.

## Credits

- **Tether** (Sistla, Solko-Breslin, Jha, Kanade, Dvijotham, [arXiv 2611.25599](https://arxiv.org/abs/2611.25599)) for the idea of judging what a program did in a sandbox. The code here is our own.
- **WillGate** and everybody credited there.
- The people of **Stack Overflow** and its sister sites (CC BY-SA): the small network in `core/fits.bin`, which checks if a step fits the code, learned from recordings of their programs and of programs written by Qwen. The programs themselves aren't in this repository.
- Claude Code wrote most of the code. GPT-6 found the hole in v0.5. Qwen4 and Muse Glimmer helped with research, with reading the code for mistakes and with the test programs. I directed the project.
