#!/bin/sh
# Every number the entry quotes, counted again from the recorded runs in runs/. Needs only python3 and git.
#   sh scripts/facts.sh
# The last line is JSON, and is also written to docs/facts.json.
cd "$(dirname "$0")/.."
commits=$(git rev-list --count HEAD 2>/dev/null || echo 0)
first=$(git log --reverse --format=%cI 2>/dev/null | head -1)
last=$(git log -1 --format=%cI 2>/dev/null)
tracked=$(git ls-files 2>/dev/null | wc -l | tr -d ' ')
loc=$(git ls-files 2>/dev/null | grep -Ev '(lock|\.json|\.jsonl|\.md|\.svg|\.png|\.jpg|\.mp4|\.pdf|\.txt)$' | grep -Ev '^(samples|runs)/' | tr '\n' '\0' | xargs -0 cat 2>/dev/null | wc -l | tr -d ' ')
out=$(mktemp) || exit 1
trap 'rm -f "$out"' EXIT
COMMITS="$commits" FIRST="$first" LAST="$last" TRACKED="$tracked" LOC="$loc" python3 - > "$out" <<'PY'
import glob, json, os


def lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


# After: the full run of December 26, on a test machine. One folder for each kind, two files in each.
after, kinds = [], []
for memory in sorted(glob.glob("runs/full/*/memory")):
    jobs = lines(f"{memory}/jobs.jsonl")
    started = [r["job"] for r in jobs if r["event"] == "start"]
    ended = {r["job"]: r for r in jobs if r["event"] == "end"}
    pair = [ended[j] for j in started if j in ended]
    after += pair
    row = {"kind": memory.split("/")[2], "first": pair[0]["seconds"], "second": pair[1]["seconds"] if len(pair) > 1 else None, "kept_recipe": False}
    if len(pair) > 1 and pair[1]["outcome"] == "rescued":
        steps = {s["kind"] for s in lines(f"{memory}/trace-{pair[1]['job']}.jsonl")}
        row["kept_recipe"] = "lesson" in steps and "command" not in steps   # it ran the kept recipe and no other command
    kinds.append(row)

# Before: a stock LibreOffice on the same files (tests/lab/baseline.py), judged as the agent's copies are:
# first agent/check.py, then for a copy that passed, the fresh look by Claude. Opened means both said yes.
before = lines("runs/baseline/results.jsonl")
assert sorted(r["name"] for r in before) == sorted(r["name"] for r in after), "the before and the after are not the same files"
made = sum(bool(r["made"]) for r in before)
passed = sum(r["check"]["ok"] is True for r in before)
looked = sum(bool(r["look"]) for r in before)
opened = sum(r["opened"] for r in before)


def why(r):
    if r["check"]["problems"]:
        return "; ".join(r["check"]["problems"])
    return f"the look says {r['look']['verdict']}: {r['look']['what_i_see']}" if r["look"] else "the checker found nothing wrong, and nobody looked"

# The Sprite: two runs of December 31, 2026, each starting with the same two WordStar files.
# runs/sprite1 read them from a plain folder on the Sprite. runs/box1 read them from Box; its log is the agent's
# own, copied out of the Box log folder by scripts/boxlog.sh.
def ends(path):
    return [r for r in lines(path) if r["event"] == "end"]


def kept(memory, job):
    steps = {s["kind"] for s in lines(f"{memory}/trace-{job}.jsonl")}
    return "lesson" in steps and "command" not in steps


def save_points(memory):
    """The numbers of the Sprite checkpoints the agent took in a run. They only go up while the same disk lives on."""
    return sorted(int(s["id"].rsplit(":v", 1)[1]) for t in glob.glob(f"{memory}/trace-*.jsonl") for s in lines(t) if s["kind"] == "save_point")


sprite = ends("runs/sprite1/try/memory/jobs.jsonl")
box = ends("runs/box1/memory/jobs.jsonl")
tested = {r["name"] for r in after}
# The development runs are not in git. docs/PROOF.md names their files, in a line written before the test.
import re
listed = next(l for l in open("docs/PROOF.md", encoding="utf-8") if "Development used other files" in l)
developed = set(re.findall(r"[\w.-]+\.\w+|\b[A-Z]{4,}\b", listed.split("Development used other files", 1)[1]))
sprite_pairs = []
for where, memory, rows in (("a folder on the Sprite", "runs/sprite1/try/memory", sprite), ("Box", "runs/box1/memory", box)):
    a, b = rows[0], rows[1]
    sprite_pairs.append({"from": where, "first": a["name"], "first_seconds": a["seconds"], "second": b["name"], "second_seconds": b["seconds"],
                         "second_ran_kept_recipe": kept(memory, b["job"]), "save_points": save_points(memory),
                         "second_used_in_development": b["name"] in developed, "first_in_the_20": a["name"] in tested})
folder_end = max(r["at"] for r in lines("runs/sprite1/try/memory/jobs.jsonl") if r["event"] == "start") + sprite[-1]["seconds"]
box_start = min(r["at"] for r in lines("runs/box1/memory/jobs.jsonl") if r["event"] == "start")
minutes_between = round((box_start - folder_end) / 60)
same_files = len({(p["first"], p["second"]) for p in sprite_pairs}) == 1

rescued = sum(r["outcome"] == "rescued" for r in after)
pairs = [k for k in kinds if k["kept_recipe"]]
print(f"The files: {len(after)}, two of each of {len(kinds)} kinds, picked by rule before the run (docs/PROOF.md).")
print(f"Before: {before[0]['tool']} on {before[0]['where']}, as installed, made a PDF from {made} of {len(before)}. The plain checker passed {passed}. "
      f"The fresh look saw {looked} of those and called {opened} readable. Opened: {opened} of {len(before)}.")
for r in before:
    print(f"  {'opened' if r['opened'] else 'no    '}  {r['sample']}: {why(r)[:150]}")
print(f"After: the agent opened {rescued} of {len(after)} on a test machine (Ubuntu, not the Sprite) and said it could not open {len(after) - rescued}.")
print(f"Second files that ran from the kept recipe alone: {len(pairs)} of {len(kinds)} kinds.")
for k in kinds:
    print(f"  {k['kind']}: {k['first']} s, then {k['second']} s{' (kept recipe)' if k['kept_recipe'] else ''}")
print(f"On the Sprite, {len(sprite_pairs)} pairs, {'the same two files both times' if same_files else 'not the same files'}:")
for p in sprite_pairs:
    print(f"  from {p['from']}: {p['first']} {p['first_seconds']} s, then {p['second']} {p['second_seconds']} s{' (kept recipe)' if p['second_ran_kept_recipe'] else ''}. "
          f"Save points v{p['save_points'][0]} to v{p['save_points'][-1]}.")
late = sprite_pairs[1]
print(f"  The limits: this is one kind, WordStar, not {len(sprite_pairs)} separate tests. "
      f"{late['second']} {'is' if late['second_used_in_development'] else 'is not'} on the list of files used in development and {'is' if late['second'] in tested else 'is not'} one of the 20 (docs/PROOF.md). "
      f"The Box run began {minutes_between} minutes after the folder run ended, on the same Sprite with the same disk (the save point numbers carry on), "
      f"so its first time is not a clean first time: tools and package files from the folder run were still there. Its own notes were new, so it still had to work the kind out.")
print(f"  Files on the Sprite from the folder: {len(sprite)}, {sum(r['outcome'] == 'rescued' for r in sprite)} opened. From Box: {len(box)}, {sum(r['outcome'] == 'rescued' for r in box)} opened, the same two WordStar files again.")
# From Box with nobody starting the agent (docs/PROOF.md, "The timer"). The seconds are from the last start of a job to its end.
import calendar, datetime, time
timer_files, memory = [], "runs/timer1/memory"
rows = lines(f"{memory}/jobs.jsonl")
for e in (r for r in rows if r["event"] == "end"):
    s = [r for r in rows if r["event"] == "start" and r["job"] == e["job"]]
    if s[0].get("by") != "timer":
        continue
    over = calendar.timegm(time.strptime([t for t in lines(f"{memory}/trace-{e['job']}.jsonl") if t["kind"] == "end"][-1]["at"], "%Y-%m-%dT%H:%M:%SZ"))
    timer_files.append({"file": e["name"], "outcome": e["outcome"], "copies": e["copies"], "starts": len(s), "seconds": e["seconds"] if len(s) == 1 else round(over - s[-1]["at"]),
                        "waited": round(s[0]["at"] - datetime.datetime.fromisoformat(s[0]["in_box_at"]).timestamp()), "kept_recipe": kept(memory, e["job"])})
print(f"From Box, started by the timer and nobody else: {len(timer_files)} files, {sum(t['outcome'] == 'rescued' for t in timer_files)} opened (python3 checks/timer.py counts the test itself).")
for t in timer_files:
    print(f"  {t['file']}: started {t['waited']} s after Box had it, {t['seconds']} s{' (kept recipe)' if t['kept_recipe'] else ''}{'' if t['starts'] == 1 else ', on start number ' + str(t['starts'])}")
# Box's own preview of the same 20 files and of the agent's copies, opened one by one by a person (docs/PROOF.md, "The 20 test files in Box's preview").
seen = lines("runs/box-preview/results.jsonl")
assert sorted(r["file"] for r in seen if r["which"] == "old") == sorted(r["name"] for r in after) and sorted(r["file"] for r in seen if r["which"] == "copy") == sorted(c for r in after for c in r["copies"]), "not the same files"
box_old, box_copies = [r["shown"] for r in seen if r["which"] == "old"], [r["shown"] for r in seen if r["which"] == "copy"]
print(f"Box's own preview: it showed {sum(box_old)} of the {len(box_old)} old files and {sum(box_copies)} of the agent's {len(box_copies)} copies.")
print(json.dumps({
    "box_showed_old": sum(box_old), "box_showed_copies": sum(box_copies), "box_copies": len(box_copies), "timer_files": timer_files,
    "files": len(after), "kinds": len(kinds),
    "opened_before_libreoffice": opened, "libreoffice_made_a_pdf": made, "libreoffice_passed_checker": passed, "libreoffice_looked_at": looked, "before_tool": before[0]["tool"], "before_where": before[0]["where"],
    "opened_after": rescued, "lesson_pairs": len(pairs),
    "lesson_first_seconds": [min(k["first"] for k in pairs), max(k["first"] for k in pairs)] if pairs else [],
    "lesson_second_seconds": [min(k["second"] for k in pairs), max(k["second"] for k in pairs)] if pairs else [],
    "sprite_first_seconds": sprite[0]["seconds"], "sprite_second_seconds": sprite[1]["seconds"],
    "sprite_files": len(sprite), "sprite_opened": sum(r["outcome"] == "rescued" for r in sprite),
    "box_first_seconds": box[0]["seconds"], "box_second_seconds": box[1]["seconds"], "box_files": len(box), "box_opened": sum(r["outcome"] == "rescued" for r in box),
    "sprite_pairs": sprite_pairs, "sprite_pairs_same_files": same_files, "minutes_from_folder_run_to_box_run": minutes_between,
    "commits": int(os.environ["COMMITS"]), "first_commit": os.environ["FIRST"], "last_commit": os.environ["LAST"],
    "tracked_files": int(os.environ["TRACKED"]), "lines_of_code": int(os.environ["LOC"]),
}))
PY
[ $? -eq 0 ] || { cat "$out"; echo "facts.sh stopped before the end, so docs/facts.json was left as it was" >&2; exit 1; }
cat "$out"
cp "$out" docs/facts.json
