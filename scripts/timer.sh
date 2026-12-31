#!/bin/sh
# The clock that wakes the Sprite and makes the agent look at the Box folder, every minute.
#   sh scripts/timer.sh on       make it, or change it to what is written here
#   sh scripts/timer.sh off      pause it
#   sh scripts/timer.sh show     Fly's own record of the last run
#   sh scripts/timer.sh log DIR  copy the run out: the agent's log and copies, Box's list of the folder, Fly's record
# The look takes a few seconds. After 10 seconds with nothing to do the Sprite sleeps again.
# A Sprites automation: https://docs.fly.io/sprites/sprites-2/automations.md. No key is in the command.
set -eu
cd "$(dirname "$0")/.."
ORG="${FLY_ORG:-personal}"; NAME="${SPRITE_NAME:-cant-open}"
get() { v=$(printenv "$1" || true); [ -n "$v" ] || v=$(grep -E "^$1=" .env.local 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' "); echo "$v"; }
IN=$(get BOX_INBOX_FOLDER); LOG=$(get BOX_LOG_FOLDER)
case "${1:-}" in
on)
  fly sprites config update -o "$ORG" "$NAME" --idle-timeout 10s >/dev/null
  for v in "$IN" "$LOG"; do case "$v" in ''|*[!0-9]*) echo "BOX_INBOX_FOLDER and BOX_LOG_FOLDER must be Box folder ids"; exit 1;; esac; done
  fly sprites automations create -o "$ORG" "$NAME" look --cron '* * * * *' --exec --after none --timeout 2m -- \
    /bin/sh -c "cd /opt/cant-open && CANT_OPEN_STARTED_BY=timer SPRITE_NAME=$NAME BOX_INBOX_FOLDER=$IN BOX_LOG_FOLDER=$LOG brain/bin/python -m agent look"
  fly sprites automations resume -o "$ORG" "$NAME" look | grep State;;
off) fly sprites automations pause -o "$ORG" "$NAME" look;;
show) fly sprites automations get -o "$ORG" "$NAME" look;;
log)
  D="${2:?a folder to write to}"; mkdir -p "$D/memory"
  fly sprites automations get -o "$ORG" "$NAME" look --json | sed -E "s/(_FOLDER=)[0-9]+/\1(id)/g" > "$D/fly.json"
  PY=$(base64 <<'EOF' | tr -d '\n'
import json, os, sys
sys.path.insert(0, "/opt/cant-open")
from agent.gateway import connector
from agent.inbox import Box
box = Box(connector("box"))
out = sys.argv[1]
os.makedirs(out + "/memory", exist_ok=True)
keep = ("name", "id", "size", "created_at")
json.dump([{k: i.get(k) for k in keep} for i in box.list_folder(os.environ["BOX_INBOX_FOLDER"]) if i["type"] == "file"], open(out + "/box.json", "w"), indent=1)
for i in box.list_folder(os.environ["BOX_LOG_FOLDER"]):
    if i["type"] == "file" and i["name"].endswith(".jsonl"):
        open(os.path.join(out, "memory", os.path.basename(i["name"])), "wb").write(box.download(i["id"]))
os.makedirs(out + "/in")        # the old files the timer found, as they are in Box after the run
for r in map(json.loads, open(out + "/memory/jobs.jsonl")):
    if r["event"] == "start" and r.get("by") == "timer":
        open(os.path.join(out, "in", os.path.basename(r["name"])), "wb").write(box.download(r["file"]))
EOF
)
  # The log and the folder's list come from Box. The looks, the copies and their pictures are on the Sprite's own disk.
  fly sprites exec -o "$ORG" -s "$NAME" --timeout 120s -- sh -c "cd /opt/cant-open && T=\$(mktemp -d) && echo $PY | base64 -d > \$T/get.py && \
    BOX_INBOX_FOLDER=$IN BOX_LOG_FOLDER=$LOG brain/bin/python \$T/get.py \$T/out && cp -r show/looks.jsonl show/copies show/previews \$T/out/memory/ && tar czf - -C \$T/out . | base64 && rm -r \$T" \
    | base64 -d | tar xzf - -C "$D"
  ls "$D" "$D/memory";;
*) sed -n '2,9p' "$0"; exit 2;;
esac
