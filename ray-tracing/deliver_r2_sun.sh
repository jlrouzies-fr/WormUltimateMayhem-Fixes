#!/bin/sh
# textures -> r2: sun_probe_n (OFF) + sunpair.sh / sunburst.py, under r2's .patch.lock, built there;
# put back as it was if the build fails. Usage: sh deliver_r2_sun.sh
T=$(cd "$(dirname "$0")" && pwd)
R=$T/../../../r2
RT=$R/WormUltimateMayhem-Fixes/ray-tracing
[ -f "$RT/build.sh" ] || { echo "no r2"; exit 1; }
for k in $(seq 1 40); do mkdir "$R/.patch.lock" 2>/dev/null && break; sleep 15; done
[ -d "$R/.patch.lock" ] || { echo "no lock after 10 min"; exit 1; }
echo "lock $(date +%H:%M:%S)"
cd "$RT"
mkdir -p out/textures_backup_r2
cp wumrt_trace.comp rt_core.c rt.h wumrt.c out/textures_backup_r2/
if py -3 "$T/deliver_r2_sunprobe_n.py"; then
  cp "$T/sunpair.sh" "$T/sunburst.py" .
  b=$(sh build.sh 2>&1); echo "$b" | tail -2
  if echo "$b" | grep -qi " error\|errors generated"; then
    echo "BUILD FAILED - restoring"; cp out/textures_backup_r2/* .; rm -f sunpair.sh sunburst.py; sh build.sh 2>&1 | tail -1
  else
    grep -q "^sun_probe_n" ../../rt-sandbox/wumrt.ini || printf 'sun_probe_n = 0  # textures: 2 = two sun probe rays instead of four in plain sun/shade (OFF)\n' >> ../../rt-sandbox/wumrt.ini
    grep -ac "sun_probe_n" ../../rt-sandbox/wumrt_core.dll | sed 's/^/dll has sun_probe_n: /'
  fi
else
  echo "apply failed (anchors)"
fi
rmdir "$R/.patch.lock"; echo "unlock $(date +%H:%M:%S)"
