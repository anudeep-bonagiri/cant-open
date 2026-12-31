#!/bin/sh
# From this computer, once Box is approved for the Sprite: put two old WordStar files in Box and let the agent
# on the Sprite open them. NOT TESTED YET past the first step: Box has never been connected.
#   sh scripts/box.sh           all of it
#   sh scripts/box.sh code      only copy agent/ to the Sprite
# Box is only ever called from the Sprite, through its connector. No Box key is on this computer either.
set -eu
cd "$(dirname "$0")/.."
ORG="${FLY_ORG:-personal}"; NAME="${SPRITE_NAME:-cant-open}"
on_sprite() { fly sprites exec -o "$ORG" -s "$NAME" "$@"; }

echo "1. Is Box connected for the Sprite?"
MATCH=$(on_sprite --timeout 60s -- sprite-env connectors find box | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("match"), d["connector"].get("setup_url") or "")')
echo "   $MATCH"
if [ "${1:-}" != code ]; then
  case "$MATCH" in connected*) ;; *) echo "Not yet. Sign in to Box on that page and allow the Sprite $NAME, then run this again."; exit 1;; esac
fi

echo "2. Copying agent/ and two WordStar files to the Sprite"
COPYFILE_DISABLE=1 tar czf - --exclude __pycache__ agent -C samples/wordstar NAMEADD.DOC QSO.DOC | on_sprite --stdin --timeout 120s -- sh -c '
  set -e; T=$(mktemp -d); tar xzf - -C "$T"; rm -rf /tmp/cant-open-samples; mkdir /tmp/cant-open-samples
  mv "$T/NAMEADD.DOC" "$T/QSO.DOC" /tmp/cant-open-samples/
  sudo rm -rf /opt/cant-open/agent; sudo cp -r "$T/agent" /opt/cant-open/agent; sudo chown -R root:root /opt/cant-open/agent
  sudo chmod -R a+rX,go-w /opt/cant-open/agent; sudo mkdir -p /opt/cant-open/show; sudo chown sprite /opt/cant-open/show; rm -rf "$T"; echo "   copied"'
[ "${1:-}" != code ] || exit 0

echo "3. Making the two Box folders and putting the files in"
get() { grep -E "^$1=" .env.local 2>/dev/null | tail -1 | cut -d= -f2- | tr -d "\"' " | tr -cd 'A-Za-z0-9./_-'; }
FOUND=$(on_sprite --timeout 120s -- sh -c "cd /opt/cant-open && BOX_INBOX_FOLDER=$(get BOX_INBOX_FOLDER) BOX_LOG_FOLDER=$(get BOX_LOG_FOLDER) BOX_API=$(get BOX_API) BOX_UPLOAD_API=$(get BOX_UPLOAD_API) brain/bin/python -m agent box /tmp/cant-open-samples/NAMEADD.DOC /tmp/cant-open-samples/QSO.DOC" | grep -E '^BOX_[A-Z_]+=[A-Za-z0-9./_-]+$')
echo "$FOUND" | sed 's/^/   /'
echo "$FOUND" | grep -q '^BOX_INBOX_FOLDER=[0-9]' && echo "$FOUND" | grep -q '^BOX_LOG_FOLDER=[0-9]' || { echo "Box did not give two folder ids."; exit 1; }
touch .env.local
{ grep -vE "^($(echo "$FOUND" | cut -d= -f1 | paste -sd'|' -))=" .env.local || true; echo "$FOUND"; } > .env.local.new && mv .env.local.new .env.local

echo "4. The agent looks at the Box folder once and opens what is new. This calls Claude and can take minutes."
hack prove --timeout 2700 -- fly sprites exec -o "$ORG" -s "$NAME" --timeout 44m -- sh -c "cd /opt/cant-open && SPRITE_NAME=$NAME $(echo "$FOUND" | tr '\n' ' ') brain/bin/python -m agent sprite"

echo "5. The check"
sh checks/core.sh
