"""Does a job go on after a real restore? One job on a Sprite, with a real Box folder, a real checkpoint and a real restore. Only the model is scripted.

The restore stops this program and everything else on the Sprite, so it is started twice, the way the timer would start it.
Run it on a copy of the Sprite, not on the one that works: fly sprites fork cant-open --name cant-open-restore-test. The copy
brings the timer along, so pause that first: fly sprites automations pause cant-open-restore-test look

  BOX_INBOX_FOLDER=<a scratch folder> BOX_LOG_FOLDER=<another one> python restore_on_sprite.py put      puts one made-up file in Box
  the same without "put", twice                                                              the last lines are the job's own log
The run of December 31, 2026 is in runs/restore1.
"""
import json, os, sys
from types import SimpleNamespace as NS

sys.path.insert(0, "/opt/cant-open")
from agent.checkpoint import SpriteCheckpoint
from agent.gateway import connector
from agent.inbox import Box, BoxInbox
from agent.machine import on_this_computer
from agent.memory import BoxMemory
from agent.model import Budget
from agent.worker import Worker

IN, LOG = os.environ["BOX_INBOX_FOLDER"], os.environ["BOX_LOG_FOLDER"]
GOOD = "dear family, " + "we are all well and the snow is deep and the dog is asleep by the fire " * 3
box = Box(connector("box"), "/2.0")
if sys.argv[1:] == ["put"]:
    if "BREAKS.OLD" not in [i["name"] for i in box.list_folder(IN)]:
        box.upload(IN, "BREAKS.OLD", b"\x1dOLD\x00\x01\x02" + bytes(range(128, 200)))
    raise SystemExit(print("in Box"))


def run(c, purpose="work"):
    return "run_command", {"command": c, "purpose": purpose, "why": "A scripted step of the restore test."}


BEFORE = [run("echo good > /tools/good-install", "install"), run("rm -f /usr/bin/od; echo bad > /tools/bad-install", "install"), run("ls /tools /usr/bin/od"),
          ("restore_save_point", {"why": "The install removed a program."})]
AFTER = [run("ls /tools /usr/bin/od"), ("finish", {"outcome": "copy_ready", "what_it_was": "A made-up file for a test of going back.", "what_went_wrong": "The second install removed a program, so I went back.", "not_perfect": "",
         "recipe": f'echo "{GOOD}" > "$OUT/copy.txt"', "kind": "restore test", "how_to_tell": "starts with 1d 4f 4c 44"})]


class Script:
    """Says the first half of the job, or the second half when it is told that the computer was restarted."""

    def __init__(self, memory):
        self.budget, self.calls = Budget(memory), None

    def step(self, job, rules, tools, messages, container):
        if self.calls is None:
            self.calls = list(AFTER if "restarted" in messages[0]["content"] else BEFORE)
        name, given = self.calls.pop(0)
        return NS(content=[NS(type="tool_use", id="x", name=name, input=given)], stop_reason="tool_use", container=None), {"dollars": 0.0, "seconds": 0.0}

    def look(self, *a, **k):
        return {"what_i_see": "Scripted.", "verdict": "readable", "damage": ""}, {"dollars": 0.0, "seconds": 0.0}


mem = BoxMemory(box, LOG)
w = Worker(on_this_computer(), SpriteCheckpoint(os.environ.get("SPRITE_NAME", "cant-open-restore-test")), BoxInbox(box, IN), mem, Script(mem), say=lambda t: print(t, flush=True), by="hand")
print(w.machine.connect(), [i.name for i in w.pending()], flush=True)
for e in w.once(): print(json.dumps({k: e[k] for k in ("name", "outcome", "why", "copies", "seconds")}), flush=True)
job = [r["job"] for r in mem.read("jobs") if r.get("name") == "BREAKS.OLD"][-1]
for s in mem.read("trace-" + job): print(s["n"], s["at"], s["kind"], {k: str(v)[:230] for k, v in s.items() if k in ("id", "exit", "output", "why", "command", "verdict", "outcome", "ok", "problems")}, flush=True)
print([{k: r.get(k) for k in ("event", "outcome", "why") if r.get(k)} for r in mem.read("jobs") if r["job"] == job], flush=True)
