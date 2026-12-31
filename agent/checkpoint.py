"""Save points: asked for before each install, so a broken install can be taken back."""
import json, re, subprocess, time, urllib.error, urllib.request


class Checkpoint:
    def save(self, comment: str) -> str:
        """Takes a save point and returns its id."""
        raise NotImplementedError

    def restore(self, id: str) -> None:
        """Puts the machine back. Everything written since the save point is lost.

        The caller must flush its Memory first, and must expect that this never returns: on a Sprite the
        agent itself is stopped and started again.
        """
        raise NotImplementedError


class LocalFolderCheckpoint(Checkpoint):
    """FOR TESTS. Copies the test machine's folder with rsync. It is not a Sprite checkpoint."""

    def __init__(self, machine):
        self.machine, self.n = machine, 0

    def save(self, comment):
        self.n += 1
        return self.machine.call("snapshot", id=f"local-{self.n}", wait=600)["id"]

    def restore(self, id):
        self.machine.call("restore", id=id, wait=600)


class SpriteCheckpoint(Checkpoint):
    """Save and restore both run on a Sprite since 2026-12-31. The restore test had a scripted model (runs/restore1):
    no real file has needed one yet.

    Save, from inside the Sprite: `sprite-env checkpoints create --comment ...`
      https://docs.fly.io/sprites/concepts/checkpoints.md (must run from a shell or a service, not the exec API)
    Restore, two ways, tried in this order:
      1. POST /v1/sprites/{name}/restore through a custom API connector that wraps https://api.sprites.dev,
         so the Sprites token stays out of the Sprite. Set restore_url to that connector's gateway address.
         https://docs.fly.io/sprites/api/2026-12-01/checkpoints/restore-a-checkpoint.md
         NOT TESTED YET.
      2. `sprite-env checkpoints restore <id>`. The docs show it for Sprites 1 only, and it works on ours. This is what runs.
         https://docs.fly.io/sprites/sprites-1/concepts/checkpoints.md
    """

    def __init__(self, sprite_name, restore_url=None):
        self.name, self.restore_url = sprite_name, restore_url

    def save(self, comment):
        for wait in (3, 5, 8, 13, 21, 0):
            r = subprocess.run(["sprite-env", "checkpoints", "create", "--comment", comment[:200]], capture_output=True, text=True, timeout=300)
            if not (r.returncode and wait and "sprite_operation_in_progress" in r.stderr + r.stdout):
                break
            time.sleep(wait)        # the timer's look runs for a few seconds every minute, and Fly refuses a save point meanwhile
        if r.returncode:
            raise RuntimeError("the save point failed: " + (r.stderr or r.stdout)[-300:])
        id = self.find_id(r.stdout)
        if not id:
            raise RuntimeError("the save point gave no id: " + r.stdout[-300:])
        return id

    @staticmethod
    def find_id(text):
        """The docs do not show what the command prints, so this reads JSON lines or a plain v12."""
        for line in reversed(text.splitlines()):
            try:
                d = json.loads(line)
                for k in ("id", "checkpoint_id"):
                    v = d.get(k) or (d.get("checkpoint") or {}).get(k)
                    if v:
                        return str(v)
            except (ValueError, AttributeError):
                pass
        m = re.findall(r"\bv\d+\b", text)
        return m[-1] if m else None

    @staticmethod
    def short(id):
        """Fly prints a long id when it saves (cp:...:v16) and refuses that same id when it goes back. It takes the last part, v16."""
        return id.rsplit(":", 1)[-1]

    def restore(self, id):
        id = self.short(id)
        if self.restore_url:
            q = urllib.request.Request(f"{self.restore_url}/v1/sprites/{self.name}/restore", json.dumps({"id": id}).encode(),
                                       {"Content-Type": "application/json", "Sprites-Api-Version": "2026-12-01"}, method="POST")
            try:
                with urllib.request.urlopen(q, timeout=300) as r:
                    r.read()
            except urllib.error.HTTPError as e:
                raise RuntimeError(f"the restore was refused: {e.code} {e.read()[-300:]!r}")
        else:
            r = subprocess.run(["sprite-env", "checkpoints", "restore", id], capture_output=True, text=True, timeout=300)
            if r.returncode:
                raise RuntimeError("the restore was refused: " + (r.stderr or r.stdout)[-300:])
