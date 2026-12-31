#!/bin/sh
# stranger: a fresh clone in a temporary folder, with no key, does what the README says and it works:
# every `uv ...` line in the README's code blocks exits 0, and the page it tells you to start shows a file the agent opened.
#   sh checks/stranger.sh
cd "$(dirname "$0")/.." || exit 1
tmp=$(mktemp -d) || exit 1
pid=""
trap '[ -n "$pid" ] && kill "$pid" 2>/dev/null; rm -rf "$tmp"' EXIT
no() { echo "FAIL stranger: expected $1; saw $(printf '%s' "$2" | tr '\n' ' ' | cut -c1-240)"; exit 1; }

git clone -q . "$tmp/repo" 2>"$tmp/err" || no "a clone of this repo" "$(cat "$tmp/err")"
cd "$tmp/repo" || exit 1
[ -e .env.local ] && no "no key file in a fresh clone" ".env.local is in the repo"
clean() { env -i HOME="$HOME" PATH="$PATH" "$@"; }

awk '/^```/{on=!on; next} on' README.md | grep -E '^([A-Z_]+=[^ ]+ )*uv ' > "$tmp/lines"
grep -q 'uv sync' "$tmp/lines" || no "the README to say how to install (uv sync)" "$(cat "$tmp/lines")"
grep -q 'pytest' "$tmp/lines" || no "the README to say how to run the tests" "$(cat "$tmp/lines")"
ran=0
while IFS= read -r line; do
  case "$line" in *"agent page"*) continue;; esac
  clean sh -c "$line" >"$tmp/out" 2>&1 </dev/null || no "\`$line\` from the README to work in a fresh clone" "$(tail -3 "$tmp/out")"
  ran=$((ran + 1))
  case "$line" in *pytest*) tests=$(grep -Eo '[0-9]+ passed' "$tmp/out" | tail -1);; esac
done < "$tmp/lines"

page=$(grep 'agent page' "$tmp/lines" | head -1 | sed -E 's/^PORT=[0-9]+ //')
[ -n "$page" ] || no "a line in the README that starts the page with no key (uv run python -m agent page)" "none in its code blocks"
port=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
clean PORT="$port" sh -c "exec $page" >"$tmp/page.log" 2>&1 </dev/null &
pid=$!
i=0
until curl -fsS -o "$tmp/index.html" "http://127.0.0.1:$port/" 2>"$tmp/err"; do
  i=$((i + 1)); [ $i -lt 20 ] || no "the page at / after \`$page\`" "$(cat "$tmp/err") $(tail -2 "$tmp/page.log")"
  sleep 0.5
done
grep -qi '<button' "$tmp/index.html" || no "a page with a button" "$(head -c 200 "$tmp/index.html")"
jobs=$(curl -fsS "http://127.0.0.1:$port/api/jobs" | python3 -c 'import json, sys; print(sum(j.get("outcome") == "rescued" for j in json.load(sys.stdin)["jobs"]))')
[ "${jobs:-0}" -gt 0 ] || no "the page in a fresh clone to list at least one file the agent opened, from a recorded run" "${jobs:-0}"
echo "PASS stranger: a fresh clone with no key ran $ran README lines (the last test run: ${tests:-see pytest}) and its page lists $jobs opened files"
