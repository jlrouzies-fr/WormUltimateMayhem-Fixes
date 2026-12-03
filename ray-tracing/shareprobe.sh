#!/bin/sh
# A 4K budget estimate from the RUNNING, PAUSED 480x270 sandbox game on one view, at scale 1: the
# whole frame's GPU time (frame_timer) and the tracer's passes (gpu_profile), then each part switched
# off between two baselines (ABAB): rt, shells, post, motion_blur, light_edge (+ shells = 8 and
# sun_probe_n = 2 as candidates). sharetable.py then extrapolates to rt-play (3840x2160, scale 0.25):
# the tracer's passes x4 (960x540 mask vs 480x270), every per-screen-pixel part x64 (4K vs 480x270).
# Clouds and exposure held; the ini is put back.
#     sh shareprobe.sh [OUT.txt]
cd "$(dirname "$0")"
INI=../../rt-sandbox/wumrt.ini; LOG=../../rt-sandbox/wumrt.log; OUT=${1:-out/shareprobe.txt}
cp "$INI" out/shareprobe_ini_backup
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
setini scale 1; setini frame_timer 1; setini gpu_profile 1; setini hold_drift 1
# a new line in the log after a switch: skip the window the switch fell in, take the next
next() { n0=$(grep -c "$1" "$LOG"); for k in $(seq 1 40); do [ "$(grep -c "$1" "$LOG")" -ge $((n0 + 2)) ] && break; sleep 1; done
         grep "$1" "$LOG" | tail -1 | sed "s/.*$1//"; }
measure() {
  f=$(next "frame timer: GPU "); p=$(next "GPU per pass, mean of 120 frames: ")
  echo "frame $f | tracer $p | $1"
}
{
  echo "scale 1, $(date +%H:%M)"
  measure "baseline"
  for kv in rt=0 shells=0 post=0 motion_blur=0 light_edge=0 shells=8 sun_probe_n=2; do
    k=${kv%%=*}; old=$(sed -n "s/^$k *= *\([^ #]*\).*/\1/p" "$INI"); [ -z "$old" ] && old=0
    setini "$k" "${kv#*=}"; measure "$kv (was $old)"
    setini "$k" "$old"; measure "baseline"
  done
} | tee "$OUT"
cp out/shareprobe_ini_backup "$INI"
py -3 sharetable.py "$OUT"
