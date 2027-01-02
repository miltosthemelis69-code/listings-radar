#!/bin/zsh
# Scan the agencies that refuse GitHub's servers ("local": true in sites.json) from this computer
# and save the results to the repo's data branch, next to what GitHub's hourly run saves.
# launchd (~/Library/LaunchAgents/gr.listings-radar.local-scan.plist) starts it every minute with
# --if-due, from its own copy of the repo in ~/.listings-radar/repo; it scans when the last scan is
# EVERY old, or right after the computer was started or opened (unless one ran in the last SETTLE). Telegram secrets, if alerts should be
# sent from here, go in ~/.listings-radar/secrets.env (TELEGRAM_BOT_TOKEN=…, TELEGRAM_CHAT_ID=…).
set -e
HOME_DIR="$HOME/.listings-radar"
REPO="miltosthemelis69-code/listings-radar"
ACCOUNT="miltosthemelis69-code"
EVERY=7200
SETTLE=1800
if [ "$1" = "--if-due" ]; then
  shift
  now=$(date +%s)
  last=$(cat "$HOME_DIR/last_scan" 2>/dev/null || echo 0)
  woke=$(sysctl -n kern.waketime | sed -E 's/.*sec = ([0-9]+),.*/\1/')
  booted=$(sysctl -n kern.boottime | sed -E 's/[^0-9]*sec = ([0-9]+),.*/\1/')
  [ "$booted" -gt "$woke" ] && woke=$booted
  age=$((now - last))
  [ $age -ge $EVERY ] || { [ "$woke" -gt "$last" ] && [ $age -ge $SETTLE ]; } || exit 0
  curl -s -m 8 -o /dev/null https://github.com || exit 0  # no internet yet: try again in a minute
fi
cd "$HOME_DIR/repo"
date +%s > "$HOME_DIR/last_scan"
echo "== $(date '+%Y-%m-%d %H:%M:%S') local scan"
# a scan takes minutes: a lock older than 2 hours is left over from a shutdown in the middle of one
find "$HOME_DIR/lock" -maxdepth 0 -mmin +120 -exec rmdir {} \; 2>/dev/null || true
mkdir "$HOME_DIR/lock" 2>/dev/null || { echo "another scan is still running"; exit 0; }
# A scan that outlives its LIMIT hangs (the computer went to sleep in the middle of a download or a
# push), and launchd starts no other while it runs: end it, and the next minute's start takes over.
# The clock goes on during sleep, so after a long one this happens as soon as the computer is opened.
LIMIT=${LIMIT:-3600}
deadline=$(( $(date +%s) + LIMIT ))
( while sleep ${CHECK:-15}; do
    if [ $(date +%s) -ge $deadline ]; then
      echo "scan took too long (asleep?): stopped, starting over"
      rmdir "$HOME_DIR/lock" 2>/dev/null
      kill -TERM 0; sleep 5; kill -KILL 0
    fi
  done ) &
watchdog=$!
trap 'kill $watchdog 2>/dev/null; rmdir "$HOME_DIR/lock" 2>/dev/null' EXIT
trap 'exit 1' TERM

git checkout -q -- data/listings.json 2>/dev/null || true
git pull -q --ff-only origin main
git fetch -q --depth=1 origin data && git show FETCH_HEAD:listings.json > data/listings.json
if [ -f "$HOME_DIR/secrets.env" ]; then set -a; source "$HOME_DIR/secrets.env"; set +a; fi
.venv/bin/python -m scraper.run --local "$@"

# GitHub's run may have saved in the meantime: keep its agencies, replace only ours
git fetch -q --depth=1 origin data && git show FETCH_HEAD:listings.json > "$HOME_DIR/latest.json"
.venv/bin/python -m scripts.merge_data data/listings.json "$HOME_DIR/latest.json" local
export GH_TOKEN="$(/opt/homebrew/bin/gh auth token -h github.com -u "$ACCOUNT")"
rm -rf "$HOME_DIR/push" && mkdir "$HOME_DIR/push" && cp data/listings.json "$HOME_DIR/push/" && cd "$HOME_DIR/push"
git init -q -b data && git add listings.json
git -c user.name=scraper-bot -c user.email=scraper-bot@users.noreply.github.com commit -qm "listings"
# the token goes through the environment: in the address it would show in the process list
git -c credential.helper= -c credential.helper='!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f' \
  -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 push -fq "https://github.com/${REPO}.git" data
echo "saved to the data branch"
cd "$HOME_DIR/repo" && git checkout -q -- data/listings.json
