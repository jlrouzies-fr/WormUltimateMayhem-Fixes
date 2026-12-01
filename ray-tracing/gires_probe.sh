#!/bin/sh
# gi_res = 1 vs 2 (sky and bounce rays at a quarter of the pixels): tracer GPU time (rt.py
# rtstat, alternating so drift in other GPU load cancels), BVH steps per pixel
# (primary_check.py), noise and flicker of the indirect light (stability.py) and labelled
# picture sheets (bisect_view.py) on three paused Apple Core views: the cost probe's (rock,
# grass edges), the shore (sea, cliff) and a close-up of the worm the match starts on.
# Leaves the game stopped and the ini as it was.
#     sh gires_probe.sh [OUTDIR]
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini
LOG=../../rt-sandbox/wumrt.log
OUT=${1:-out/gires}
mkdir -p "$OUT"
cp "$INI" out/gires_ini_backup
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
orig() { sed -n "s/^$1 *= *\([-0-9.]*\).*/\1/p" out/gires_ini_backup; }
setini gi_res 1; setini primary trace
out=$(LEVEL="Apple Core" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/gires_ini_backup "$INI"; exit 3; fi
sleep 10
py -3 rt.py key esc; sleep 2
take=$(py -3 rt.py freecam take)
START=$(echo "$take" | sed -n 's/.*freecam set \([-0-9. ]*\).*/\1/p' | tail -1)
D=$(echo "$take" | sed -n 's/.*centre distance \([-0-9.]*\).*/\1/p' | tail -1)
D=${D:-120}
py -3 rt.py freecam set $START >/dev/null
CLOSE=$(py -3 rt.py freecam move 0 0 $(py -3 -c "print(round(0.7 * $D, 2))") | sed -n 's/.*freecam set \([-0-9. ]*\).*/\1/p' | tail -1)
echo "worm close-up: $CLOSE (start $START, centre distance $D)"
cost() { sleep 6; echo "$1: $(py -3 rt.py rtstat 3 | grep 'cost per frame' | sed 's/.*trace (GPU) //')"; }
setini hide_hud 1
n=0
for VIEW in "-120.62 136.89 320.27 -135.00 -22.00" "704.05 90.08 -270.53 -145.00 -4.97" "$CLOSE"; do
  n=$((n + 1))
  py -3 rt.py freecam set $VIEW >/dev/null
  echo "== view $n: $VIEW"
  for r in 1 2 1 2; do setini gi_res $r; cost "gi_res $r (gi_rate $(sed -n 's/^gi_rate *= *\([0-9]*\).*/\1/p' "$INI"))"; done
  if [ $n = 1 ]; then
    setini gi_rate 1
    for r in 1 2 1 2; do setini gi_res $r; cost "gi_res $r, gi_rate 1"; done
    setini gi_res 2; setini primary depth; cost "gi_res 2, gi_rate 1, primary depth"
    setini primary trace
    setini gi_rate "$(orig gi_rate)"
  fi
  for r in 1 2; do
    setini gi_res $r; sleep 5
    py -3 primary_check.py dump "gires_v${n}_r$r" | sed 's/^/  /'
    py -3 stability.py "view $n gi_res $r" 2>&1 | tail -2 | sed 's/^/  /'
  done
  setini gi_res 1
  setini cloud_shadows 0
  py -3 bisect_view.py "$OUT/gires_view$n.png" gi_res=2 gi_res=2,primary=depth
  if [ $n = 3 ]; then py -3 bisect_view.py "$OUT/gires_view${n}_crop.png" 160 68 320 158 gi_res=2; fi
  if [ $n = 1 ]; then py -3 bisect_view.py "$OUT/gires_view${n}_crop.png" 200 90 360 180 gi_res=2; fi
  setini cloud_shadows "$(orig cloud_shadows)"
done
grep -E "gi_res|fill pass|error" "$LOG" | tail -6
py -3 rt.py freecam off >/dev/null
py -3 sandbox.py stop >/dev/null 2>&1
cp out/gires_ini_backup "$INI"
