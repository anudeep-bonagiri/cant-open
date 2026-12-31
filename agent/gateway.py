"""Finding a Sprites connector from inside a Sprite. Written from
https://docs.fly.io/sprites/sprites-2/connectors.md. First run on a Sprite on 2026-12-31, for claude and for box."""
import json, subprocess


def connector(name):
    """The gateway address for a service, or a plain sentence about what is missing. No key is involved."""
    r = subprocess.run(["sprite-env", "connectors", "find", name], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise SystemExit(f"Could not ask for the {name} connector: {(r.stderr or r.stdout)[-300:]}")
    d = json.loads(r.stdout)
    if d.get("match") != "connected":
        raise SystemExit(f"The {name} connector is not ready for this Sprite ({d.get('match')}). {d.get('next_step') or ''}")
    return d["connector"]["gateway_base_url"].rstrip("/")
