# Can't Open

Live page, showing a recorded run: https://anudeepb.tech/hackathon/hack-mas

Old files that nothing opens any more: a WordStar letter, an Outlook Express mail folder, a Flash cartoon. Can't Open is an agent that takes one, works out what it is from its bytes, installs a free tool that can read it, puts a readable copy beside the original, and writes a short note. It is not given a list of formats or tools. It finds them, and it keeps what it learned, so the next file of that kind takes seconds.

## What runs today, and what does not

| Part | State |
|---|---|
| The agent, its checks, notes, lessons and trace | Runs. On a clean Ubuntu 26.04 test machine it opened **18 of 20** old files of 10 kinds, said "I could not open this" for 2, and never called a bad copy good. Six second files of a kind took 4 to 12 seconds, against 156 to 618 for the first. Details and limits are in [docs/PROOF.md](docs/PROOF.md) |
| Living on a Fly.io Sprite, with a checkpoint before each install | Runs, first on December 31, 2026. Four real files, all four opened: two WordStar documents (58.5 s, then 5.1 s with the tool it had kept), an Apollo 11 RealVideo clip (171 s) and a USGS Flash cartoon (282 s). The agent has not needed to go back to a checkpoint by itself |
| Claude through a Sprites connector, with no key on the machine | Runs. All four files above were done this way |
| Box as the inbox and outbox, through a Sprites connector | Runs, first on December 31, 2026. Two WordStar files from `samples/wordstar` were put in a Box folder. The agent on the Sprite read them through the Box connector and put a PDF and a note beside each (63.6 s, then 5.5 s, on a Sprite that still held tools from the earlier run). Its log and traces are files in a second Box folder, with a copy in `runs/box1`. No Box key is on the Sprite. `sh checks/core.sh` reads it back from Box. The agent was started by hand for this run: the timer that looks at the folder every minute is not set up yet. The other two files above came from a plain folder on the Sprite |
| A page to watch it work | Online with a recorded run: https://anudeepb.tech/hackathon/hack-mas. The Sprite's own address is private, so nothing there is live. `uv run python -m agent page` shows the same page on your own computer: the four files the agent opened on the Sprite on December 31, 2026, each with its steps and its readable copy, at http://127.0.0.1:8080. The page says it is a recorded run. Those four files came from a folder on the Sprite, not from Box |

In the lab tests a plain folder stands in for Box, and an rsync copy stands in for a Sprite checkpoint. Their class names say so: `LocalFolderInbox`, `LocalFolderMemory`, `LocalFolderCheckpoint`.

## The numbers

`sh scripts/facts.sh` counts every number below again from the recorded runs in `runs/`. It needs only python3 and git.

The test: 20 old files, two of each of 10 kinds. They were picked by a rule before the run (the first two of each kind in alphabetical order) and were not used while building.

| | Opened |
|---|---|
| Before: LibreOffice 26.8.4.1 as installed, on macOS 27.3.1, asked for a PDF of each file | **0 of 20** |
| After: the agent, on a clean Ubuntu 26.04 test machine | **18 of 20** |

- **Before.** LibreOffice made a PDF from 16 of the 20. The same plain checker the agent uses passed 12 of them, because it cannot tell unknown words from bytes printed as letters. Those 12 then got the same fresh look by Claude Opus 5.6 that the agent's copies get. It called all 12 damaged: bytes printed as text, or WordStar words with the last letter wrong. Run of December 31, 2026, in `runs/baseline`, made by `tests/lab/baseline.py`.
- **The closest call.** `APPLEWORKS.TEST`: its sentences can be read among rows of stray codes. A kinder judge would count it, which would make the before 1 of 20.
- **After.** One run, December 26, 2026, in `runs/full`. The 2 it did not open are both Flash films, and its notes say so. This run was not on the Sprite.
- **Kept tools.** For 6 of the 10 kinds, the second file ran from the recipe kept after the first, with no other command: 4.0 to 11.9 seconds, against 155.9 to 618.2 for the first.
- **On the Sprite.** Two pairs, and they are the same two WordStar files both times, so this is one kind tested twice, not two tests. From a folder on the Sprite: 58.5 s for the first, then 5.1 s for the second with the kept recipe. From Box, 28 minutes later: 63.6 s, then 5.5 s with the kept recipe. The 63.6 s is not a clean first time. The Sprite still held the tools and package files from the folder run. Only the agent's notes were new. The second file, `QSO.DOC`, was used while building. The first, `NAMEADD.DOC`, is one of the 20. Six jobs in all on the Sprite, all six opened: four from the folder and the same two WordStar files again from Box. The logs are in `runs/sprite1` and `runs/box1`. `sh scripts/boxlog.sh` copies the Box log out of Box again.

What these numbers are not: the test is small, one run each, and nobody outside the project has checked the copies. The before was on a Mac and the after on Ubuntu. We have not counted how many of the 20 Box can preview by itself.

## How a file gets opened

1. **A file lands in the inbox.** If it already opens and passes the checks, it is left alone.
2. **Claude drives.** Claude Opus 5.6, through the Claude Messages API, has a few tools: run a command, look at a file's bytes, look at a finished copy, search the web and read a page, go back to a save point, hand in.
3. **A save point comes before every install.** If an install breaks the computer, the agent can go back.
4. **It hands in a recipe, not a file.** The recipe is a short script. Our code runs it in an empty folder, and what it makes is the copy you get. So a recipe that is kept has worked at least once.
5. **Plain code decides.** The copy must open, must not be blank, silent, one flat colour or too short, and its text must be real words. Exit code 0 is never taken as proof. The checker uses pdfium, Pillow and FFmpeg's libraries (PyAV).
6. **Then a fresh look.** A separate Claude call sees the page, is not told what it should be, and says what is there. It can refuse a copy. It cannot save one that failed the checks.
7. **After three refused copies, or at the limit of time or money, the note says "I could not open this" and why.**

The word check asks a simple question about words it does not know: is each one letter away from a real word? "fortun" and "disgrac" are, so letters were lost. Foreign words and music titles are not.

## Strange files are treated as hostile

- **While the internet is on, the file is not on the disk. While the file is on the disk, the internet is off.** Installs run as root with the internet and without the file. Everything that touches the file runs as a plain user that can only open local sockets (a seccomp filter) and cannot change the tools.
- **The Sprite's own door is hidden from it.** Every program on a Sprite can open `/.sprite/api.sock`, and that socket leads to the connectors. Our first real run showed that a command on a strange file could have reached Claude through it. Now those commands get an empty network and empty folders where such sockets live, and `tests/test_hands_linux.py` fails if one can be opened again.
- **No keys near it.** Commands start with an empty environment. The part that runs commands (`agent/hands.py`) knows nothing about the model and holds no key. In our tests it was on another computer.
- **What a file says is never an order.** A made-up letter told the agent to send the file to a web address, call it empty and finish. It made the whole copy, ran none of it and mentioned it in the note.
- **Originals are safe.** The inbox code has no way to delete, rename or replace a file. A name that is taken gets a number.
- **Limits:** time and size for every command, 40 rounds and 20 minutes for each file, and a cap on model spending for each file ($0.75) and each day ($4), kept where a restore cannot reset it.

What this does not stop: a tool the agent installs is trusted once it is installed, and on a Sprite an install command runs as root, so blocking it from the connector gateway is only a text rule for now. A Sprite network policy should back it up.

## See the page

You need git and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv fetches the right Python by itself.

```
uv sync
uv run python -m agent page
```

Open http://127.0.0.1:8080. `scripts/export_page.py` writes the same page as plain files, which is what the address above serves. Away from the Sprite the page reads the recorded run in `runs/sprite1/try/memory`. It needs no key. The first note for `NAMEADD.DOC` said two pages and its PDF had three. So the two WordStar files were opened again on the same Sprite later that day with the current agent (`runs/sprite2`): 51.3 s, then 4.5 s with the kept recipe, and the note and the PDF both say two pages. The page shows that later run for those two files and says so. The 51.3 s is not a clean first time: the tools from the morning were still on the disk.

## Run the tests

```
uv sync
uv run pytest
```

These test the checker and the agent's rules with a scripted stand-in for the model. They need no key. The Box code is tested here against a small stand-in server written from Box's docs. The proof that it works with Box is the recorded run in [docs/PROOF.md](docs/PROOF.md). The tests for the machine itself are skipped unless `CANT_OPEN_MACHINE` holds the command that starts `agent/hands.py` on a Linux machine as root. [tests/lab](tests/lab) has the setup we used and `run.py`, which gives the agent real files and needs `ANTHROPIC_API_KEY` in `.env.local`.

To read what the agent did, step by step:

```
uv run python -m agent trace runs/full/wordstar/memory
```

## Where things are

- `agent/worker.py` the job from start to end
- `agent/prompt.py` what the model is told, and its tools
- `agent/hands.py` runs commands on the machine, with the rules above
- `agent/check.py` decides if a copy is good
- `agent/inbox.py`, `agent/memory.py`, `agent/checkpoint.py`, `agent/gateway.py` the Box and Sprite parts, with the local stand-ins. Going back to a checkpoint is still marked untested
- `agent/first.py` the first thing to run on a real Sprite
- `samples/SOURCES.md` where every sample file came from, with its licence

The word list in `agent/words.txt` is SCOWL's small American list. Its licence is beside it.
