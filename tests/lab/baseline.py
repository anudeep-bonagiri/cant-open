"""The before: what a stock LibreOffice makes of the same 20 files, judged the way the agent's copies are.

  uv run python tests/lab/baseline.py /path/to/soffice

For each file of the full run (runs/full/results.jsonl) it asks LibreOffice for a PDF, the way a person would
who has nothing else: no filter is named, the profile is new and empty, no extension is added. What comes out
is judged the way the agent's own copies are judged (agent/worker.py, _try_recipe):

1. agent/check.py, plain code. It refuses a copy with no pages, blank pages, control codes or words with letters lost.
   It cannot tell a page of real words it does not know from a page of bytes shown as letters, and says "cannot_tell".
2. So a copy that passed gets the same fresh look the agent's copies get (agent/model.py, Claude.look): one Claude
   call that sees the pictures, is not told what the file should be, and answers readable, damaged or unsure.
   This needs ANTHROPIC_API_KEY in .env.local, about one cent a copy. --checker-only leaves this step out.

A file counts as opened only when a PDF came out, the checker found nothing wrong and the look said readable.
Writes runs/baseline/results.jsonl, with the PDFs under 2 MB and the checker's pictures beside it.
"""
import json, os, platform, shutil, subprocess, sys, tempfile, time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, os.path.join(ROOT, "agent"))
sys.path.insert(0, ROOT)
import check  # noqa: E402

LIMIT = 180     # seconds for one file
KEEP = 2 << 20  # a larger PDF is measured and not kept


def eyes(out):
    """The agent's second judge, with its own small spending cap for this run."""
    from agent.memory import LocalFolderMemory
    from agent.model import Budget, Claude
    if not os.environ.get("ANTHROPIC_API_KEY"):
        for l in open(".env.local"):
            if l.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = l.split("=", 1)[1].strip().strip("\"'")
    return Claude(Budget(LocalFolderMemory(out), per_file=0.25, per_day=2.0))


def main(soffice, look=True):
    os.chdir(ROOT)
    out = "runs/baseline"
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(f"{out}/copies")
    os.makedirs(f"{out}/previews")
    version = subprocess.run([soffice, "--version"], capture_output=True, text=True, timeout=60).stdout.split()
    tool = f"LibreOffice {version[1]}"
    where = f"{platform.system()} {platform.mac_ver()[0] or platform.release()} {platform.machine()}".replace("Darwin", "macOS")
    samples = [json.loads(l)["sample"] for l in open("runs/full/results.jsonl") if l.strip()]
    model, rows = eyes(out) if look else None, []
    for n, sample in enumerate(sorted(samples, key=str.lower)):
        name = os.path.basename(sample)
        with tempfile.TemporaryDirectory() as tmp:
            # A copy under a plain name in an empty folder, so the PDF's name is known.
            src = os.path.join(tmp, "in", name)
            os.makedirs(os.path.dirname(src))
            shutil.copy(os.path.join("samples", sample), src)
            cmd = [soffice, f"-env:UserInstallation=file://{tmp}/profile", "--headless", "--convert-to", "pdf", "--outdir", f"{tmp}/out", src]
            t = time.monotonic()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=LIMIT)
                code, said = p.returncode, (p.stdout + p.stderr).replace(tmp, "").strip()[-300:]
            except subprocess.TimeoutExpired:
                code, said = None, f"no answer in {LIMIT} seconds"
                subprocess.run(["pkill", "-f", f"{tmp}/profile"])
            secs = round(time.monotonic() - t, 1)
            made = sorted(os.listdir(f"{tmp}/out")) if os.path.isdir(f"{tmp}/out") else []
            row = {"name": name, "sample": sample, "tool": tool, "where": where, "command": "soffice --headless --convert-to pdf",
                   "seconds": secs, "exit": code, "said": said, "made": made, "kept": None, "look": None}
            if made:
                os.environ["TMPDIR"] = tmp
                c = check.check(os.path.join(tmp, "out", made[0]), f"{out}/previews", f"{n:02d}")
                c["path"] = made[0]
                c["text"] = c["text"][:400]
                if os.path.getsize(os.path.join(tmp, "out", made[0])) <= KEEP:
                    row["kept"] = f"copies/{n:02d}-{made[0]}"
                    shutil.copy(os.path.join(tmp, "out", made[0]), f"{out}/{row['kept']}")
            else:
                c = {"ok": False, "problems": ["LibreOffice made no file"], "facts": {}, "previews": [], "text": "", "words": None}
            row["check"], row["opened"] = c, bool(made) and c["ok"] is True
            if row["opened"] and model:
                seen, f = model.look(name, c, [open(p, "rb").read() for p in c["previews"]])
                row["look"] = {**seen, "model": f["model"], "dollars": f["dollars"]}
                row["opened"] = seen["verdict"] == "readable"
            rows.append(row)
            why = "; ".join(c["problems"]) or (row["look"] and f"the look says {row['look']['verdict']}: {row['look']['what_i_see']}") or str(c.get("facts"))
            print(f"{'opened' if row['opened'] else 'no    '}  {sample}  {secs} s  {why[:170]}", flush=True)
    with open(f"{out}/results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{tool} on {where}: made a PDF from {sum(bool(r['made']) for r in rows)} of {len(rows)}, the checker passed {sum(r['check']['ok'] for r in rows)}, "
          + (f"opened {sum(r['opened'] for r in rows)}. The looks cost ${sum(r['look']['dollars'] for r in rows if r['look']):.2f}" if look else "and nobody looked at them"))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--checker-only"]
    main(args[0] if args else shutil.which("soffice") or sys.exit("give the path to soffice"), look="--checker-only" not in sys.argv)
