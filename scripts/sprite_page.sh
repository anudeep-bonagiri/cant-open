#!/bin/sh
# The page on the Sprite's own address, with the recorded run and the time of the agent's last look at Box.
#   sh scripts/sprite_page.sh on       copy the page over and start it. The address stays as private or public as it was
#   sh scripts/sprite_page.sh public   anyone can open the address
#   sh scripts/sprite_page.sh private  only signed-in admins of the Fly organization can
#   sh scripts/sprite_page.sh check    asks the address, signed out, for the page and for what it must not give
#   sh scripts/sprite_page.sh show     the address, who can open it, the service, and this month's spending
# A visit wakes the Sprite, and that counts towards its monthly limit.
set -eu
cd "$(dirname "$0")/.."
ORG="${FLY_ORG:-personal}"; NAME="${SPRITE_NAME:-cant-open}"
case "${1:-}" in
on)
  COPYFILE_DISABLE=1 tar czf - --no-xattrs --exclude __pycache__ agent/__init__.py agent/page.py agent/serve_page.sh agent/site runs/timer1/memory runs/timer1/in runs/timer1/box.json runs/timer1/page.json runs/timer1/posters \
    | fly sprites exec -o "$ORG" -s "$NAME" --stdin --timeout 120s -- sh -c '
      set -e; T=$(mktemp -d); tar xzf - -C "$T"; sudo rm -rf /opt/cant-open-page; sudo mkdir /opt/cant-open-page; sudo cp -r "$T/agent" "$T/runs" /opt/cant-open-page/
      sudo chown -R root:root /opt/cant-open-page; sudo chmod -R a+rX,go-w /opt/cant-open-page; rm -r "$T"; echo copied'
  fly sprites services register -o "$ORG" "$NAME" http --port 8080 --description "The page: the recorded run" -- /bin/sh /opt/cant-open-page/agent/serve_page.sh
  fly sprites services restart -o "$ORG" "$NAME" http;;
public) fly sprites config update -o "$ORG" "$NAME" --url-auth public;;
private) fly sprites config update -o "$ORG" "$NAME" --url-auth sprite;;
check)
  U=$(fly sprites url -o "$ORG" -s "$NAME" --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["url"])'); BAD=0
  ask() { got=$(curl -s --path-as-is -m 30 -o /dev/null -w '%{http_code}' "$U$2"); [ "$got" = "$1" ] && ok=ok || { ok=NO; BAD=1; }; printf '%-3s %s %s\n' "$ok" "$got" "$2"; }
  J=$(curl -s -m 30 "$U/api/jobs")
  echo "$J" | python3 -c 'import json, sys; d = json.load(sys.stdin); names = [j["name"] for j in d["jobs"]]; print("files shown:", ", ".join(names)); print("the agent last looked in Box", d["seconds_since_look"], "seconds ago"); sys.exit(not (d["recorded"] is True and len(names) == 4 and d["seconds_since_look"] < 300))' || BAD=1
  ask 200 /; ask 200 /copies/XMAIL-DOC-a190de1c/XMAIL.pdf
  for p in /jobs.jsonl /looks.jsonl /spend.jsonl /lessons.jsonl /in/XMAIL.DOC /.env /.env.local /agent/page.py '/copies/XMAIL-DOC-a190de1c/..%2f..%2fjobs.jsonl' '/..%2f..%2f..%2fetc%2fpasswd'; do ask 404 "$p"; done
  INSIDE=$(fly sprites exec -o "$ORG" -s "$NAME" --stdin --timeout 60s -- sh <<'EOF'
P=$(pgrep -u 61001 | head -1); [ -n "$P" ] || { echo "NO  the page is not running as its own user"; exit; }
as_page() { sudo nsenter -t "$P" -m setpriv --reuid 61001 --regid 61001 --clear-groups --no-new-privs "$@"; }
for d in /.sprite /.fly /opt/cant-open/show /home; do n=$(as_page ls -A "$d" | wc -l); [ "$n" = 0 ] && echo "ok  the page sees nothing in $d" || echo "NO  the page sees $n things in $d"; done
as_page curl -s -m 5 --unix-socket /.sprite/api.sock http://sprite.internal/v1/gateway/list >/dev/null && echo "NO  the connectors answer the page" || echo "ok  the connectors do not answer the page"
EOF
  ); echo "$INSIDE"
  [ "$(echo "$INSIDE" | grep -c '^ok ')" = 5 ] || BAD=1
  [ $BAD = 0 ] && echo "PASS the page and nothing else" || { echo "FAIL see the lines with NO"; exit 1; };;
show) fly sprites info -o "$ORG" "$NAME" | grep -E '^(URL|Auth|Spend limit|This month)'; fly sprites services status -o "$ORG" "$NAME" http;;
*) sed -n '2,8p' "$0"; exit 2;;
esac
