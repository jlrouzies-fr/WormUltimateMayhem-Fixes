#!/bin/sh
# gi_res = 2 made steady: noise and flicker of the indirect light (stability.py) for gi_res 1
# and for gi_res 2 at several weights of the filled-in values in the temporal pass
# (gi_res_fill), tracer GPU time 1 / 2 alternated, on the three paused Apple Core views of
# gires_probe.sh, with cloud shadows and auto exposure off (nothing else moves); then a panning
# strip per view (pan_strip.py). Leaves the game stopped and the ini as it was.
#     sh gires_probe2.sh [OUTDIR] [FILLS]
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini
OUT=${1:-out/gires2}
FILLS=${2:-"1 0.25 0.1 0"}
mkdir -p "$OUT"
cp "$INI" out/gires2_ini_backup
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
setini gi_res 1; setini primary trace; setini cloud_shadows 0; setini auto_exposure 0; setini hide_hud 1
out=$(LEVEL="Apple Core" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/gires2_ini_backup "$INI"; exit 3; fi
sleep 10
py -3 rt.py key esc; sleep 2
take=$(py -3 rt.py freecam take)
START=$(echo "$take" | sed -n 's/.*freecam set \([-0-9. ]*\).*/\1/p' | tail -1)
D=$(echo "$take" | sed -n 's/.*centre distance \([-0-9.]*\).*/\1/p' | tail -1)
D=${D:-120}
py -3 rt.py freecam set $START >/dev/null
CLOSE=$(py -3 rt.py freecam move 0 0 $(py -3 -c "print(round(0.45 * $D, 2))") | sed -n 's/.*freecam set \([-0-9. ]*\).*/\1/p' | tail -1)
echo "worm view: $CLOSE (start $START, centre distance $D)"
cost() { sleep 6; echo "  $1: $(py -3 rt.py rtstat 3 | grep 'cost per frame' | sed 's/.*trace (GPU) //')"; }
n=0
for VIEW in "-120.62 136.89 320.27 -135.00 -22.00" "704.05 90.08 -270.53 -145.00 -4.97" "$CLOSE"; do
  n=$((n + 1))
  py -3 rt.py freecam set $VIEW >/dev/null
  echo "== view $n: $VIEW"
  for r in 1 2 1 2; do setini gi_res $r; cost "gi_res $r"; done
  setini gi_res 1; sleep 6
  py -3 stability.py "view $n gi_res 1" 2>&1 | tail -1 | sed 's/^/  /'
  setini gi_res 2
  for f in $FILLS; do
    setini gi_res_fill $f; sleep 6
    py -3 stability.py "view $n gi_res 2 fill $f" 2>&1 | tail -1 | sed 's/^/  /'
  done
  if [ $n = 1 ]; then
    setini gi_res 1; sleep 6; py -3 lag.py "gi_res 1" | sed 's/^/  /'
    setini gi_res 2
    for f in $FILLS; do setini gi_res_fill $f; sleep 6; py -3 lag.py "gi_res 2 fill $f" | sed 's/^/  /'; done
  fi
  setini gi_res 1
  py -3 pan_strip.py "$OUT/pan_view$n.png" 5 3 0 gi_res=2,gi_res_fill=0.25 gi_res=2,gi_res_fill=0
  py -3 bisect_view.py "$OUT/still_view$n.png" gi_res=2,gi_res_fill=0.25 gi_res=2,gi_res_fill=0
done
grep -E "gi_res|error" ../../rt-sandbox/wumrt.log | tail -4
py -3 rt.py freecam off >/dev/null
py -3 sandbox.py stop >/dev/null 2>&1
cp out/gires2_ini_backup "$INI"
