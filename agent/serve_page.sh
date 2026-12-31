#!/bin/sh
# Serves the page from the Sprite's own address. Started by the Sprite as its "http" service: sh scripts/sprite_page.sh on
# What a stranger can reach is a copy of the recorded run and the time of the last look. Never the Box folder.
# The page runs as a user of its own that owns nothing. To it, these are empty folders: /.sprite (the way to the
# connectors), /.fly and /run, the same three that agent/hands.py hides from the tools, and every place a real file or
# the agent's log can be. The one thing let through is the list of looks, and agent/page.py sends only its last time.
set -eu
HOME_OF_PAGE=/opt/cant-open-page
if [ "${1:-}" != inside ]; then
  exec sudo unshare --mount --propagation private /bin/sh "$HOME_OF_PAGE/agent/serve_page.sh" inside
fi
SHOW=/opt/cant-open/show
[ -e "$SHOW/looks.jsonl" ] || { : > "$SHOW/looks.jsonl"; chown sprite "$SHOW/looks.jsonl"; }
for d in /.sprite /.fly /run; do mount -t tmpfs -o size=1m,mode=755 tmpfs "$d"; done
: > /run/looks.jsonl; mount --bind "$SHOW/looks.jsonl" /run/looks.jsonl
for d in "$SHOW" /opt/cant-open/try* /case /home /root /tmp /var/tmp; do [ ! -d "$d" ] || mount -t tmpfs -o size=1m,mode=755 tmpfs "$d"; done
cd "$HOME_OF_PAGE"
exec env -i PORT=8080 CANT_OPEN_SHOW="$HOME_OF_PAGE/runs/timer1/memory" CANT_OPEN_LOOKS=/run/looks.jsonl \
  setpriv --reuid 61001 --regid 61001 --clear-groups --no-new-privs --inh-caps=-all --bounding-set=-all \
  /opt/cant-open/venv/bin/python -I -c 'import sys; sys.dont_write_bytecode = True; sys.path.insert(0, "/opt/cant-open-page"); from agent.page import main; main()'
