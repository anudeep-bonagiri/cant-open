"""numbers: every number the entry claims is printed by one command and counted again here from the recorded runs.

  python3 checks/numbers.py

The command is `sh scripts/facts.sh`. Its last line is JSON. This check counts the same things its own way from
runs/ and compares. The 20 files are the ones picked by rule in docs/PROOF.md before the run, none used in development.
"""
import glob, json, os, re, subprocess, sys

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def no(expected, saw):
    print(f"FAIL numbers: expected {expected}; saw {' '.join(str(saw).split())[:260]}")
    sys.exit(1)


def lines(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


# Counted here, from what the runs wrote down.
ends, pairs = [], 0
for memory in sorted(glob.glob("runs/full/*/memory")):
    jobs = lines(os.path.join(memory, "jobs.jsonl"))
    order = [r["job"] for r in jobs if r["event"] == "start"]
    done = sorted((r for r in jobs if r["event"] == "end"), key=lambda r: order.index(r["job"]))
    ends += done
    if len(done) > 1 and done[1]["outcome"] == "rescued":
        kinds = [s["kind"] for s in lines(os.path.join(memory, f"trace-{done[1]['job']}.jsonl"))]
        pairs += "lesson" in kinds and "command" not in kinds
files, after = len(ends), sum(r["outcome"] == "rescued" for r in ends)
sprite = [r for r in lines("runs/sprite1/try/memory/jobs.jsonl") if r["event"] == "end"]
sprite_first, sprite_second = sprite[0]["seconds"], sprite[1]["seconds"]

# The simpler way, for the before: a stock LibreOffice on the same 20 files, judged by the same plain checker.
base = "runs/baseline/results.jsonl"
if not os.path.exists(base):
    no(f"{base}, one line for each of the {files} files: what a stock LibreOffice made of it and what agent/check.py said", "no such file")
rows = lines(base)
names = sorted(r["name"] for r in ends)
if sorted(r.get("name", "") for r in rows) != names:
    no(f"the same {files} files in {base} as in runs/full", f"{len(rows)} lines, differing in {sorted(set(names) ^ {r.get('name', '') for r in rows})[:4]}")
for r in rows:
    if not re.search(r"LibreOffice \d+\.\d+", str(r.get("tool"))) or not isinstance(r.get("opened"), bool) or not isinstance(r.get("check"), dict) or not r.get("where"):
        no('each line to hold "tool": "LibreOffice <version>", "opened": true or false, "check": the checker\'s answer, "where": the machine', r)
    if r["opened"] and r["check"].get("ok") is not True:
        no("a file counted as opened only when the checker passed its copy", r)
before = sum(r["opened"] for r in rows)

run = subprocess.run(["sh", "scripts/facts.sh"], capture_output=True, text=True, timeout=60)
try:
    facts = json.loads(run.stdout.strip().splitlines()[-1])
except (ValueError, IndexError):
    no("`sh scripts/facts.sh` to print JSON on its last line", f"exit {run.returncode}: {(run.stdout + run.stderr)[-200:]}")
want = {"files": files, "opened_before_libreoffice": before, "opened_after": after, "lesson_pairs": pairs,
        "sprite_first_seconds": sprite_first, "sprite_second_seconds": sprite_second}
wrong = {k: facts.get(k, "missing") for k, v in want.items() if facts.get(k) != v}
if wrong:
    no(f"`sh scripts/facts.sh` to print {json.dumps({k: want[k] for k in wrong})}", json.dumps(wrong))

readme = open("README.md", encoding="utf-8").read()
for claim in (f"{before} of {files}", f"{after} of {files}", f"{sprite_first} s", f"{sprite_second} s"):
    if claim not in readme:
        no(f'the README to say "{claim}"', "it does not")
print(f"PASS numbers: {files} files picked by rule: a stock LibreOffice opened {before}, the agent {after}; {pairs} second files of a kind ran from the kept recipe; "
      f"on the Sprite {sprite_first} s then {sprite_second} s (one pair); facts.sh and the README say the same")
