#!/bin/sh
# A sun-ray setting off vs on, on one daytime view with a sharp sun edge, in a running PAUSED game:
# a 30-frame still burst and a 24-step free-camera orbit (1 degree per step, a fixed wait, one shot
# each), the same for both, then sunburst.py's numbers and pictures. Clouds and exposure are held
# (hold_drift = 1) and the ini is put back at the end.
#     sh sunpair.sh "X Y Z YAW PITCH" NAME=VALUE[,NAME=VALUE] PREFIX
#     e.g.  sh sunpair.sh "$POSE" sun_probe_n=2 out/sunn
#           EXTRA=scale=0.25 sh sunpair.sh "$POSE" sun_probe_n=2,sun_probe_guard=1 out/sunng25
# (the NAME=VALUE list is the "on" setting; "off" sets each of those NAMEs to 0. EXTRA=NAME=VALUE[,...]
# is set for both runs: scale=0.25 at 480x270 gives rt-play's 4:1 screen-to-mask ratio at 4K.)
cd "$(dirname "$0")"
POSE=$1; ON=$2; PRE=${3:-out/sunpair}
INI=../../rt-sandbox/wumrt.ini
cp "$INI" "$PRE.ini_backup"
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
apply() { for kv in $(echo "$1" | tr ',' ' '); do setini "${kv%%=*}" "${2:-${kv#*=}}"; done; }
setini hold_drift 1
[ -n "$EXTRA" ] && apply "$EXTRA"
for v in off on; do
  if [ $v = off ]; then apply "$ON" 0; else apply "$ON"; fi
  py -3 rt.py freecam set $POSE >/dev/null; sleep 6          # the ini is read once a second; let the light settle
  py -3 rt.py burst 30 "${PRE}_still_$v" | tail -1
  py -3 rt.py freecam set $POSE >/dev/null; sleep 4
  for k in $(seq 0 23); do
    [ $k -gt 0 ] && py -3 rt.py freecam orbit 1 0 >/dev/null
    sleep 0.15
    py -3 rt.py shot "$(printf '%s_pan_%s_%03d.png' "$PRE" "$v" "$k")" >/dev/null 2>&1
  done
done
cp "$PRE.ini_backup" "$INI"
py -3 sunburst.py "$PRE"
