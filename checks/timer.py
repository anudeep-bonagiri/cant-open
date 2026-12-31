"""timer: files dropped in Box were opened with nobody starting the agent. Counted from runs/timer1, against the pass
mark in docs/PROOF.md ("The timer"), which was committed before the run.

  python3 checks/timer.py [FOLDER]

  asleep.jsonl          Fly's status for the Sprite just before each upload, asked from the laptop
  box.json              the Box folder's own list: name, id, created_at
  fly.json              Fly's own record of the automation
  memory/jobs.jsonl     the agent's job log, kept in Box
  memory/looks.jsonl    one line for each look at the folder: when, and what started it
"""
import datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["a11v.1092530.rm", "We_Wish_You_A_Merry_Christmas.mid", "XMAIL.DOC"]
ASLEEP, SOON, READABLE, LOOKS, GAP = {"suspended", "warm", "cold"}, 120, 2, 60, 180


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def count(folder):
    lines = lambda name: [json.loads(l) for l in open(os.path.join(folder, name), encoding="utf-8") if l.strip()]
    box = {f["name"]: f for f in json.load(open(os.path.join(folder, "box.json"), encoding="utf-8"))}
    asleep = {r["file"]: r for r in lines("asleep.jsonl")}
    jobs, looks = lines("memory/jobs.jsonl"), sorted(lines("memory/looks.jsonl"), key=lambda r: r["at"])
    up = {n: when(box[n]["created_at"]) for n in FILES if n in box}
    ids = {box[n]["id"]: n for n in up}
    starts = {n: [r for r in jobs if r["event"] == "start" and ids.get(r["file"]) == n] for n in FILES}
    ends = {n: [r for r in jobs if r["event"] == "end" and ids.get(r["file"]) == n] for n in FILES}
    waits = {n: round(starts[n][0]["at"] - up[n], 1) for n in up if starts[n]}
    done = max((s[0]["at"] + e[-1]["seconds"] for s, e in zip(starts.values(), ends.values()) if s and e), default=0)
    during = [l for l in looks if up and min(up.values()) <= l["at"] <= done]
    after = [l for l in looks if l["at"] > done][:LOOKS]
    chain = [done] + [l["at"] for l in after]      # while a file is being opened there is no look, so only the time afterwards counts
    gap = round(max((b - a for a, b in zip(chain, chain[1:])), default=10 ** 6))
    slept = [n for n in up if n in asleep and asleep[n]["status"] in ASLEEP and 0 <= up[n] - asleep[n]["at"] <= 60]
    alone = [n for n in FILES if starts[n] and starts[n][0].get("by") == "timer"]
    notes = [n for n in FILES if n + " - note.txt" in box]
    good = [n for n in FILES if ends[n] and ends[n][-1]["outcome"] == "rescued" and ends[n][-1]["copies"] and all(c in box for c in ends[n][-1]["copies"])]
    twice = [n for n in FILES if len(starts[n]) != 1 or len(ends[n]) != 1]
    n = len(FILES)
    yield "asleep", len(slept) == n, f"{len(slept)} of {n} files went in while Fly said the Sprite was asleep"
    yield "soon", len(waits) == n and all(0 <= w <= SOON for w in waits.values()), f"seconds from Box's upload time to the start: {waits}, at most {SOON}"
    yield "by itself", len(alone) == n and during and all(l["by"] == "timer" for l in during), \
        f"{len(alone)} of {n} jobs started by the timer; {sum(l['by'] == 'timer' for l in during)} of {len(during)} looks in that time were the timer's"
    yield "done", len(notes) == n and len(good) >= READABLE, f"{len(notes)} of {n} have a note beside them in Box, {len(good)} of {n} a readable copy (at least {READABLE})"
    yield "once", not twice and len(after) >= LOOKS and gap <= GAP, f"{len(after)} looks afterwards (at least {LOOKS}), started or ended other than once: {twice or 'none'}, longest gap {gap} s (at most {GAP})"


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "runs", "timer1")
    try:
        rows = list(count(folder))
    except FileNotFoundError as e:
        sys.exit(f"FAIL timer: no recorded run: {e.filename} is missing")
    for name, ok, saw in rows:
        print(f"{'ok  ' if ok else 'NO  '}{name}: {saw}")
    failed = [name for name, ok, _ in rows if not ok]
    print("FAIL timer: " + ", ".join(failed) if failed else "PASS timer: 5 of 5")
    sys.exit(bool(failed))
