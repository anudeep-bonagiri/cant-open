"""Can't Open.

  python -m agent first             on a fresh Sprite: does every piece work here? (NOT TESTED YET)
  python -m agent sprite            on a Sprite: look at the Box folder every 20 seconds (NOT TESTED YET)
  python -m agent trace FOLDER [JOB]  read a trace as plain text; without a job, list the jobs
"""
import os, sys, time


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
    """NOT TESTED YET. Everything outside this Sprite is reached through connectors, so there is no key to read here."""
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
    os.environ["ANTHROPIC_BASE_URL"], os.environ["ANTHROPIC_API_KEY"] = connector("claude"), "sprites"     # "sprites" is a placeholder, not a key
    box = Box(connector("box"), os.environ.get("BOX_API", "/2.0"), os.environ.get("BOX_UPLOAD_API", "/api/2.0"))
    memory = BoxMemory(box, os.environ["BOX_LOG_FOLDER"])
    machine = on_this_computer()
    print(machine.connect(), flush=True)
    w = Worker(machine, SpriteCheckpoint(os.environ["SPRITE_NAME"], os.environ.get("SPRITES_RESTORE_URL")), BoxInbox(box, os.environ["BOX_INBOX_FOLDER"]),
               memory, Claude(Budget(memory)), say=lambda t: print(t, flush=True))
    while True:
        try:
            w.once()
        except Exception as e:
            print(f"{type(e).__name__}: {str(e)[:300]}", flush=True)
        time.sleep(20)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["first"]:
        from .first import main as first
        first(a[1:])
    elif a[:1] == ["sprite"]:
        on_a_sprite()
    elif a[:1] == ["trace"] and len(a) in (2, 3):
        show_trace(*a[1:])
    else:
        print(__doc__)
        sys.exit(2)
