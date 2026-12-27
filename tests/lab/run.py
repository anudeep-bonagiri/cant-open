"""Runs the agent on sample files: the model loop here, every command on a clean Ubuntu 26.04 on the lab machine.

  python tests/lab/run.py --out runs/NAME --session COLAB_SESSION KIND FILE [FILE ...] [-- KIND FILE ...]

Each KIND gets its own fresh Ubuntu, its own inbox and its own memory, so the first file of a kind always
starts from nothing, and the second one starts from what the first one left. The key stays on this computer.
"""
import argparse, json, os, shlex, shutil, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from agent.checkpoint import LocalFolderCheckpoint
from agent.inbox import LocalFolderInbox
from agent.machine import Machine
from agent.memory import LocalFolderMemory
from agent.model import Budget, Claude
from agent.worker import Limits, Worker


def load_key():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        for l in open(os.path.join(ROOT, ".env.local")):
            if l.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = l.split("=", 1)[1].strip().strip("\"'")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", required=True)
    a.add_argument("--session", required=True)
    a.add_argument("--cap", type=float, default=0.75)
    a.add_argument("--total", type=float, default=4.0, help="stop starting new files once this much is spent in this run")
    a.add_argument("groups", nargs=argparse.REMAINDER)
    a = a.parse_args()
    load_key()
    groups, cur = [], []
    for w in a.groups + ["--"]:
        if w == "--":
            groups += [cur] if cur else []
            cur = []
        else:
            cur.append(w)
    out, spent = os.path.join(ROOT, a.out), 0.0
    for kind, *files in groups:
        name = os.path.basename(a.out) + "-" + kind
        argv = shlex.split(subprocess.run(["sh", os.path.join(ROOT, "tests/lab/hands.sh"), a.session, name], capture_output=True, text=True, check=True).stdout)
        box, mem = os.path.join(out, kind, "inbox"), LocalFolderMemory(os.path.join(out, kind, "memory"))
        os.makedirs(box, exist_ok=True)
        m = Machine(argv)
        hello = m.connect()
        if "26.04" not in hello["os"]:
            raise SystemExit("not Ubuntu 26.04: " + str(hello))
        w = Worker(m, LocalFolderCheckpoint(m), LocalFolderInbox(box), mem, Claude(Budget(mem, a.cap, a.total)), Limits(),
                   say=lambda t: print(f"    {t}", flush=True))
        for f in files:                         # one at a time, as if dropped into the folder one after the other
            if spent >= a.total:
                print("stopped: the money for this run is used", flush=True)
                break
            shutil.copy(os.path.join(ROOT, "samples", f), box)
            print(f"{kind}: {f}", flush=True)
            for end in w.once():
                spent += end["dollars"]
                print(f"  -> {end['outcome']} in {end['seconds']} s, ${end['dollars']:.3f} (this run ${spent:.2f})", flush=True)
                with open(os.path.join(out, "results.jsonl"), "a") as r:
                    r.write(json.dumps({"kind": kind, "sample": f, "machine": hello["os"], "cpus": hello["cpus"], **end}) + "\n")
        m.close()


if __name__ == "__main__":
    main()
