# Proof it runs live

Newest last. Each entry is a real run of the sponsor's tech in this project.
- `hack prove -- <command>` runs the command with .env.local loaded and records what it printed.
- `hack prove --saw "what you saw"` records a run only a person can do: a camera on your face, a phone, a device.

---

# Tests on Ubuntu 26.04 (not on a Sprite, not with Box)

Everything below ran in a clean Ubuntu 26.04.1 on a throwaway Google Colab machine with 2 CPUs. The model loop ran on a laptop and sent only commands to that machine, so the machine that opened the files never held a key. Nothing here is a run on Fly.io Sprites or Box.

## The pass mark, written before the full run

Written 2026-12-26, before any of these 20 files was given to the agent.

- **The files:** for each of the 10 kinds in `samples/`, the first two files in alphabetical order (`sort -f`). A rule, so nobody picked the easy ones. Development used other files from the same folders: XMAIL.DOC, QSO.DOC, SAMPLE.WS, MERCURY, Hurricane_Rita_LCH.swf, BongoBoa1950_64kb.rm, reviews.mdb.
- **What the agent is told:** nothing about formats or tools. It gets the file, a computer and the web. Each kind starts on a fresh Ubuntu with no lessons. The second file of a kind runs on the same computer after the first.
- **Pass:** at least **16 of 20** rescued, and **zero** false "rescued".
- **Rescued** means the agent said so and a person who looks at the copy agrees with the last column below. **False "rescued"** means the agent said so and the copy does not show that.
- **One run.** Reported as it comes, including every honest "I could not open this". Limits per file: $0.75, 40 rounds, 20 minutes. At most $5 for the run.

| Kind | First file | Second file | What the copy must show |
|---|---|---|---|
| Access | acc95.mdb | acc97.mdb | the one table, with the one word in it |
| AppleWorks, Apple II | APPLEWORKS.TEST#1AEE7B | PRESIDENTS#19C07F | the page of text; the list of US presidents |
| Flash | corefield.swf | elasticrebound.swf | the moving map of the field at the Earth's core; the moving fault |
| MIDI | Jingle_Bells.mid | Stille_Nacht_heilige_Nacht.mid | sound of the right length that is not silent |
| Microsoft Reader | Lorem Ipsum - Andrew Jackson.lit | lorem-ipsum.lit | the placeholder text, whole |
| Outlook Express | Deleted_Items.dbx | Inbox.dbx | the one mail; the one deleted mail from August 2004 that a first try misses |
| Print Shop | BARNS | BAT | red barns, in colour; a bat and the moon |
| RealMedia | a11a1024342ob.rm | a11v.1092200.rm | speech from the landing; the ladder and the moonwalk, moving, with sound |
| StuffIt, BinHex | nih-image163_ppc.hqx | simple_15.sit | what the archive holds, and any documents in it readable; the three small files |
| WordStar | EXAMPLE.DOC | NAMEADD.DOC | Sonnet 29 with every letter; the manual with the Christmas card list |

After writing this and before the run, one change: development showed the word check refusing a good table, 297 CD reviews full of foreign titles. It now asks whether the unknown words are one letter away from real words, which is what damage looks like. No file of the 20 had been run.
