#!/bin/sh
# Waits until Fly says the Sprite is asleep, then writes that down for the file about to be put in Box.
#   sh scripts/asleep.sh FILENAME >> runs/timer1/asleep.jsonl
# Asking for the status does not wake a Sprite: it is Fly's record, not a call into the machine.
i=0
while [ $i -lt 50 ]; do
  s=$(fly sprites info -o "${FLY_ORG:-personal}" "${SPRITE_NAME:-cant-open}" | sed -n 's/^Status: *//p')
  case "$s" in suspended|warm|cold) printf '{"file": "%s", "status": "%s", "at": %s}\n' "$1" "$s" "$(python3 -c 'import time; print(round(time.time(), 1))')"; exit 0;; esac
  i=$((i + 1)); sleep 3
done
echo "it did not go to sleep" >&2; exit 1
