#!/bin/sh
# The page on the Sprite's own address, with the recorded run and the time of the agent's last look at Box.
#   sh scripts/sprite_page.sh on       copy the page over and start it. The address stays as private or public as it was
#   sh scripts/sprite_page.sh public   anyone can open the address
#   sh scripts/sprite_page.sh private  only signed-in admins of the Fly organization can
#   sh scripts/sprite_page.sh show     the address, who can open it, the service, and this month's spending
# A visit wakes the Sprite, and that counts towards its monthly limit.
set -eu
cd "$(dirname "$0")/.."
ORG="${FLY_ORG:-personal}"; NAME="${SPRITE_NAME:-cant-open}"
case "${1:-}" in
on)
  COPYFILE_DISABLE=1 tar czf - --no-xattrs --exclude __pycache__ agent/__init__.py agent/page.py agent/serve_page.sh agent/site runs/timer1/memory runs/timer1/in \
    | fly sprites exec -o "$ORG" -s "$NAME" --stdin --timeout 120s -- sh -c '
      set -e; T=$(mktemp -d); tar xzf - -C "$T"; sudo rm -rf /opt/cant-open-page; sudo mkdir /opt/cant-open-page; sudo cp -r "$T/agent" "$T/runs" /opt/cant-open-page/
      sudo chown -R root:root /opt/cant-open-page; sudo chmod -R a+rX,go-w /opt/cant-open-page; rm -r "$T"; echo copied'
  fly sprites services register -o "$ORG" "$NAME" http --port 8080 --description "The page: the recorded run" -- /bin/sh /opt/cant-open-page/agent/serve_page.sh
  fly sprites services restart -o "$ORG" "$NAME" http;;
public) fly sprites config update -o "$ORG" "$NAME" --url-auth public;;
private) fly sprites config update -o "$ORG" "$NAME" --url-auth sprite;;
show) fly sprites info -o "$ORG" "$NAME" | grep -E '^(URL|Auth|Spend limit|This month)'; fly sprites services status -o "$ORG" "$NAME" http;;
*) sed -n '2,7p' "$0"; exit 2;;
esac
