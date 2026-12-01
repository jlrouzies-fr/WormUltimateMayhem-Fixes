#!/bin/sh
# primary = trace vs primary = depth (camera-ray hits from a raster pass): tracer GPU time
# (rt.py rtstat, alternating trace / depth so drift in other GPU load cancels), BVH steps per
# pixel and where the hits differ (primary_check.py), and a labelled picture sheet per view
# (bisect_view.py). Two paused free-camera views on Apple Core: the cost probe's view and the
# shore (the sea). Leaves the game stopped and the ini as it was.
#     sh primary_probe.sh [OUTDIR]
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini
LOG=../../rt-sandbox/wumrt.log
OUT=${1:-out}
mkdir -p "$OUT"
cp "$INI" out/primary_ini_backup
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
setini primary trace
out=$(LEVEL="Apple Core" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/primary_ini_backup "$INI"; exit 3; fi
sleep 10
py -3 rt.py key esc; sleep 2
cost() { sleep 6; echo "primary $1: $(py -3 rt.py rtstat 3 | grep 'cost per frame')"; }
n=0
for VIEW in "-120.62 136.89 320.27 -135.00 -22.00" "704.05 90.08 -270.53 -145.00 -4.97"; do
  n=$((n + 1))
  py -3 rt.py freecam set $VIEW >/dev/null
  echo "== view $n: $VIEW"
  for p in trace depth trace depth; do setini primary $p; cost $p; done
  setini primary trace; sleep 4; py -3 primary_check.py dump "v${n}_trace"
  setini primary depth; sleep 4; py -3 primary_check.py dump "v${n}_depth"
  py -3 primary_check.py compare "v${n}_trace" "v${n}_depth"
  setini primary trace
  py -3 bisect_view.py "$OUT/primary_view$n.png" primary=depth
done
grep -E "primary = depth|primary =|error" "$LOG" | tail -8
py -3 rt.py freecam off >/dev/null
py -3 sandbox.py stop >/dev/null 2>&1
cp out/primary_ini_backup "$INI"
