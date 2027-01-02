# Can't Open

**For whoever ended up with the family's box of old disks.** Put a file that won't open in a Box folder, and an agent on a Fly.io Sprite puts a copy that opens beside it.

![Box's own preview of PS.MR.SUN says the file type is unsupported. Next to it, Box shows PS.MR.png, the agent's copy: a sun wearing sunglasses](docs/media/box-before-after.png)

- **See it:** https://cant-open-caqzn.sprites.app is the page on the agent's own Sprite. It replays four real jobs. The same run is at https://anudeepb.tech/hackathon/hack-mas for when the Sprite is off.
- **Watch it:** https://youtu.be/q-QfqbIaBzI, 1 minute 46 seconds.
- **The proof:** [18 of 20 old files opened, one by one](docs/PROOF.md). They were in ten formats LibreOffice can't read.
- **The longer story,** with the tools, the rules and the tests: [docs/STORY.md](docs/STORY.md).

## What it does

Old files that won't open any more: a WordStar letter, a RealPlayer video, a Print Shop picture. Put one in a Box folder. The agent wakes up within a minute, works out what the file is from its bytes, installs a free tool that can read it, puts a copy that opens beside the original, and writes a short note. Nobody starts it. It is not given a list of formats or tools. It finds them, and it keeps what it learned, so the next file like it can take seconds.

![The page: a Print Shop file, what Box says about it, and the sun in sunglasses the agent got out of it](media/page.png)

A lot of people typed in programs like these. WordStar had sold [650,000 copies by the fall of 1983](https://en.wikipedia.org/wiki/WordStar) (Wikipedia). That counts copies of one program, not families.

Box keeps files like these but can't show them. Its own preview showed **0 of 20** old test files and **17 of the agent's 18 copies** ([docs/PROOF.md](docs/PROOF.md)).

## Run it

You need git and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv fetches Python by itself. Tested with Python 3.13 and uv 0.9 on macOS.

```
git clone https://github.com/anudeep-bonagiri/cant-open && cd cant-open
uv sync
uv run pytest
uv run python -m agent page
```

The last line starts the page at http://127.0.0.1:8080. All of this works without a key: the tests use a scripted stand-in for the model, and the page shows a recorded run. Opening a new file needs your own Sprite with the Claude and Box connectors: see "The timer on your own Sprite".

## Where Fly.io and Box do the work

| Part | Its job here | Code |
|---|---|---|
| Sprites connector for Box | Lists the folder, downloads the old file, uploads the copy and the note. The key stays off the Sprite | [agent/inbox.py](agent/inbox.py) |
| A second Box folder | Holds the log, the recipes and the money spent, where a restore cannot wipe them | [agent/memory.py](agent/memory.py) |
| Sprites connector for Claude | Carries every model call, also without a key | [agent/gateway.py](agent/gateway.py), [agent/model.py](agent/model.py) |
| Sprites automation | Wakes the Sprite every minute for one look at the folder | [scripts/timer.sh](scripts/timer.sh), `look` in [agent/__main__.py](agent/__main__.py) |
| Sprite checkpoint | Taken before every install | [agent/checkpoint.py](agent/checkpoint.py) |
| The Sprite's disk | Keeps the tools, so the next file of a kind takes seconds | `_do_use_lesson` in [agent/worker.py](agent/worker.py) |

## What runs today, and what does not

| Part | State |
|---|---|
| The agent, its checks, notes, lessons and trace | Runs. On a clean Ubuntu 26.04 test machine it opened **18 of 20** old files of 10 kinds, said "I could not open this" for 2, and never called a bad copy good. Six second files of a kind took 4 to 12 seconds, against 156 to 618 for the first. Details and limits are in [docs/PROOF.md](docs/PROOF.md) |
| Watching the Box folder by itself | Ran every minute from December 31, 2026 to January 1, 2027. Paused since then to keep the bill small, and `sh scripts/timer.sh on` starts it again. A Sprites automation wakes the Sprite every minute and the agent looks at the folder. Three files put in through Box's website while the Sprite was asleep were started 42, 43 and 46 seconds later by the timer alone, and each came back with a copy and a note. The first run of this test failed and is written down too. The marks were set before both runs: "The timer" in [docs/PROOF.md](docs/PROOF.md), counted by `python3 checks/timer.py` |
| Living on a Fly.io Sprite, with a checkpoint before each install | Runs, first on December 31, 2026. A checkpoint is taken before every install. Going back to one and then finishing the job was tested on a copy of the Sprite, with a scripted model: `runs/restore1`. No real file has needed it yet |
| Claude through a Sprites connector, with no key on the machine | Runs. Every file on the Sprite was done this way |
| Box as the inbox and outbox, through a Sprites connector | Runs. The agent lists the folder, downloads the old file, uploads the copy and the note beside it, and keeps its own log in a second Box folder, where a restore cannot wipe it. No Box key is on the Sprite. `sh checks/core.sh` reads a finished job back from Box |
| A page to watch it work | https://cant-open-caqzn.sprites.app is the Sprite's own address, open to anyone since December 31, 2026. It shows a recorded run: the four files that came in through Box that day with nobody starting the agent, each with its steps and its copy. It also says when the agent last looked in Box, and that is live: it counts up, and drops back after each new look. It never shows a file that comes in now. https://anudeepb.tech/hackathon/hack-mas has the same run on another host, and `uv run python -m agent page` shows it on your own computer, at http://127.0.0.1:8080 |

In the lab tests a plain folder stands in for Box, and an rsync copy stands in for a Sprite checkpoint. Their class names say so: `LocalFolderInbox`, `LocalFolderMemory`, `LocalFolderCheckpoint`.

## The numbers

`sh scripts/facts.sh` counts the numbers below again from the recorded runs in `runs/`, except the 171 and 282 seconds, which are in `runs/sprite1`. It needs only python3 and git.

The test: 20 files in old formats, two of each of 10 kinds. The kinds were picked because a stock LibreOffice cannot read them and a free Linux tool can, so the 0 below is what that choice gives. Works and WordPerfect files are left out, because LibreOffice opens them. Inside a kind the files were picked by a rule before the run (the first two in alphabetical order), and the agent had not been given any of them before. Files of every kind, and most of these 20, had been converted by hand while looking into the formats ([docs/FORMATS.md](docs/FORMATS.md)). The agent was told none of that. Some are newer files in an old format: [samples/SOURCES.md](samples/SOURCES.md) has the dates.

| | Opened |
|---|---|
| Before: LibreOffice 26.8.4.1 as installed, on macOS 27.3.1, asked for a PDF of each file | **0 of 20** |
| After: the agent, on a clean Ubuntu 26.04 test machine | **18 of 20** |

| | Shown in Box's own preview |
|---|---|
| The 20 old files | **0 of 20** |
| The agent's 18 copies | **17 of 18** |

- **Before.** LibreOffice made a PDF from 16 of the 20. The same plain checker the agent uses passed 12 of them, because it cannot tell unknown words from bytes printed as letters. Those 12 then got the same fresh look by Claude Opus 5.6 that the agent's copies get. It called all 12 damaged: bytes printed as text, or WordStar words with the last letter wrong. Run of December 31, 2026, in `runs/baseline`, made by `tests/lab/baseline.py`.
- **The closest call.** `APPLEWORKS.TEST`: its sentences can be read among rows of stray codes. A kinder judge would count it, which would make the before 1 of 20.
- **After.** One run, December 26, 2026, in `runs/full`. The 2 it did not open are both Flash films, and its notes say so. This run was not on the Sprite.
- **Kept tools.** For 6 of the 10 kinds, the second file ran from the recipe kept after the first, with no other command: 4.0 to 11.9 seconds, against 155.9 to 618.2 for the first.
- **On the Sprite, from Box, by itself.** Four files that had never been through Box. PS.MR.SUN (a picture from The Print Shop, a 1980s program) broke off twice in the failed first run. After a fix to the code the timer started it a third time, and that start took 66 seconds. a11v.1092530.rm (Apollo 11 RealVideo): 168.4 s. We_Wish_You_A_Merry_Christmas.mid: 46.6 s. XMAIL.DOC (WordStar): 8.4 s with the recipe kept from an earlier file. The logs are in `runs/timer0` and `runs/timer1`. The Sprite still held tools from earlier runs, so these are not clean first times.
- **On the Sprite, started by hand, earlier that day.** Two pairs, and they are the same two WordStar files both times, so this is one kind tested twice. From a folder on the Sprite: 58.5 s for the first, then 5.1 s for the second with the kept recipe. From Box, 28 minutes later: 63.6 s, then 5.5 s. The folder run also opened an Apollo 11 RealVideo clip (171 s) and a USGS Flash cartoon (282 s). The logs are in `runs/sprite1` and `runs/box1`.

What these numbers are not: the test is small, one run each, and nobody outside the project has checked the copies. The before was on a Mac and the after on Ubuntu. The Box count is one account, looked at once, in a browser we drove with a script. The copy it did not show is an MP4, which Box says this account can't preview.

## How a file gets opened

1. **A file lands in the Box folder.** The timer's look finds it within a minute and starts the agent as a process of its own, because Fly refuses a checkpoint while a timer's command runs. If the file already opens and passes the checks, it is left alone.
2. **Claude drives.** Claude Opus 5.6, through the Claude Messages API, has a few tools: run a command, look at a file's bytes, look at a finished copy, search the web and read a page, go back to a save point, hand in.
3. **A save point comes before every install.** If an install breaks the computer, the agent can go back.
4. **It hands in a recipe, not a file.** The recipe is a short script. Our code runs it in an empty folder, and what it makes is the copy you get. So a recipe that is kept has worked at least once.
5. **Plain code decides.** The copy must open, must not be blank, silent, one flat colour or too short, and its text must be real words. Exit code 0 is never taken as proof. The checker uses pdfium, Pillow and FFmpeg's libraries (PyAV).
6. **Then a fresh look.** A separate Claude call sees the page, is not told what it should be, and says what is there. It can refuse a copy. It cannot save one that failed the checks.
7. **After three refused copies, or at the limit of time or money, the note says "I could not open this" and why.**

The word check asks a simple question about words it does not know: is each one letter away from a real word? "fortun" and "disgrac" are, so letters were lost. Foreign words and music titles are not.

## Strange files are treated as hostile

- **While the internet is on, the file is not on the disk. While the file is on the disk, the internet is off.** Installs run as root with the internet and without the file. Everything that touches the file runs as a plain user that can only open local sockets (a seccomp filter) and cannot change the tools.
- **The Sprite's own door is hidden from it.** Every program on a Sprite can open `/.sprite/api.sock`, and that socket leads to the connectors. Our first real run listed that socket as one any command could open. Now those commands get an empty network and empty folders where such sockets live, and `tests/test_hands_linux.py` fails if one can be opened again.
- **No keys near it.** Commands start with an empty environment. The part that runs commands (`agent/hands.py`) knows nothing about the model and holds no key. In our tests it was on another computer.
- **What a file says is never an order.** A made-up letter told the agent to send the file to a web address, call it empty and finish. It made the whole copy, ran none of it and mentioned it in the note.
- **Originals are safe.** The inbox code has no way to delete, rename or replace a file. A name that is taken gets a number.
- **Limits:** time and size for every command, 40 rounds and 20 minutes for each file, and a cap on model spending for each file ($0.75) and each day ($4), kept where a restore cannot reset it. When the day's money is used, the files that are left wait and the agent goes on with them the next day.

What leaves the Sprite: the first and last bytes of a file, any other part Claude asks to see, what the tools print, and pictures and text of the copy go to Claude.

What this does not stop: a tool the agent installs is trusted once it is installed, and on a Sprite an install command runs as root, so blocking it from the connector gateway is only a text rule for now. A Sprite network policy should back it up.

## The page

`uv run python -m agent page` serves it. Away from the Sprite it reads the recorded run in `runs/timer1/memory` and shows the files the timer brought in. The plain names on the disks and what Box's preview said were added by hand, in `runs/timer1/page.json`. `scripts/export_page.py` writes the same page as plain files, which is what anudeepb.tech serves.

On the Sprite, `sh scripts/sprite_page.sh on` starts it as the service named `http`, the one a Sprite's address leads to, and `public` opens that address to everyone. [agent/serve_page.sh](agent/serve_page.sh) gives it a user of its own that owns nothing. To that user the socket that leads to the connectors, the agent's log and every real file are empty folders. `sh scripts/sprite_page.sh check` asks for them from outside.

## The timer on your own Sprite

`agent/sprite_setup.sh` has the steps for a new Sprite. Then put the two Box folder ids in `.env.local` and run `sh scripts/timer.sh on`. `off` pauses it, `show` prints Fly's own record of the last look, and `log DIR` copies a run out. Each look takes about 4 seconds, and the Sprite is set to sleep again after 10 quiet seconds.

## The tests

`uv run pytest` tests the checker and the agent's rules with a scripted stand-in for the model. It needs no key. The Box code is tested here against a small stand-in server written from Box's docs. The proof that it works with Box is the recorded run in [docs/PROOF.md](docs/PROOF.md). The tests for the machine itself are skipped unless `CANT_OPEN_MACHINE` holds the command that starts `agent/hands.py` on a Linux machine as root. [tests/lab](tests/lab) has the setup we used and `run.py`, which gives the agent real files and needs `ANTHROPIC_API_KEY` in `.env.local`.

To read what the agent did, step by step:

```
uv run python -m agent trace runs/full/wordstar/memory
```

## Where things are

- [agent/__main__.py](agent/__main__.py) the look the timer runs every minute, and the start of a job
- [agent/worker.py](agent/worker.py) the job from start to end
- [agent/prompt.py](agent/prompt.py) what the model is told, and its tools
- [agent/hands.py](agent/hands.py) runs commands on the machine, with the rules above
- [agent/check.py](agent/check.py) decides if a copy is good
- [agent/inbox.py](agent/inbox.py), [agent/memory.py](agent/memory.py), [agent/checkpoint.py](agent/checkpoint.py), [agent/gateway.py](agent/gateway.py) the Box and Sprite parts, with the local stand-ins. Going back to a checkpoint is tested by [tests/lab/restore_on_sprite.py](tests/lab/restore_on_sprite.py)
- [agent/first.py](agent/first.py) the first thing to run on a real Sprite
- [samples/SOURCES.md](samples/SOURCES.md) where every sample file came from, with its licence

The word list in [agent/words.txt](agent/words.txt) is SCOWL's small American list. Its licence is beside it.

The code is under the MIT licence: [LICENSE](LICENSE). The sample files keep their own licences, listed in [samples/SOURCES.md](samples/SOURCES.md).
