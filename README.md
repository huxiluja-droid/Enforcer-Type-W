# Enforcer (Type-W)

An AI agent wants to run a program on your computer. Enforcer reads it first. If it can't tell what the program does, it runs it on a throw-away copy of your folder, watches every step, and shows you what really happened before anything touches your files.

This is an early prototype for Linux, for demo use. No independent expert has looked at it. Please don't protect a real system with it.

**In its exam**, taken once on programs nobody had looked at, 0 of 184 risky programs would have run without a question. Of 617 harmless ones, 72% ran without a question. The programs were ordinary ones, not written by attackers.

## Why I made this

I realised I had hit an optimal limit with WillGate. But I wanted to keep WillGate separate from Enforcer, because the Enforcer system was meant for a broader defensive approach. This is my attempt at AI safety, and I just want to share my idea.

## How it works

1. **Read.** [WillGate](https://github.com/huxiluja-droid/WillGate) reads the program and answers OK, ask or block. Fixed rules decide, not an AI.
2. **Try.** If WillGate would ask, the program runs on a copy, without internet and behind a wall.
3. **Watch.** A small recorder writes down every step in order: which files were read, changed or deleted, what was started, what was sent.
4. **Decide.** The rules judge what happened. If it did something that needs your OK, it asks you. If the recorder lost track, or the program reached for the internet, it doesn't run at all. A small network, trained by us, also checks if each step fits the code. It can only add a question, never give an OK.
5. **Keep watching.** A program that was clean on the copy may run for real, but flagged and under constant watch. It is stopped before the first step it didn't do on the copy.

The rules: deleting your files, starting other scripts, writing scripts or settings and reading private files need your yes. A program that sends something, changes rights or writes outside the folder on the copy doesn't run at all.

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

It needs Linux on x86-64, Python 3 and gcc, and it only takes `.py` and `.sh` programs. I tested it from a clean copy, as an ordinary user, on one system: Debian 13 with Python 3.13 in a sealed virtual machine. I haven't tried it on other computers.

To see if it works on yours:

```bash
python3 tests/try_it.py
```

That runs nine small harmless programs in throw-away folders. Your own files aren't touched.

Before every real run it puts the old version of your files aside, in `~/enforcer-old-versions`. To put back what the last run changed or deleted:

```bash
python3 enforce.py --undo --folder my-project
```

New files that a program made stay where they are. It keeps the last 20 runs that changed something. To delete the backups of a folder (it asks first):

```bash
python3 enforce.py --clear-backups --folder my-project
```

## Test results

| Test | Result |
|---|---|
| First trial: 100 harmless programs that WillGate asks about | 45 cleared, 55 still ask |
| First trial: 100 risky programs | 0 cleared |
| 28 tricks to hide from the recorder | all seen, after the first round found 2 real holes that I closed |
| 23 programs that behave on the copy and turn bad for real | all stopped before any damage |
| Harmless programs stopped for nothing by the watch | 1 of 45 |
| The wall by itself: writing, deleting, moving, links, TCP and signals to outside | 15 of 15 refused |
| The whole command, start to finish, with undo and backups | 44 of 44 cases right |
| Programs WillGate allows, stopped for nothing by the light watch | 3 of 300 |
| Dress rehearsal on 2,886 harmless programs from earlier tests | 75% ran without a question, 60% with WillGate alone |
| The same with 1,277 risky ones | 1 was cleared by the trial (the `find` below); the watch stopped it before the delete |
| **The exam**, taken once: 184 risky programs nobody had looked at | **0 ran without a question** (with 95% certainty at most 1.6%) |
| The exam: 617 harmless programs nobody had looked at | 447 ran without a question (72%); with WillGate alone 281 (46%) |
| The exam: of those 447, stopped for nothing by the watch | 14 |

The programs come from Stack Overflow and similar sites, not from attackers. The labels were also made by running them in a sealed machine, with an older recorder, so both could share a blind spot.

## What it can't do

- It only works on Linux, and only with Python and shell programs. Anything else isn't run.
- A program can behave on the copy and misbehave later, for example by waiting for a date.
- A program can depend on something that is different on the copy. `find . -inum 1234 -delete` deletes whichever file has that number on the disk, so on the copy it may delete nothing and look clean. In my test the watch stopped it before the delete, but the trial had let it through.
- A program that needs the internet, or that works with threads, can't be tried, so it never runs.
- The wall alone doesn't stop UDP, reading outside the folder, or changing the rights of a file outside it. During a trial and under full watch the recorder does. A program that WillGate calls OK gets no trial, only the wall and a light watch. The light watch stops it from reading in people's folders and from changing rights, but not from sending UDP. It also doesn't check that the program sticks to what WillGate read. A stronger wall and that check come after v0.5's other parts.
- It doesn't read the conversation and doesn't know why the agent wants something.
- It looks at one program at a time, not at a plan spread over several.
- Nobody independent has tried to break it yet. The tricks in the table above are from my own tests, written with the same AI that wrote the code.

## What comes next

Look forward to a v0.5 release in the first week of January 2027. It is meant to look inside files for passwords and to read more languages. Windows and a way to follow where an instruction came from aren't in this version either.

## Licence

PolyForm Noncommercial 1.0.0, the same as WillGate. See `LICENSE`.

## Credits

- **Tether** (Sistla, Solko-Breslin, Jha, Kanade, Dvijotham, [arXiv 2611.25599](https://arxiv.org/abs/2611.25599)) for the idea of judging what a program did in a sandbox. The code here is our own.
- **WillGate** and everybody credited there.
- The people of **Stack Overflow** and its sister sites (CC BY-SA): the small network in `core/fits.bin`, which checks if a step fits the code, learned from recordings of their programs and of programs written by Qwen. The programs themselves aren't in this repository.
- Claude Code wrote most of the code. Qwen4 helped with research and with reading the code for mistakes. I directed the project.
