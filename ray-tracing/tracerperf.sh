#!/bin/sh
# Track A measurement in one game start (480x270, main's ini, Apple Core). For a terrain view and
# a worm close-up: steps2.py per component with the settings as they are and with each new option
# (load-independent), GPU time per pass (gpu_profile), giq.py quality numbers, a labelled sheet
# (bisect_view.py). Then sun_probes in motion (orbit shots). Leaves the game stopped, ini as it was.
#     sh tracerperf.sh [TAG] [VARIANT ...]      variants: NAME=VALUE[,NAME=VALUE]
cd "$(dirname "$0")"
TAG=${1:-b}; shift 2>/dev/null
VARIANTS=${*:-"sun_probes=1 sun_probes=2 trav_skip=1 sun_probes=1,trav_skip=1 cloud_shadows=0.6 cloud_shadows=0.6,sun_probes=1"}
SB=../../rt-sandbox; INI=$SB/wumrt.ini; LOG=$SB/wumrt.log
cp "$INI" out/tp_ini_backup
cp ../../../../rt-sandbox/wumrt.ini "$INI"
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
apply() { for kv in $(echo "$1" | tr ',' ' '); do setini "${kv%%=*}" "${kv#*=}"; done; }
setini gpu_profile 1; setini hide_hud 1
# paused, drifting clouds and the exposure that follows them change the view by ~30% in 40 s:
# off for every comparison (the cloud variants put them back on for timing and steps)
setini cloud_shadows 0; setini auto_exposure 0
cp "$INI" out/tp_ini_base
echo "main ini: $(grep -E '^(primary|gi_res|gi_rate|samples|sky) *=' "$INI" | sed 's/ *#.*//' | tr '\n' ' ')"
# a Quick Game (random level; LEVEL=NAME for a menu-driven deathmatch, less reliable under load)
out=$(LOADWAIT=24 sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/tp_ini_backup "$INI"; exit 3; fi
# wait (at most 120 s) until the free camera can take the game's view: a match is on screen
for k in $(seq 1 40); do py -3 rt.py freecam take 2>&1 | grep -q "free camera on" && break; sleep 3; done
if ! py -3 rt.py freecam get 2>&1 | grep -q "freecam set"; then
  echo "NO MATCH: the free camera found no scene camera after 120 s; nothing measured"
  py -3 rt.py shot out/tp_nomatch.png >/dev/null 2>&1
  py -3 sandbox.py stop >/dev/null 2>&1; cp out/tp_ini_backup "$INI"; exit 4
fi
echo "match after ~$((k * 3)) s; scene: $(py -3 rt.py rtstat 0 2>/dev/null | grep '^scene' | cut -c1-80)"
GAME=$(py -3 rt.py freecam get | grep "freecam set" | sed 's/.*freecam set //')
py -3 rt.py freecam move 0 0 120 >/dev/null; sleep 1
WORM=$(py -3 rt.py freecam get | grep "freecam set" | sed 's/.*freecam set //')
echo "game pose: $GAME | worm pose: $WORM"
py -3 rt.py key esc; sleep 2
# the profile is a mean over 120 frames: skip the window the switch fell in, take the next one
prof() { n0=$(grep -c "GPU per pass" "$LOG"); for k in $(seq 1 40); do [ $(grep -c "GPU per pass" "$LOG") -ge $((n0 + 2)) ] && break; sleep 1; done
         grep "GPU per pass" "$LOG" | tail -1 | sed 's/.*mean of 120 frames: //'; }
VIEWS=${VIEWS:-"game worm"}
for v in $VIEWS; do
  if [ $v = game ]; then py -3 rt.py freecam set $GAME >/dev/null; else py -3 rt.py freecam set $WORM >/dev/null; fi
  sleep 8
  echo "== $v view"
  echo "-- as it is"; py -3 steps2.py 2>&1 | sed 's/^/  /'; echo "  GPU: $(prof)"
  for var in $VARIANTS; do
    cp out/tp_ini_base "$INI"; apply "$var"
    echo "-- $var"; py -3 steps2.py 2>&1 | grep -E "sun |camera |sky |total" | sed 's/^/  /'; echo "  GPU: $(prof)"
  done
  cp out/tp_ini_base "$INI"
  echo "-- as it is again (same scene?)"; py -3 steps2.py 2>&1 | grep -E "total" | sed 's/^/  /'
  py -3 giq.py $VARIANTS 2>&1 | sed 's/^/  /'
  py -3 bisect_view.py "out/tp_${TAG}_$v.png" $VARIANTS >/dev/null 2>&1 && echo "  sheet out/tp_${TAG}_$v.png"
done
# sun_probes in motion: the same orbit with it off and on, a shot mid-orbit (MOTION=0 skips it)
for sp in $([ "${MOTION:-1}" = 1 ] && echo 0 1); do
  cp out/tp_ini_base "$INI"; setini sun_probes $sp; sleep 3
  py -3 rt.py freecam set $GAME >/dev/null; sleep 4
  for k in 1 2 3 4 5 6; do py -3 rt.py freecam orbit 3 0 >/dev/null; done
  py -3 rt.py shot "out/tp_${TAG}_motion_sp$sp.png" >/dev/null 2>&1
done
cp out/tp_ini_base "$INI"
grep -ci "error compiling\|link error" "$LOG"
py -3 rt.py freecam off >/dev/null; py -3 sandbox.py stop >/dev/null 2>&1
cp out/tp_ini_backup "$INI"
powershell -NoProfile -Command "(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='nvlddmkm'} -MaxEvents 1).TimeCreated" | grep -v "^$"
