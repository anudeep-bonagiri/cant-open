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
COMMITS="$commits" FIRST="$first" LAST="$last" TRACKED="$tracked" LOC="$loc" python3 - <<'PY' | tee docs/facts.json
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

# The Sprite: the first two files of the run of December 31, both WordStar.
sprite = [r for r in lines("runs/sprite1/try/memory/jobs.jsonl") if r["event"] == "end"]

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
print(f"On the Sprite, one pair: {sprite[0]['name']} {sprite[0]['seconds']} s, then {sprite[1]['name']} {sprite[1]['seconds']} s. {len(sprite)} files in all, {sum(r['outcome'] == 'rescued' for r in sprite)} opened.")
print(json.dumps({
    "files": len(after), "kinds": len(kinds),
    "opened_before_libreoffice": opened, "libreoffice_made_a_pdf": made, "libreoffice_passed_checker": passed, "libreoffice_looked_at": looked, "before_tool": before[0]["tool"], "before_where": before[0]["where"],
    "opened_after": rescued, "lesson_pairs": len(pairs),
    "lesson_first_seconds": [min(k["first"] for k in pairs), max(k["first"] for k in pairs)] if pairs else [],
    "lesson_second_seconds": [min(k["second"] for k in pairs), max(k["second"] for k in pairs)] if pairs else [],
    "sprite_first_seconds": sprite[0]["seconds"], "sprite_second_seconds": sprite[1]["seconds"],
    "sprite_files": len(sprite), "sprite_opened": sum(r["outcome"] == "rescued" for r in sprite),
    "commits": int(os.environ["COMMITS"]), "first_commit": os.environ["FIRST"], "last_commit": os.environ["LAST"],
    "tracked_files": int(os.environ["TRACKED"]), "lines_of_code": int(os.environ["LOC"]),
}))
PY
