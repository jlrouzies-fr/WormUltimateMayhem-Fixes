#!/bin/sh
# Restart the sandbox game and get into a match: a Quick Game (random level), or with
# LEVEL=NAME a Versus deathmatch on that landscape (see python rt.py levels). The sandbox runs
# at a very low resolution with a 30 fps cap so it leaves the GPU to whatever else is running.
# To change level without restarting: python rt.py level NAME.
cd "$(dirname "$0")"
py -3 sandbox.py stop >/dev/null 2>&1
out=$(py -3 sandbox.py start "$@" 2>&1); rc=$?
printf '%s\n' "$out" | grep -v "^launched\|^window:\|^after taming"
# 2026-12-04: a refused or failed start (slot held, game limit, cap/size check ...) must stop here with a
# non-zero exit, or a calling script runs on against no game (fx-light 21:25: 14 min of loops, no game).
if [ "$rc" -ne 0 ] || ! printf '%s\n' "$out" | grep -q "^started pid"; then
  echo "go.sh: start FAILED (sandbox.py exit $rc, no 'started' line): no game, nothing else done" >&2
  [ "$rc" -ne 0 ] && exit "$rc" || exit 1
fi
sleep 9
py -3 rt.py pacing 1 30 >/dev/null      # parent rule 2026-12-04: always 30 (sandbox.py start checks it too)
if [ -n "$LEVEL" ]; then
  py -3 rt.py key enter          # title screen -> main menu
  sleep 4
  py -3 rt.py level "$LEVEL"
else
  py -3 rt.py keys enter,enter,enter 3000
  sleep ${LOADWAIT:-16}
fi
py -3 rt.py status | head -1
