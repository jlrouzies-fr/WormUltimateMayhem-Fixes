#!/bin/sh
# life.c batch in one game slot: motes/leaves (day) or fireflies (night) from the game camera
# and towards the sun; then a CPU-team explosion for scorch marks and embers. Takes the slot
# (unless NOSLOT), stops the game and gives the slot back at the end.
#   LEVEL="Apple Core" sh life_test.sh NAME     -> out/NAME_*.png
cd "$(dirname "$0")"
NAME=${1:-life}
INI=../../rt-sandbox/wumrt.ini
setini() {
  if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi
}
gpucheck() {
  powershell -NoProfile -Command "Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='nvlddmkm'; StartTime=[datetime]'2026-12-01 00:00:00'} -ErrorAction SilentlyContinue | ForEach-Object { 'NVLDDMKM EVENT ' + \$_.TimeCreated + ' id ' + \$_.Id }"
  echo "gpucheck $(date +%T)"
}
parts() { setini motes $1; setini leaves $1; setini fireflies $1; }
stopall() { cp ../../rt-sandbox/wumrt.log "out/${NAME}_log.txt" 2>/dev/null; py -3 sandbox.py stop >/dev/null 2>&1; echo "stopped $(date +%T)"; gpucheck; [ -n "$KEEP" ] || sh stream.sh slot give; }
[ -n "$NOSLOT" ] || sh stream.sh slot take fx-light ${MIN:-12} || exit 3
parts 1; setini scorch 1; setini embers 1; setini life_log 1; setini fx 1; setini fx_log 1
LEVEL="${LEVEL-Apple Core}" sh go.sh || { stopall; exit 1; }
echo "started $(date +%T)"; gpucheck
sleep 4
# 1. the game's camera, running
parts 0; sleep 2; py -3 rt.py shot "out/${NAME}_game_off.png"
parts 1; sleep 2; py -3 rt.py shot "out/${NAME}_game_on.png"; sleep 1; py -3 rt.py shot "out/${NAME}_game_on2.png"
# 2. paused, towards the sun from the level's far side (motes in sunbeams), and a low view
py -3 rt.py key esc; sleep 1.5
py -3 sun_view.py ${SUNV:--20 2 600 50} | head -1; sleep 1.5
parts 0; sleep 1.5; py -3 rt.py shot "out/${NAME}_sun_off.png"
parts 1; sleep 1.5; py -3 rt.py shot "out/${NAME}_sun_on.png"
py -3 rt.py freecam take >/dev/null; py -3 rt.py freecam turn 180 -12 | tail -1; sleep 1.5
parts 0; sleep 1.5; py -3 rt.py shot "out/${NAME}_back_off.png"
parts 1; sleep 1.5; py -3 rt.py shot "out/${NAME}_back_on.png"
py -3 rt.py freecam off >/dev/null; sleep 1
# 2b. a test scorch mark where the paused game camera looks (no blast needed)
setini scorch_test 30; sleep 2; py -3 rt.py shot "out/${NAME}_tscorch_on.png"
setini scorch 0; setini embers 0; sleep 1.5; py -3 rt.py shot "out/${NAME}_tscorch_off.png"
setini scorch 1; setini embers 1; sleep 8; py -3 rt.py shot "out/${NAME}_tscorch_later.png"
setini scorch_test 0
py -3 rt.py key esc; sleep 1
grep "life:" ../../rt-sandbox/wumrt.log | tail -4
# 3. an explosion: pause on it, look at it, let the fire clear for a few seconds, pause again
if [ -z "$NOBOOM" ] && py -3 fx_watch.py "out/${NAME}_boom" --log BOOM --look ${LOOK:-150} --timeout ${WAITMAX:-300}; then
  py -3 rt.py key esc; sleep ${CLEAR:-3}; py -3 rt.py key esc; sleep 1
  py -3 rt.py shot "out/${NAME}_scorch_on.png"
  setini scorch 0; setini embers 0; sleep 1.5; py -3 rt.py shot "out/${NAME}_scorch_off.png"
  setini scorch 1; setini embers 1; sleep 1.5; py -3 rt.py shot "out/${NAME}_scorch_on2.png"
  sleep 6; py -3 rt.py shot "out/${NAME}_scorch_later.png"
  grep "life:\|BOOM" ../../rt-sandbox/wumrt.log | tail -6
fi
stopall
