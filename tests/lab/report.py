"""Turns a run's results into the table for docs/PROOF.md. Every number comes from the traces.
  python tests/lab/report.py runs/full"""
import json, os, sys


def steps(run, r):
    return [json.loads(l) for l in open(os.path.join(run, r["kind"], "memory", f"trace-{r['job']}.jsonl"))]


run = sys.argv[1]
rows = [json.loads(l) for l in open(os.path.join(run, "results.jsonl"))]
rows.sort(key=lambda r: (r["kind"], r["sample"].lower()))
print("| File | Outcome | Seconds | of which save points | Rounds with the model | Installs | Copies refused | Cost |\n|---|---|---|---|---|---|---|---|")
for r in rows:
    s = steps(run, r)
    n = lambda k, **w: sum(x["kind"] == k and all(x.get(a) == b for a, b in w.items()) for x in s)
    print(f"| {r['sample']} | {r['outcome']}{' (used the lesson)' if n('lesson') and n('command') == 0 else ''} | {r['seconds']:.0f} | {sum(x['seconds'] for x in s if x['kind'] in ('save_point', 'restored')):.0f} "
          f"| {n('model')} | {n('command', purpose='install')} | {n('refused_copy')} | ${r['dollars']:.3f} |")
print(f"\nRescued {sum(r['outcome'] == 'rescued' for r in rows)} of {len(rows)}. Model cost ${sum(r['dollars'] for r in rows):.2f}.\n\n| Kind | First file | Second file |\n|---|---|---|")
for k in dict.fromkeys(r["kind"] for r in rows):
    a, b = [r for r in rows if r["kind"] == k][:2] if sum(r["kind"] == k for r in rows) > 1 else ([r for r in rows if r["kind"] == k] + [None])
    f = lambda r: "not run" if not r else f"{r['seconds']:.0f} s, {r['outcome'].replace('_', ' ')}"
    print(f"| {k} | {f(a)} | {f(b)} |")
