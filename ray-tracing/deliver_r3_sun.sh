#!/bin/sh
# textures -> r3: sun_probe_guard + gi_reach (OFF) + sunpair.sh / sunburst.py, under r3's .patch.lock, built there;
# put back as it was if the build fails. Usage: sh deliver_r2_sun.sh
T=$(cd "$(dirname "$0")" && pwd)
R=$T/../../../r3
RT=$R/WormUltimateMayhem-Fixes/ray-tracing
[ -f "$RT/build.sh" ] || { echo "no r3"; exit 1; }
for k in $(seq 1 40); do mkdir "$R/.patch.lock" 2>/dev/null && break; sleep 15; done
[ -d "$R/.patch.lock" ] || { echo "no lock after 10 min"; exit 1; }
echo "lock $(date +%H:%M:%S)"
cd "$RT"
mkdir -p out/textures_backup_r3
cp wumrt_trace.comp rt_core.c rt.h wumrt.c out/textures_backup_r3/
if py -3 "$T/deliver_r3_sun_sky.py"; then
  cp "$T/sunpair.sh" "$T/sunburst.py" .
  b=$(sh build.sh 2>&1); echo "$b" | tail -2
  if echo "$b" | grep -qi " error\|errors generated"; then
    echo "BUILD FAILED - restoring"; cp out/textures_backup_r3/* .; sh build.sh 2>&1 | tail -1
  else
    grep -q "^sun_probe_guard" ../../rt-sandbox/wumrt.ini || printf 'sun_probe_guard = 0  # textures: 1 = sun_probe_n shortcut only where last frame was uniform (OFF)\n' >> ../../rt-sandbox/wumrt.ini
    grep -q "^gi_reach" ../../rt-sandbox/wumrt.ini || printf 'gi_reach = 0  # textures: R = sky rays in GI mode stop at R units, farther counts as open sky (0 = unlimited, OFF)\n' >> ../../rt-sandbox/wumrt.ini
    grep -ac "gi_reach" ../../rt-sandbox/wumrt_core.dll | sed "s/^/dll has gi_reach: /"
  fi
else
  echo "apply failed (anchors)"
fi
rmdir "$R/.patch.lock"; echo "unlock $(date +%H:%M:%S)"
