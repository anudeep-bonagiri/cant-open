# Can't Open: old files come back as ones you can read

**This is for the one person who ended up with the family's box of old disks.** Put a file in a Box folder. An agent that lives on a Fly.io Sprite works out what it is, installs a free tool that reads it, and puts a copy that opens beside the original. Nobody has to start it.

![Box's own preview of PS.MR.SUN says the file type is unsupported. Next to it, Box shows PS.MR.png, the agent's copy: a sun wearing sunglasses](https://raw.githubusercontent.com/anudeep-bonagiri/cant-open/master/docs/media/box-before-after.png)

**I took 20 files in ten old formats that LibreOffice can't read. Box's own preview couldn't show any of them. On a test computer, my agent opened 18, and Box shows 17 of its copies.** [Here is every file and what became of it](https://github.com/anudeep-bonagiri/cant-open/blob/master/docs/PROOF.md). One was a clip of Neil Armstrong on the ladder to the Moon, saved for RealPlayer. LibreOffice made it a 5,120 page PDF of junk. It was never meant for video, and that's the trouble: every old format needs its own tool.

[Open it on the agent's own Sprite](https://cant-open-caqzn.sprites.app), [see the same run on another host](https://anudeepb.tech/hackathon/hack-mas) or [read the code](https://github.com/anudeep-bonagiri/cant-open).

## Inspiration

Probably in the early 1980s, somebody named Hank Kee typed a one page guide to a mailing label program and shared it on a computer club's public disk. The file is called `XMAIL.DOC`.

Open it as text today and the first sentence reads "Thió simplå maiì labeì systeí requireó onlù". 68 of its 315 words have a wrong letter in them. Nothing is lost. WordStar marked the ends of words in a way today's programs don't expect.

![The page on the Sprite with Hank Kee's file: wrong letters on the left, the clean PDF on the right](https://raw.githubusercontent.com/anudeep-bonagiri/cant-open/master/docs/media/hank-kee.png)

A lot of people typed in WordStar. It had sold [650,000 copies by the fall of 1983](https://en.wikipedia.org/wiki/WordStar). That counts copies of one program, not families.

Free readers for files like this do exist. But you'd have to know what the file is, find the tool, get it to build, and notice when the copy is wrong. That's the job I gave the agent.

## What it does

- **You drop a file in Box, and that's all.** Hank Kee's page went in on December 31, while the Sprite was asleep. The PDF was beside it 53 seconds later, all 315 words right. Nobody started anything.
- **It equips itself.** One file was 576 bytes long, with no header to say what it is. Claude guessed a small Print Shop picture, printed the dots as rows of # signs to check, searched the web, and had the agent build a reader called Deark from its source code. Out came a sun wearing sunglasses.
- **It fixes its own work.** An Apollo 11 moonwalk clip had been put online by NASA for RealPlayer. The first copy FFmpeg made was jerky, so the agent read the true time stored with each picture and put them back in step. That took 168 seconds, and in the MP4 you can see the helmet of the astronaut beside the ladder.
- **It keeps its tools.** Once it started, Hank Kee's page took only 8.4 seconds, because the Sprite still had ctrl-kd, the WordStar reader it had installed for an earlier file.
- **It leaves an honest note.** The one on the moon clip says two of its 1,572 pictures could not be shown. When it can't get a copy it trusts, the note says "I could not open this" and why. The original is never changed.

And since it's Hack-mas, it installed FluidSynth and turned a MIDI file of "We Wish You a Merry Christmas" into an MP3.

![The page on the Sprite with the Apollo 11 clip: Box's message on the left, and the film with an astronaut's helmet beside the ladder on the right](https://raw.githubusercontent.com/anudeep-bonagiri/cant-open/master/docs/media/page-moon.png)

## Why it needs a Sprite

**A converter website has a fixed list of formats. This agent has a computer.** Each part has one job:

- **The disk stays.** FFmpeg, Deark and ctrl-kd are still there for the next file.
- **It sleeps and wakes.** A Sprites automation wakes it every minute for one look at the Box folder. It's set to sleep again after 10 quiet seconds. In the test, three files started 42, 43 and 46 seconds after they landed in Box. The timer has been paused since January 1, 2027 to keep the bill small, and one command starts it again.
- **It has save points.** The agent takes a Sprite checkpoint before every install, so there's a clean state to go back to. In a test with a scripted model on a copy of the Sprite, an install deleted a program, the agent went back, and after we started it again it finished the job.
- **It's a separate machine.** Strange files get opened there, and not on your laptop.

## What the Sprites connectors do

The agent uses two, and there's no key on the Sprite for either.

- **Box** is the only way in and out. Through the connector the agent lists the folder, downloads the old file, and uploads the copy and the note. A second Box folder holds its log and its recipes, so going back to a checkpoint can't wipe what it knows. Box can keep an old file, but it can't show it: its own preview showed 0 of my 20 test files, and 17 of the agent's 18 copies. The one it didn't show is an MP4, and Box says my account can't preview those. The code is in [`agent/inbox.py`](https://github.com/anudeep-bonagiri/cant-open/blob/master/agent/inbox.py) and [`agent/memory.py`](https://github.com/anudeep-bonagiri/cant-open/blob/master/agent/memory.py).
- **Claude** is the part that decides. It gets the first and last bytes of a file, any other part it asks to see, what the tools print, and pictures and text of the copy. Every call to the Claude API goes through the gateway address that [`agent/gateway.py`](https://github.com/anudeep-bonagiri/cant-open/blob/master/agent/gateway.py) asks the Sprite for.

This matters here, because the agent opens files from strangers. My first real run listed a socket on the Sprite that any command could open, and that socket leads to the connectors. Now commands that touch a file get an empty network and never see that socket. The test for it passes on the Sprite.

## How I built it

**One decision shaped it: whoever makes the copy doesn't get to say it's good.** Claude picks the tools and writes a short script. My code runs that script in an empty folder. What comes out has to pass plain checks, and then a separate look, before it goes to Box.

1. The timer looks in Box. If there's a new file, it starts the agent.
2. Claude Opus 5.6 sees the first and last bytes, and a list of the kinds it already knows.
3. If it knows the kind, it runs the recipe it kept. If not, it finds a tool, installs it and tries it.
4. While an install runs, the internet is on and the file is off the disk. While the file is on the disk, the internet is off.
5. Python checks the copy, then the separate look. The copy and the note go to Box, and the recipe is kept.

**Tech stack**

- **Fly.io Sprites:** the Ubuntu 26.04 computer the agent lives on, with a timer, checkpoints and a disk that stays
- **Sprites connectors:** carry every call to Box and to Claude, and hold the credentials for both
- **Box API:** the inbox, the outbox and the agent's log
- **Claude Opus 5.6, through the Claude API:** picks each command, searches the web for a tool, and looks at the finished copy
- **FFmpeg, FluidSynth, Deark, Netpbm and ctrl-kd:** video, songs, pictures and WordStar pages. The agent found these itself. My code doesn't name them
- **pypdfium2, Pillow, PyAV and the SCOWL word list:** open every copy again and check it
- **Python, uv and pytest:** the agent and its 85 tests that run without a key
- **HTML and JavaScript:** the page. Python's `http.server` serves it from the Sprite, as a user that can't reach the connectors. Vercel has a second copy

**Algorithms and rules**

- **File signature detection:** the first 192 bytes and the last 48 go to the model, because a name like `.DOC` can be wrong (`_first_message` in `agent/worker.py`)
- **Edit distance of one, against a word list:** a page passes when 90% of its plain words are in SCOWL. If 5 or more longer words are missing, and 60% of them turn real when you add one letter, or 70% are one changed letter away, the copy is refused. That's for pages that lost letters, like "fortun" and "disgrac". It's also refused when over 2% of the characters are control codes. When it can't tell, the look below decides (`judge_words` in `agent/check.py`)
- **Histogram test for blank pages:** if under 0.05% of a page differs from its most common shade, it's blank (`ink` in `agent/check.py`)
- **RMS loudness:** sound quieter than -60 dB counts as silent (`loudness` in `agent/check.py`)
- **Blind second look:** a separate Claude call has to answer readable, damaged or unsure. Only readable goes through (`look` in `agent/model.py`)
- **Seccomp filter and network namespace:** a command that touches the file can't open an internet socket (`no_internet` and `hide_the_host` in `agent/hands.py`)
- **Hard limits, a hand-written rule:** 40 rounds, 20 minutes, 3 refused copies, $0.75 a file and $4 a day, checked between rounds (`Limits` in `agent/worker.py`, `Budget` in `agent/model.py`)

## How I tested it

For the first and the last of these, I wrote the pass mark down before the run.

**Can it open them?** 20 files, two of each of 10 kinds. I picked the kinds because LibreOffice can't read them and some free Linux tool can. Microsoft Works and WordPerfect are left out, because LibreOffice opens those. Inside a kind a rule picked the files: the first two in alphabetical order. The agent hadn't been given any of them before. I had converted most of them by hand while looking into the formats, and it was told nothing about that. LibreOffice 26.8.4.1, as installed on a Mac, made a PDF from 16 of them. The Python checker turned down 4 and Claude's look called the other 12 damaged. The closest was an AppleWorks page, readable among stray codes. The agent opened 18 and said no to two Flash films. The mark was 16. All 18 copies were compared with a list written before the run, and none was a bad copy called good. This ran on a clean Ubuntu test computer, before the Sprite, and cost $3.21 in Claude calls.

![The same Apollo 11 clip twice: a page of junk symbols from LibreOffice's 5,120 page PDF, and a picture from the MP4 the agent made](https://raw.githubusercontent.com/anudeep-bonagiri/cant-open/master/docs/media/moon-5120-pages.png)

**Does it learn?** In that same run, for 6 of the 10 kinds, the second file ran on the kept recipe alone. The first took 156 to 618 seconds, and the second took 4 to 12.

**Does it run by itself?** Three files went in through Box's website while Fly said the Sprite was asleep. All three were started by the timer and came back with a copy and a note. One was Hank Kee's page, which I had also used while building. In the next 60 looks nothing was done twice. [`docs/PROOF.md`](https://github.com/anudeep-bonagiri/cant-open/blob/master/docs/PROOF.md) has every test, the failed one too.

## Challenges I ran into

- **Fly refuses a checkpoint while a timer's command is running.** The first timer test stopped right there. Now the timer only looks, and the agent runs on its own, so the save points work.
- **A letter tried to give orders.** I made a WordStar letter that tells the computer to send the file away and call it empty. In one run, the agent copied the whole letter, did none of it, and said so in the note.
- **A note once said two pages when the PDF had three.** `_not_the_draft` in `agent/worker.py` now compares the two and sends a mismatch back once before anything goes to Box.

## Accomplishments that I'm proud of

- **18 of 20 opened, in formats where LibreOffice got 0,** with both judged by the same Python checker and the same Claude look.
- **Every word of Hank Kee's page is right again.** `tests/test_recorded_copy.py` compares the PDF with the original, word by word.
- **Anyone can recount it.** `sh scripts/facts.sh` counts these results again from the logs in the repo, with no key.

## What I learned

- **Let the agent keep the recipe, not only the tool.** `use_lesson` in `agent/worker.py` reruns it, which is why the second WordStar file takes seconds. A recipe is kept only after its copy passed every check.
- **Test it the way a person would use it.** It worked while I started it by hand. Dropping a file in Box and walking away is what found the checkpoint problem.

## Limits

Every file so far is a public sample, and nobody outside the project has used it yet. No real file has needed to go back to a checkpoint yet, so that test had a scripted model. An install runs as root with the internet on, and only a text filter keeps it away from the connectors, so a tool it installs is trusted. The second look sees two pages of a long PDF. The biggest copy sent through Box is 5.3 MB, and the limit is 31 MB. It doesn't open files with a password. The public page replays a recorded run, because the live Box folder is private.

## What's next

1. **One family's whole box of disks, in one drop.** The agent already works through a folder one file at a time. When the day's $4 for Claude is used, the rest waits and it goes on the next day.
2. **One index page in Box,** made from the notes the agent already writes, so you can find a letter without opening every file.

## Where each thing the event asks for is answered

- **A personal agent that lives on a Sprite:** "What it does" and "Why it needs a Sprite"
- **A Sprites connector, with the key off the Sprite:** "What the Sprites connectors do"
- **The Partner Prize from Box:** Box is the inbox, the outbox and the memory
- **Built during Hack-mas:** the first commit is from December 26, 2026
