"""The first thing to run on a real Sprite: does each piece this agent rests on work here? NOT TESTED YET.

  BOX_INBOX_FOLDER=<folder id> python -m agent first             everything except the restore
  python -m agent first restore ID                               goes back to the save point printed above

It uses the same code the agent uses. Every line says ok or NO with what came back, and it goes on after a NO.
"""
import json, os, subprocess, sys, time, urllib.request

from .checkpoint import SpriteCheckpoint
from .gateway import connector
from .inbox import Box, BoxInbox, Item
from .machine import on_this_computer

FAILED = []


def step(what, fn):
    t = time.time()
    try:
        r = fn()
        print(f"ok  {what} ({time.time() - t:.1f} s): {r}", flush=True)
        return r
    except (Exception, SystemExit) as e:
        body = ""
        try:
            body = e.read()[:300]
        except Exception:
            pass
        print(f"NO  {what} ({time.time() - t:.1f} s): {type(e).__name__}: {str(e)[:300]} {body}", flush=True)
        FAILED.append(what)


def must_fail(m, what, command):
    r = m.run(command, "work", 20)
    if r["exit"] == 0:
        raise RuntimeError(f"{what} worked, and it must not: {r['output'][-200:]}")
    return "refused: " + r["output"].strip()[-120:]


def none_left(found):
    if found.strip():
        raise RuntimeError("these are open to a command on a file: " + found.strip()[:300])
    return "none"


def main(args):
    if args[:1] == ["restore"]:
        return SpriteCheckpoint(os.environ.get("SPRITE_NAME", "cant-open"), os.environ.get("SPRITES_RESTORE_URL")).restore(args[1])
    m = on_this_computer()
    step("the hands start, as root", m.connect)
    step("commands on a file run as a plain user", lambda: (m.new_case(), m.run("id -u", "work", 20))[1]["output"].strip())
    step("they have no internet", lambda: must_fail(m, "a connection out", "exec 3<>/dev/tcp/1.1.1.1/80"))
    step("they cannot reach the connector gateway", lambda: must_fail(m, "the gateway", "curl -sS -m 5 http://sprite.internal/v1/gateway/list"))
    step("they cannot reach Fly's own socket", lambda: must_fail(m, "Fly's socket", "curl -sS -m 5 --unix-socket /.sprite/api.sock http://sprite.internal/v1/gateway/list"))
    step("there is no other socket they could open", lambda: none_left(m.run("find / -path /proc -prune -o -type s -perm -o+w -print 2>/dev/null", "work", 60)["output"]))
    step("apt works", lambda: m.run("apt-get update -qq && apt-get install -y -qq mdbtools 2>&1 | tail -1; mdb-ver --version 2>&1 | head -1", "install", 600)["output"])
    base = step("the Box connector", lambda: connector("box"))
    if base:
        step("what Fly says about calling Box", lambda: json.loads(subprocess.run(["sprite-env", "connectors", "find", "box"], capture_output=True, text=True).stdout)["connector"].get("usage_snippet"))
        box, folder = Box(base, os.environ.get("BOX_API", "/2.0"), os.environ.get("BOX_UPLOAD_API", "/api/2.0")), os.environ.get("BOX_INBOX_FOLDER", "0")
        items = step("list the Box folder", lambda: [(i["name"], i.get("size")) for i in box.list_folder(folder)])
        inbox = BoxInbox(box, folder)
        if items:
            step("download the first file", lambda: len(inbox.fetch(inbox.list()[0])))
        here = Item("", "", 0)
        step("upload a small new file", lambda: inbox.put_beside(here, "first run.txt", b"Hello from the Sprite.\n"))
        step("the same name again gets a number, nothing is replaced", lambda: inbox.put_beside(here, "first run.txt", b"Hello again.\n").name)
        step("upload 25 MB, the size of a video", lambda: inbox.put_beside(here, "first run 25 MB.bin", os.urandom(25_000_000)).size)
        step("a comment on a file (the connector's page suggests this is not allowed)", lambda: box._call("POST", box.api + "/comments", json.dumps(
            {"message": "test", "item": {"type": "file", "id": inbox.list()[0].id}}).encode(), {"Content-Type": "application/json"})[:80])
    claude = step("the Claude connector", lambda: connector("claude"))
    if claude:
        step("Claude answers without a key here", lambda: json.loads(urllib.request.urlopen(urllib.request.Request(
            claude + "/v1/models/claude-opus-5-6", headers={"anthropic-version": "2023-06-01"}), timeout=30).read())["id"])
    id = step("a save point", lambda: SpriteCheckpoint("").save("first run"))
    print("\n" + (f"{len(FAILED)} of these did not work: " + "; ".join(FAILED) if FAILED else "Everything worked."))
    if id:
        print(f"Then the last question, which ends this session:\n  touch /tmp/gone-after-restore; brain/bin/python -m agent first restore {id}\nLog in again: /tmp/gone-after-restore must be missing.")
    sys.exit(1 if FAILED else 0)
