#!/bin/sh
# Which recent feature makes main's tracer slow: one paused free-camera view (LEVEL, default Apple
# Core), main's ini, 480x270; each feature off between two baselines; then the frames right after
# live swaps (reload-core, cg-reload, reload) sampled every second. Leaves the game stopped, ini restored.
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini
LOG=../../rt-sandbox/wumrt.log
cp "$INI" out/bisect_ini_backup
cp ../../../../rt-sandbox/wumrt.ini "$INI"
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
VIEW=${VIEW:-"-120.62 136.89 320.27 -135.00 -22.00"}
setini frame_timer 1
out=$(LEVEL="${LEVEL:-Apple Core}" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/bisect_ini_backup "$INI"; exit 3; fi
sleep 10
if [ -n "$WORM" ]; then           # close-up on the active worm, as review's poses
  py -3 rt.py freecam take >/dev/null; py -3 rt.py freecam move 0 0 ${WORM} >/dev/null; sleep 1
  py -3 rt.py key esc; sleep 2; py -3 rt.py shot "out/bisect_worm_${LEVEL:-apple}.png" >/dev/null 2>&1
else
  py -3 rt.py key esc; sleep 2
  py -3 rt.py freecam set $VIEW >/dev/null
fi
measure() {
  sleep 5
  tr=$(py -3 rt.py rtstat 2 | grep 'cost per frame' | sed 's/.*dispatch (CPU)/dispatch (CPU)/')
  ft=$(grep "frame timer: GPU" "$LOG" | tail -1 | sed 's/.*frame timer: GPU //; s/ (60 frames.*//')
  echo "$tr | frame $ft | $1"
}
measure "baseline (main's ini)"
for kv in ${KV:-"round_casters 0" "round 0"} "cloud_shadows 0" "gi_rate 1" "fx 0" "round_casters 0" "atmos 0" "water_style 0" "grass_wind 0" "grade_levels 0"; do
  set -- $kv; old=$(sed -n "s/^$1 *= *\([^ ]*\).*/\1/p" "$INI")
  [ -z "$old" ] && { echo "(no $1 in the ini)"; continue; }
  setini "$1" "$2"; measure "$1 = $2 (was $old)"; setini "$1" "$old"; measure "baseline"
done
for sw in reload-core cg-reload reload; do
  py -3 rt.py $sw >/dev/null 2>&1
  for s in 1 2 3 4 5 6 8 10; do sleep 1; echo "  ${sw} +${s}s: $(py -3 rt.py rtstat 0 | grep 'cost per frame' | sed 's/.*dispatch (CPU)/dispatch (CPU)/')"; done
done
grep -i "error\|fail\|timeout" "$LOG" | grep -v "error 0" | tail -5
py -3 rt.py freecam off >/dev/null
py -3 sandbox.py stop >/dev/null 2>&1
cp out/bisect_ini_backup "$INI"
