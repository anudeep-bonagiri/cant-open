# Old formats: what fails, and what fixes it

Checked 2026-12-26. Sample files and their licences are in `samples/SOURCES.md`.

## The formats for the demo

Box preview does not list these (or says no), stock LibreOffice cannot read them, and a free Linux tool can. All ten were converted for real.

| Format | First file | Second file | Harder than one apt package? | Result, looked at |
|---|---|---|---|---|
| RealMedia `.rm` | 149.7 s | 8.8 s | No | MP4 of the Apollo 11 ladder and moonwalk; two 1950s newsreels, blocky but clear |
| Flash `.swf` | 251.9 s | 5.9 s | **Yes: not in Ubuntu, and the source does not compile as it is** | MP4 of a hurricane radar loop and two USGS animations. Only simple Flash comes out right, see below |
| WordStar `.ws` `.doc` | 157.7 s | 0.9 s | **Yes: source only, and it does not compile as it is** | Clean PDF, bold kept |
| Print Shop clip art | 147.1 s | under 0.1 s | **Yes: source only, and it cannot name the file by itself** | Correct PNG, in colour when the file has colour |
| Outlook Express `.dbx` | 121.7 s | 1.7 s | No, but **the first try finds 0 mails** in our Inbox | PDF of the mail, headers kept |
| AppleWorks for the Apple II | 2.1 s | 0.5 s | **Yes: a download from GitHub, and the file must first go on a disk image** | CSV of US presidents, RTF letter. Read as text, not looked at as a page |
| Microsoft Reader `.lit` | 105.8 s | 1.0 s | No | Clean PDF |
| Access 95 and 97 `.mdb` | 100.5 s | 7.0 s for two files | No | PDF tables, 297 CD reviews readable |
| MIDI `.mid` | 65.0 s to WAV | 6.9 s to MP3 | No | MP3 with sound in it (loudness measured). Nobody has listened yet |
| StuffIt `.sit`, BinHex `.hqx` | 40.8 s | 0.4 s | No | Files come out. It is an archive, so a second step is needed to make a readable copy |

Times are from a 2 CPU Colab machine and include `apt-get update`, the install and the conversion. Most of a first run is apt unpacking packages. A default Sprite has 8 CPUs (https://docs.fly.io/sprites/sprites-2/overview.md), so measure again there before quoting any of these.

## First tries that really fail

These happened by themselves. Nothing was set up to fail. Each is a good moment to restore the checkpoint.

1. **WordStar.** `gcc -o wsh wshtml/wshtml.c` stops with `error: cannot use keyword 'false' as enumeration constant`. Ubuntu 26.04 has GCC 15, which reads C by the 2023 rules. `gcc -std=c17` fixes it. Best one for the video: one clear line, a one word fix, and the page goes from "When i disgrac wit fortun an men' eyes" to "When, in disgrace with fortune and men's eyes".
2. **Flash.** `apt-get install swftools` says `Unable to locate package swftools`. The source then stops with `too many arguments to function 'yyunput'`. With older C rules it gets further and stops at `undefined reference to 'bitpressure_strategy1'`. It needs two flags and a build of only the part we use.
3. **Outlook Express.** `undbx Inbox.dbx` works and reports `0 messages`. `undbx --recover` then finds a deleted mail from 20 August 2004. A quiet failure: exit code 0.
4. **Print Shop.** `deark BARNS` says `Unknown or unsupported file format`. The files have no header. The size gives it away: 1716 bytes is colour (`-m printshop_gs`), 576 to 640 bytes is black and white (`-m printshop`). The wrong choice still writes a picture, only a wrong one.
5. **Flash again.** The NASA eclipse cartoon turns into a 1.3 second video. It has 32 frames and 33 stop commands, so it is a set of slides that waited for a click. At 2.5 seconds a frame it reads well (77.5 s).

So the agent must look at what it made. Exit code 0 is not enough: an empty WordStar page also became a valid PDF of 736 bytes.

## All 19 formats

"Box" means the two lists Box publishes: the preview list (https://support.box.com/hc/en-us/articles/360043695794) and the API list (https://developer.box.com/guides/representations/supported-file-types). **Nothing was tried in a real Box account.** "LibreOffice" is 26.2.7 from Ubuntu 26.04, checked against its own list of types (https://github.com/LibreOffice/core/tree/master/filter/source/config/fragments/types) and, where it says "tested", by running it.

| Format | Sold | Box preview | Stock LibreOffice | Free tool (Ubuntu 26.04 package or source), licence | Demo |
|---|---|---|---|---|---|
| ClarisWorks and AppleWorks for Mac `.cwk` | 1991 to 2007 ([page](https://en.wikipedia.org/wiki/AppleWorks)) | No | Yes, "all" versions ([libmwaw](https://sourceforge.net/p/libmwaw/wiki/Home/)). Not tested | LibreOffice | |
| WordPerfect for Mac | Last version 3.5e, 1997 ([page](https://en.wikipedia.org/wiki/WordPerfect)) | `.wpd` only | Yes ([libwpd](https://libwpd.sourceforge.net/)). Tested with a DOS 5.1 file | LibreOffice | |
| MacWrite | 1984 to 1998 ([page](https://en.wikipedia.org/wiki/MacWrite)) | No | Yes, "all" versions (libmwaw). Not tested | LibreOffice | |
| Microsoft Works letters, sheets, databases | 1987 to 2009 ([page](https://en.wikipedia.org/wiki/Microsoft_Works)) | No | Yes ([libwps](https://sourceforge.net/p/libwps/wiki/Home/)). Tested, two letters | LibreOffice | |
| MacPaint | 1984 to 1998 ([page](https://en.wikipedia.org/wiki/MacPaint)) | No | Yes. Tested | LibreOffice | |
| Mac PICT pictures | From the first Macintosh, 1984 ([page](https://en.wikipedia.org/wiki/PICT)) | No | Yes. Tested | LibreOffice | |
| CorelDRAW `.cdr` | 1989, still sold ([page](https://en.wikipedia.org/wiki/CorelDRAW)) | No | Yes, listed as `draw_CorelDraw_Document`. Not tested | LibreOffice | |
| Phone voice notes `.amr` | Standard since 1999 ([page](https://en.wikipedia.org/wiki/Adaptive_Multi-Rate_audio_codec)) | **Yes** | No | `ffmpeg`, LGPL and GPL | |
| QuickTime with Sorenson video | From 1998 ([page](https://en.wikipedia.org/wiki/Sorenson_codec)) | **Yes**, `.mov` is listed. This old codec not tried | No | `ffmpeg` | |
| WordStar | 1978 to 1999 ([page](https://en.wikipedia.org/wiki/WordStar)) | No for `.ws`. `.doc` is listed, see below | No. Tested: every word loses its last letter | [wshtml](https://github.com/freedosproject/wshtml), MIT | **Yes** |
| The Print Shop clip art | From 1984 ([page](https://en.wikipedia.org/wiki/The_Print_Shop)) | No | No. Tested: 3 refused, 1 a page of junk | [deark](https://github.com/jsummers/deark), MIT style | **Yes** |
| Outlook Express mail | 1996, replaced in Windows Vista ([page](https://en.wikipedia.org/wiki/Outlook_Express)) | No | No. Tested | `undbx`, GPL 3 | **Yes** |
| RealAudio and RealVideo `.rm` | 1995 and 1997 ([audio](https://en.wikipedia.org/wiki/RealAudio), [video](https://en.wikipedia.org/wiki/RealVideo)) | No for `.rm`. `.ra` is listed, so do not use `.ra` | No. Tested | `ffmpeg` | **Yes** |
| Flash `.swf` | 1996 to 2020 ([page](https://en.wikipedia.org/wiki/Adobe_Flash_Player)) | Listed, but the page adds: "You cannot preview flash videos in Box. You must download and view them on your desktop." | No. Tested: junk, a refusal or no file | [swftools](https://github.com/swftools/swftools), GPL 2 | **Yes, once checked in Box** |
| Microsoft Reader `.lit` | 2000 to 2012 ([page](https://en.wikipedia.org/wiki/Microsoft_Reader)) | No | No. Tested | `convlit`, GPL 2 | **Yes** |
| Access 95 and 97 | The 1995 and 1997 versions. "Starting with Access 2013, it's no longer possible to directly convert an Access 97 database" ([Microsoft](https://support.microsoft.com/en-gb/access/convert-a-database-to-the-accdb-file-format)) | No | No. Tested | `mdbtools`, GPL 2 and LGPL 2 | **Yes** |
| MIDI | From 1983 ([page](https://en.wikipedia.org/wiki/MIDI)) | No | No. Tested | `fluidsynth`, LGPL 2.1 | **Yes** |
| StuffIt | 1987 to 2019 ([page](https://en.wikipedia.org/wiki/StuffIt)) | No | No. Tested: `.sit` refused, `.hqx` shown as code | `unar`, LGPL 2.1 | **Yes** |
| AppleWorks for the Apple II | From 1984 ([page](https://en.wikipedia.org/wiki/AppleWorks)) | No | No. Tested | [CiderPress II](https://github.com/fadden/CiderPress2), Apache 2.0 | **Yes** |

Not used: Windows Address Book `.wab`. A tool exists ([libwab](https://github.com/pboettch/libwab)), but no public sample with contacts in it was found.

## Commands

"New Sprites run on a fresh install of Ubuntu 26.04" (https://docs.fly.io/sprites/sprites-1/sprite-maintenance.md, a page about the first kind of Sprite, so check `/etc/os-release` on yours). So every test but one ran in a clean, minimal Ubuntu 26.04 inside the Colab machine. Each format got its own fresh copy. Paths below are from the project folder. Run `apt-get update` first.

**RealMedia**
```
apt-get install -y ffmpeg
ffmpeg -i samples/realmedia/a11v.1092200.rm -c:v libx264 -pix_fmt yuv420p -c:a aac out.mp4
```
ffmpeg prints warnings about bad packets on these files and still gives the whole clip.

**WordStar**
```
apt-get install -y git gcc libc6-dev ca-certificates weasyprint
git clone --depth 1 https://github.com/freedosproject/wshtml
gcc -std=c17 -o wsh wshtml/wshtml.c        # without -std=c17 it fails
(echo '<meta charset=utf-8><style>@page{margin:15mm}pre{font:10pt monospace;white-space:pre}</style><pre>'
 ./wsh samples/wordstar/NAMEADD.DOC | sed -e 's|<span>[^<]*</span>||g' -e 's|<br>|\n|g' -e '1,/<body>/d' -e 's|</body></html>||') > w.html
weasyprint w.html NAMEADD.pdf
```
The `sed` removes the pink control marks that wshtml shows on purpose.

**Flash**
```
apt-get install -y git gcc g++ make libc6-dev ca-certificates libjpeg-dev libfreetype-dev libgif-dev zlib1g-dev ffmpeg
git clone --depth 1 https://github.com/swftools/swftools && cd swftools
CFLAGS="-std=gnu17 -fgnu89-inline -Wno-error=incompatible-pointer-types -Wno-error=int-conversion -Wno-error=implicit-function-declaration" ./configure
make -C lib && make -C src swfrender swfdump
src/swfdump -f in.swf      # number of frames;  -r gives frames per second;  -a shows stop commands
src/swfrender in.swf -p 1 -o 00001.png     # once per frame
ffmpeg -framerate RATE -i %05d.png -filter_complex "color=white:s=WxH:r=RATE[bg];[bg][0]overlay=shortest=1,pad=ceil(iw/2)*2:ceil(ih/2)*2,fps=24" -c:v libx264 -pix_fmt yuv420p out.mp4
```
Of 79 government Flash files rendered while looking for samples, many came out wrong (masks drawn as red blocks, missing pictures) and a few crashed it. Games and menus will not work. Ruffle draws Flash better but has to be built with Rust and was not tried.

**Print Shop**
```
apt-get install -y git gcc make libc6-dev ca-certificates
git clone --depth 1 https://github.com/jsummers/deark && make -C deark
deark/deark -m printshop_gs -o barns samples/print-shop/BARNS       # colour, 1716 bytes
deark/deark -m printshop -o sun samples/print-shop/PS.MR.SUN        # black and white
```

**Outlook Express**
```
apt-get install -y undbx weasyprint python3
undbx samples/outlook-express/Inbox.dbx out            # 0 messages
undbx --recover samples/outlook-express/Inbox.dbx out  # 1 deleted message
```
It writes `.eml`, which Box lists as supported. For the PDF, a few lines of Python's `email` module took the HTML part and weasyprint printed it. The recovered mail has a few damaged letters.

**Microsoft Reader**
```
apt-get install -y convlit weasyprint
clit samples/ms-reader/lorem-ipsum.lit out/ && weasyprint out/index.html out.pdf
```

**Access**
```
apt-get install -y mdbtools weasyprint python3
mdb-ver FILE; mdb-tables -1 FILE; mdb-export FILE TABLE > TABLE.csv
```
Box previews CSV. For the PDF, each table was written as an HTML table and printed with weasyprint.

**MIDI**
```
apt-get install -y --no-install-recommends fluidsynth ffmpeg
fluidsynth -ni -F out.wav samples/midi/Jingle_Bells.mid && ffmpeg -i out.wav out.mp3
```
A small sound set comes with fluidsynth, so the expected "no sound" failure does not happen. `fluid-soundfont-gm` (19.1 s more, with a new conversion) sounds fuller; pass `/usr/share/sounds/sf2/FluidR3_GM.sf2` before the file name.

**StuffIt**
```
apt-get install -y unar
unar -o out samples/stuffit/nih-image163_ppc.hqx
```

**AppleWorks for the Apple II**
```
curl -LO https://github.com/fadden/CiderPress2/releases/download/v1.2.0/cp2_1.2.0_linux-x64_sc.zip
unzip cp2_1.2.0_linux-x64_sc.zip -d cp2 && chmod +x cp2/cp2
cp2/cp2 cdi p.po 140K prodos
cp2/cp2 add --strip-paths p.po 'samples/appleworks-apple2/PRESIDENTS#19C07F'
cp2/cp2 export p.po best        # CSV for a database, RTF for a letter
```
This is the one that ran on Colab's own Ubuntu 24.04. In the 26.04 copy it could not start (`Failed to create CoreCLR`), most likely because that copy had no `/proc`. A Sprite is a full machine, but try it there before promising it.

## What Box may do that its list does not say

- Four WordStar samples end in `.DOC`, which Box lists. Box will probably try them as Word files. Use `SAMPLE.WS`, or check what Box shows first.
- Flash: the two sentences on Box's own page disagree. Check it in a real account.
- "Video preview is available only to Business level Box accounts, and above." On a free account the finished MP4 may not play in Box either. This matters for the RealMedia and Flash demos. PDF, PNG and MP3 have no such note.

## Why it matters: the number

"The National Archives, which holds 900 years of written material, has more than 580 terabytes of data - the equivalent of 580,000 encyclopaedias - in older file formats that are no longer commercially available."
BBC News, 3 July 2007: http://news.bbc.co.uk/2/hi/technology/6265976.stm

It is the UK National Archives, it is from 2007, and it is about one archive, not families. No survey was found that counts families with files they cannot open, so do not claim one. The Digital Preservation Coalition says, without a number, that "personal and community memories, such as family records and digital archives of community groups are also at risk of loss" (2025, https://www.dpconline.org/news/dpc-launches-new-version-bit-list).

## Not checked

- Anything in a real Box account or on a real Sprite.
- How the MP3 files sound.
- Password locked `.lit` books, large mailboxes, Access forms and reports.
- The `.lit` samples hold placeholder text only, and the two true Access 95 and 97 files hold one word each. A real old book and a real family database would show better.
