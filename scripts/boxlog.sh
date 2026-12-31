#!/bin/sh
# Copy the agent's own log out of the Box log folder into runs/box1/memory, so the Box run can be counted here.
#   sh scripts/boxlog.sh
# It only reads from Box, through the Sprite's connector, and never calls Claude. No Box key is on this computer.
set -eu
cd "$(dirname "$0")/.."
get() { v=$(printenv "$1" || true); [ -n "$v" ] || v=$(grep -E "^$1=" .env.local 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' "); echo "$v"; }
LOG=$(get BOX_LOG_FOLDER); API=$(get BOX_API)
case "$LOG" in ''|*[!0-9]*) echo "BOX_LOG_FOLDER must be a Box folder id made of digits"; exit 1;; esac
case "$API" in *[!A-Za-z0-9./_-]*) echo "BOX_API must be a plain path"; exit 1;; esac
ON_SPRITE=$(base64 <<'EOF' | tr -d '\n'
import base64, json, os, sys
sys.path.insert(0, "/opt/cant-open")
from agent.gateway import connector
from agent.inbox import Box

box = Box(connector("box"), os.environ.get("BOX_API") or "/2.0", "/api/2.0")
out = {}
for i in box.list_folder(os.environ["BOX_LOG_FOLDER"]):
    if i["type"] == "file" and i["name"].endswith(".jsonl"):
        out[i["name"]] = base64.b64encode(box.download(i["id"])).decode()
print("BOXLOG " + json.dumps(out))
EOF
)
fly sprites exec -o "${FLY_ORG:-personal}" -s "${SPRITE_NAME:-cant-open}" --timeout 80s -- sh -c \
  "cd /opt/cant-open && echo $ON_SPRITE | base64 -d | BOX_LOG_FOLDER=$LOG BOX_API=$API brain/bin/python -" | python3 -c '
import base64, json, os, re, sys
line = [l for l in sys.stdin if l.startswith("BOXLOG ")][-1]
files = json.loads(line[7:])
os.makedirs("runs/box1/memory", exist_ok=True)
for name, data in sorted(files.items()):
    if not re.fullmatch(r"[A-Za-z0-9._-]+\.jsonl", name):
        continue
    with open(os.path.join("runs/box1/memory", name), "wb") as f:
        f.write(base64.b64decode(data))
    print("  runs/box1/memory/" + name)
'
