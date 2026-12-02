#!/bin/sh
# Test hour 2026-12-02: wait until the slot is GIVEN to fx-light, take it, run the life batch
# (Apple Core by day + a short wait for a blast; Grave Danger by night only if time allows),
# stop the game, give the slot. Hard limit: everything stops by 13:08.
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini
setini() {
  if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi
}
secs_to() { echo $(( $(date -d "$1" +%s) - $(date +%s) )); }
finish() { py -3 sandbox.py stop >/dev/null 2>&1; echo "game stopped $(date +%T)"; sh stream.sh slot give 2>&1 | tail -1
  setini cloud_shadows 0.6; setini auto_exposure 0.4; echo "finished $(date +%T)"; }
while :; do
  s=$(sh stream.sh slot 2>&1)
  if echo "$s" | grep -q "given to fx-light"; then break; fi
  [ $(secs_to 13:02) -gt 0 ] || { echo "slot never came before 13:02 $(date +%T)"; echo "$s"; exit 3; }
  sleep 5
done
sh stream.sh slot take fx-light 10 || exit 3
echo "slot taken $(date +%T)"
T0=$(date +%s)
# the deadline guard: whatever is running, the game stops and the slot goes at 13:08
( n=$(secs_to 13:08); [ $n -gt 0 ] && sleep $n; if [ ! -f out/hour_done ]; then echo "DEADLINE 13:08 hit"; py -3 sandbox.py stop >/dev/null 2>&1; sh stream.sh slot give >/dev/null 2>&1; fi ) &
rm -f out/hour_done
setini cloud_shadows 0; setini auto_exposure 0          # steady comparisons (hold_drift is not merged)
w=$(secs_to 13:04); [ $w -gt 90 ] && w=90; [ $w -lt 20 ] && w=20
NOSLOT=1 KEEP=1 LEVEL="Apple Core" WAITMAX=$w CLEAR=3 sh life_test.sh hday
used=$(( $(date +%s) - T0 ))
if [ $used -lt 330 ] && [ $(secs_to 13:04) -gt 120 ]; then
  NOSLOT=1 KEEP=1 NOBOOM=1 LEVEL="Grave Danger" sh life_test.sh hnight
else
  echo "no time for the night level (used ${used}s)"
fi
touch out/hour_done
finish
