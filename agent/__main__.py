"""Can't Open.

  python -m agent first             on a fresh Sprite: does every piece work here? (NOT TESTED YET)
  python -m agent box FILE...       once Box is connected: make the two Box folders, put these files in
  python -m agent sprite            on a Sprite: look at the Box folder once and open what is new
  python -m agent page              the public page: every job, step by step (PORT, CANT_OPEN_SHOW)
  python -m agent trace FOLDER [JOB]  read a trace as plain text; without a job, list the jobs
"""
import os, sys


def show_trace(folder, job=None):
    from .memory import LocalFolderMemory
    m = LocalFolderMemory(folder)
    if not job:
        for r in m.read("jobs"):
            if r["event"] == "end":
                print(f"{r['outcome']:<13} {r['seconds']:>7.1f} s  ${r['dollars']:<7.4f} {r['job']}  {', '.join(r['copies'])}")
        return
    for s in m.read("trace-" + job):
        k, sec = s["kind"], f"{s['seconds']:>7.1f} s" if "seconds" in s else " " * 9
        line = {"command": lambda: f"{s['why']}\n{'':>21}$ {s['command'][:300]}\n{'':>21}{'' if s['exit'] == 0 else 'FAILED, '}exit {s['exit']}: {s['output'].strip().splitlines()[-1][:160] if s['output'].strip() else '(no output)'}",
                "model": lambda: f"thinks (${s['dollars']:.4f})", "web": lambda: f"{s['tool']}: {s['asked']}",
                "check": lambda: "plain checks: " + ("all passed" if s["ok"] else "; ".join(s["problems"])), "look": lambda: f"looks at {s['name']}: {s['verdict']}. {s['sees']}",
                "save_point": lambda: f"save point {s['id']}", "restore": lambda: f"goes back to {s['id']}: {s['why']}", "recipe": lambda: f"runs the recipe, exit {s['exit']}",
                "refused_copy": lambda: "copy refused", "lesson": lambda: s["why"], "end": lambda: f"{s['outcome'].upper()}: {', '.join(s['copies'])}\n\n{s['note']}"}.get(k)
        print(f"{s['n']:>3} {sec}  {k:<6} " + (line() if line else ", ".join(f"{a}={b}" for a, b in s.items() if a not in ("n", "at", "kind", "seconds"))[:200]))


def on_a_sprite():
    """One look at the Box folder. First run on 2026-12-31, started by hand. The automation below is NOT SET UP YET. Everything outside this Sprite is reached through connectors, so there is no key to read here.

    A Sprite sleeps after 30 seconds, and a running program does not keep it awake
    (https://docs.fly.io/sprites/concepts/lifecycle.md). So this does not wait in a loop. A Sprites automation wakes the
    Sprite and runs it every minute, and a job holds the Sprite awake until it is done. After a restore, which stops this
    program, the next run finds the open job in Memory and goes on.
    """
    import fcntl, json, subprocess, time
    from .checkpoint import SpriteCheckpoint
    from .gateway import connector
    from .inbox import Box, BoxInbox
    from .machine import on_this_computer
    from .memory import BoxMemory
    from .model import Budget, Claude
    from .worker import Worker
    need = [k for k in ("SPRITE_NAME", "BOX_INBOX_FOLDER", "BOX_LOG_FOLDER") if not os.environ.get(k)]
    if need:
        raise SystemExit("Missing settings: " + ", ".join(need))
    lock = open("/tmp/cant-open.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return print("still busy with an earlier file")
    # Only the automation's own command sets this (scripts/timer.sh). A person who types the command is "hand".
    at, by, show = time.time(), os.environ.get("CANT_OPEN_STARTED_BY") or "hand", os.environ.get("CANT_OPEN_SHOW", "/opt/cant-open/show")
    box = Box(connector("box"), os.environ.get("BOX_API") or "/2.0", os.environ.get("BOX_UPLOAD_API"))
    memory, inbox = BoxMemory(box, os.environ["BOX_LOG_FOLDER"], show), BoxInbox(box, os.environ["BOX_INBOX_FOLDER"])
    w = Worker(on_this_computer(), SpriteCheckpoint(os.environ["SPRITE_NAME"], os.environ.get("SPRITES_RESTORE_URL")), inbox, memory, None, say=lambda t: print(t, flush=True), by=by)
    new = [i.name for i in w.pending()]
    with open(os.path.join(show, "looks.jsonl"), "a", encoding="utf-8") as f:      # on this disk only: a line every minute is too much for Box
        f.write(json.dumps({"at": at, "by": by, "new": new}, ensure_ascii=False) + "\n")
    if not new:
        return print("nothing new")
    awake = lambda *a: subprocess.run(["sprite-env", "keep-awake", *a], check=False, timeout=60)
    awake("--for", "55m")
    os.environ["ANTHROPIC_BASE_URL"], os.environ["ANTHROPIC_API_KEY"] = connector("claude"), "sprites"     # "sprites" is a placeholder, not a key
    w.model = Claude(Budget(memory))
    print(w.machine.connect(), flush=True)
    w.once()
    awake("--for", "1m")        # the docs show no way to end it from inside, so it is replaced by a short one


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["first"]:
        from .first import main as first
        first(a[1:])
    elif a[:1] == ["box"]:
        from .box_setup import main as box
        box(a[1:])
    elif a[:1] == ["sprite"]:
        on_a_sprite()
    elif a[:1] == ["page"]:
        from .page import main as page
        page()
    elif a[:1] == ["trace"] and len(a) in (2, 3):
        show_trace(*a[1:])
    else:
        print(__doc__)
        sys.exit(2)
