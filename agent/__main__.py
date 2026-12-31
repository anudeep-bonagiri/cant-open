"""Can't Open.

  python -m agent first             on a fresh Sprite: does every piece work here? (NOT TESTED YET)
  python -m agent box FILE...       once Box is connected: make the two Box folders, put these files in
  python -m agent look              on a Sprite, every minute by its timer: is there a new file in Box? If so, start the next line
  python -m agent sprite            on a Sprite: open every new file in the Box folder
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


SHOW = os.environ.get("CANT_OPEN_SHOW", "/opt/cant-open/show")


def the_job():
    """The agent on a Sprite, with Box as its inbox. Everything outside this Sprite is reached through connectors, so there is no key to read here.
    Returns None while another run holds the lock: one file is opened at a time."""
    import fcntl
    from .checkpoint import SpriteCheckpoint
    from .gateway import connector
    from .inbox import Box, BoxInbox
    from .machine import on_this_computer
    from .memory import BoxMemory
    from .worker import Worker
    need = [k for k in ("SPRITE_NAME", "BOX_INBOX_FOLDER", "BOX_LOG_FOLDER") if not os.environ.get(k)]
    if need:
        raise SystemExit("Missing settings: " + ", ".join(need))
    lock = open("/tmp/cant-open.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return None
    box = Box(connector("box"), os.environ.get("BOX_API") or "/2.0", os.environ.get("BOX_UPLOAD_API"))
    w = Worker(on_this_computer(), SpriteCheckpoint(os.environ["SPRITE_NAME"], os.environ.get("SPRITES_RESTORE_URL")), BoxInbox(box, os.environ["BOX_INBOX_FOLDER"]),
               BoxMemory(box, os.environ["BOX_LOG_FOLDER"], SHOW), None, say=lambda t: print(t, flush=True), by=os.environ.get("CANT_OPEN_STARTED_BY") or "hand")
    w.lock = lock           # held as long as the worker is
    return w


def keep_awake(*how):
    import subprocess
    subprocess.run(["sprite-env", "keep-awake", *how], check=False, timeout=60, stdout=subprocess.DEVNULL)


def look():
    """What the timer runs every minute (scripts/timer.sh): one look at the Box folder. It opens nothing itself.

    Fly counts a timer's command as an operation in progress and refuses a save point until it ends (409
    sprite_operation_in_progress, 2026-12-31, runs/timer0). So a new file is given to a process of its own and this ends.
    """
    import json, subprocess, time
    at, w = time.time(), the_job()
    new = [i.name for i in w.pending()] if w else []
    with open(os.path.join(SHOW, "looks.jsonl"), "a", encoding="utf-8") as f:      # on this disk only: a line every minute is too much for Box
        f.write(json.dumps({"at": at, "by": os.environ.get("CANT_OPEN_STARTED_BY") or "hand", "new": new, **({} if w else {"busy": True})}, ensure_ascii=False) + "\n")
    if not new:
        return print("nothing new" if w else "still busy with an earlier file")
    from .model import Budget
    if not Budget(w.memory).open_today():
        return print(f"today's money is used, so {len(new)} files wait for tomorrow")
    keep_awake("--for", "55m")      # before this ends: a Sprite sleeps when nothing uses it, and a running program does not count
    w.lock.close()
    with open("/tmp/cant-open.log", "a") as log:
        subprocess.Popen([sys.executable, "-m", "agent", "sprite"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    print("started the agent for " + ", ".join(new))


def on_a_sprite():
    """Opens every new file in the Box folder. Started by the timer's look, or by a person. After a restore, which stops
    this program, the next look finds the open job in Memory and it goes on."""
    w = the_job()
    if not w:
        return print("still busy with an earlier file")
    try:
        if not w.pending():
            return print("nothing new")
        from .gateway import connector
        from .model import Budget, Claude
        w.before_each = lambda: keep_awake("--for", "55m")
        os.environ["ANTHROPIC_BASE_URL"], os.environ["ANTHROPIC_API_KEY"] = connector("claude"), "sprites"     # "sprites" is a placeholder, not a key
        w.model = Claude(Budget(w.memory))
        print(w.machine.connect(), flush=True)
        w.once()
    finally:
        keep_awake("--release")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["first"]:
        from .first import main as first
        first(a[1:])
    elif a[:1] == ["box"]:
        from .box_setup import main as box
        box(a[1:])
    elif a[:1] == ["look"]:
        look()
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
