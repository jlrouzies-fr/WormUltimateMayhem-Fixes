#!/bin/sh
# Test-hour batch (2026-12-02, ~5 min): gi_res = 2 with weak filled samples (gi_res_fill)
# against gi_res = 1 on the three paused Apple Core views (cost probe's, shore, the start
# worm), cloud shadows and auto exposure off: tracer GPU time 1 / 2, noise and flicker
# (stability.py) for gi_res 1, gi_res 2 fill 0.25 and gi_res 2 fill 1 (yesterday's behaviour);
# lag (lag.py) on view 1; still sheets of views 1 and 3. Leaves the game stopped and the ini as
# it was.     sh gires_probe3.sh [OUTDIR]
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini
OUT=${1:-out/gires3}
mkdir -p "$OUT"
cp "$INI" out/gires3_ini_backup
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
setini gi_res 1; setini gi_res_fill 0.25; setini primary trace; setini cloud_shadows 0; setini auto_exposure 0; setini hide_hud 1
out=$(LEVEL="Apple Core" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/gires3_ini_backup "$INI"; exit 3; fi
sleep 22
py -3 rt.py key esc; sleep 2
take=$(py -3 rt.py freecam take)
START=$(echo "$take" | sed -n 's/.*freecam set \([-0-9. ]*\).*/\1/p' | tail -1)
D=$(echo "$take" | sed -n 's/.*centre distance \([-0-9.]*\).*/\1/p' | tail -1)
D=${D:-120}
py -3 rt.py freecam set $START >/dev/null
CLOSE=$(py -3 rt.py freecam move 0 0 $(py -3 -c "print(round(0.45 * $D, 2))") | sed -n 's/.*freecam set \([-0-9. ]*\).*/\1/p' | tail -1)
echo "worm view: $CLOSE"
cost() { sleep 5; echo "  $1: $(py -3 rt.py rtstat 2 | grep 'cost per frame' | sed 's/.*trace (GPU) //')"; }
stab() { sleep 5; py -3 stability.py "$1" 2>&1 | tail -1 | sed 's/^/  /'; }
n=0
for VIEW in ${VIEWS:-"-120.62 136.89 320.27 -135.00 -22.00"} "$CLOSE"; do
  n=$((n + 1))
  py -3 rt.py freecam set $VIEW >/dev/null
  echo "== view $n: $VIEW  $(date +%T)"
  setini gi_res 1; cost "gi_res 1"
  setini gi_res 2; cost "gi_res 2"
  setini gi_res 1; stab "view $n gi_res 1"
  setini gi_res 2; setini gi_res_fill 0.25; stab "view $n gi_res 2 fill 0.25"
  setini gi_res_fill 1; stab "view $n gi_res 2 fill 1"
  setini gi_res_fill 0.25
  if [ $n = 1 ]; then
    setini gi_res 1; sleep 4; py -3 lag.py "gi_res 1" | sed 's/^/  /'
    setini gi_res 2; sleep 4; py -3 lag.py "gi_res 2 fill 0.25" | sed 's/^/  /'
  fi
  setini gi_res 1
  if [ $n != 2 ]; then py -3 bisect_view.py "$OUT/gires_fill_view$n.png" gi_res=2,gi_res_fill=0.25; fi
done
grep -E "gi_res|error" ../../rt-sandbox/wumrt.log | tail -3
py -3 rt.py freecam off >/dev/null
py -3 sandbox.py stop >/dev/null 2>&1
cp out/gires3_ini_backup "$INI"
echo "done $(date +%T)"
