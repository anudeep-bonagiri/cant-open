#!/bin/sh
# core: a real old file in the Box folder has a readable copy and a note beside it, made by the agent on the
# Sprite, with Box reached only through the Sprites connector. This only reads from Box. It never calls Claude.
#   sh checks/core.sh        BOX_INBOX_FOLDER and BOX_LOG_FOLDER come from the environment or from .env.local
cd "$(dirname "$0")/.."
get() { v=$(printenv "$1"); [ -n "$v" ] || v=$(grep -E "^$1=" .env.local 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' "); echo "$v"; }
IN=$(get BOX_INBOX_FOLDER); LOG=$(get BOX_LOG_FOLDER); API=$(get BOX_API); UP=$(get BOX_UPLOAD_API)
for v in "$IN" "$LOG"; do case "$v" in *[!0-9]*) echo "FAIL core: expected Box folder ids made of digits; saw '$v'"; exit 1;; esac; done
case "$API$UP" in *[!A-Za-z0-9./_-]*) echo "FAIL core: expected plain paths in BOX_API and BOX_UPLOAD_API; saw '$API' '$UP'"; exit 1;; esac
ON_SPRITE=$(base64 <<'EOF' | tr -d '\n'
import json, os, sys
sys.path.insert(0, "/opt/cant-open")
from agent.gateway import connector
from agent.inbox import Box


def no(expected, saw):
    print(f"FAIL core: expected {expected}; saw {' '.join(str(saw).split())[:260]}")
    sys.exit(1)


try:
    base = connector("box")
except SystemExit as e:
    no("the Box connector connected for this Sprite", e)
if "sprite.internal" not in base:
    no("Box reached through the Sprite's own gateway, so no Box key is here", base)
folder, log = os.environ.get("BOX_INBOX_FOLDER"), os.environ.get("BOX_LOG_FOLDER")
if not (folder and log):
    no("BOX_INBOX_FOLDER and BOX_LOG_FOLDER, the two Box folder ids", "one or both missing")
box = Box(base, os.environ.get("BOX_API") or "/2.0", os.environ.get("BOX_UPLOAD_API") or "/api/2.0")
try:
    files = {i["name"]: i for i in box.list_folder(folder) if i["type"] == "file"}
    logs = {i["name"]: i["id"] for i in box.list_folder(log) if i["type"] == "file"}
    if "jobs.jsonl" not in logs:
        no("the agent's job log, jobs.jsonl, in the Box log folder", sorted(logs)[:8])
    ends = [r for r in map(json.loads, box.download(logs["jobs.jsonl"]).decode().splitlines()) if r.get("event") == "end"]
    why = f"{len(files)} files in the folder, {len(ends)} finished jobs in the log, none of them rescued with its copy and note still in the folder"
    for r in reversed(ends):
        name, copies = r["name"], r.get("copies") or []
        note = name + " - note.txt"
        if r.get("outcome") != "rescued" or not copies or any(n not in files for n in [name, note, *copies]):
            continue
        if f"trace-{r['job']}.jsonl" not in logs:
            why = f"{name} is marked rescued but its trace is not in the Box log folder"
            continue
        data, words = box.download(files[copies[0]]["id"]), box.download(files[note]["id"]).decode("utf-8", "replace")
        ext = os.path.splitext(copies[0])[1].lower()
        opens = {".pdf": data[:5] == b"%PDF-", ".mp4": data[4:8] == b"ftyp", ".png": data[:4] == b"\x89PNG"}.get(ext, True)
        if len(data) < 500 or not opens or len(words.split()) < 8 or not files[name].get("size"):
            why = f"{copies[0]} is {len(data)} bytes, starts {data[:8]!r}; the note has {len(words.split())} words; the original is {files[name].get('size')} bytes"
            continue
        print(f"PASS core: in Box, {name} ({files[name]['size']} bytes) has {copies[0]} ({len(data)} bytes) and a note of {len(words.split())} words beside it, "
              f"made in {r['seconds']:.0f} s, through {base.split('/gateway/')[0]}/gateway")
        sys.exit(0)
    no("one old file in the Box folder with a readable copy and a note beside it, made by the agent", why)
except Exception as e:
    body = ""
    try:
        body = e.read()[:200]
    except Exception:
        pass
    no("Box to answer through the connector", f"{type(e).__name__}: {e} {body}")
EOF
)
out=$(timeout 85 fly sprites exec -o "${FLY_ORG:-personal}" -s "${SPRITE_NAME:-cant-open}" --timeout 80s -- sh -c \
  "cd /opt/cant-open && echo $ON_SPRITE | base64 -d | BOX_INBOX_FOLDER=$IN BOX_LOG_FOLDER=$LOG BOX_API=$API BOX_UPLOAD_API=$UP brain/bin/python -" 2>&1)
code=$?
line=$(printf '%s\n' "$out" | grep -E '^(PASS|FAIL) core' | tail -1)
[ -n "$line" ] || { echo "FAIL core: expected an answer from the Sprite; saw exit $code: $(printf '%s' "$out" | tail -2 | tr '\n' ' ' | cut -c1-240)"; exit 1; }
echo "$line"
case "$line" in PASS*) exit 0;; *) exit 1;; esac
