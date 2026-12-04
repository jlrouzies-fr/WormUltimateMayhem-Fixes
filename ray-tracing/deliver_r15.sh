#!/bin/sh
# textures -> r14 (round 15): hold (deliver_r15_hold.py) + shell_sea/caustics (deliver_r15_sea.py) under
# r14's .patch.lock: patch, build, re-patch r14's CG from fresh game shaders, duplicate guard, offline Cg
# compile of Landscape.cg with the game's cg.dll, ini line. Everything put back if a step fails.
T=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$T/../../../.." && pwd)
R=$ROOT/streams/r14
RT=$R/WormUltimateMayhem-Fixes/ray-tracing
SB=$R/rt-sandbox
CGC=$T/cgcheck/cgcheck.exe
[ -f "$RT/build.sh" ] || { echo "no r14"; exit 1; }
for k in $(seq 1 40); do mkdir "$R/.patch.lock" 2>/dev/null && break; sleep 15; done
[ -d "$R/.patch.lock" ] || { echo "no lock after 10 min"; exit 1; }
echo "lock $(date +%H:%M:%S)"
cd "$RT"
mkdir -p out/textures_backup_r15
cp patch_shaders.py wumrt.c life.c out/textures_backup_r15/
restore() { echo "FAILED ($1) - restoring"; cp out/textures_backup_r15/* .; sh build.sh 2>&1 | tail -1; }
if py -3 "$T/deliver_r15_hold.py" && py -3 "$T/deliver_r15_sea.py"; then
  b=$(sh build.sh 2>&1); echo "$b" | tail -2
  if echo "$b" | grep -qi " error\|errors generated"; then
    restore build
  else
    rm -rf "$SB/CG.new" && mkdir "$SB/CG.new" && cp "$ROOT/CG/"* "$SB/CG.new/" && py -3 patch_shaders.py "$SB/CG.new" | tail -1
    dup=0; for f in "$SB/CG.new/"*.cg; do [ "$(grep -c 'float RtLight(' "$f")" -gt 1 ] && dup=1; done
    L=$(cygpath -w "$SB/CG.new/Landscape.cg"); D=$(cygpath -w "$SB/cg.dll")
    cc=$("$CGC" "$D" "$L" gp4fp LandscapeFragmentMain HeightMapFragmentMain; "$CGC" "$D" "$L" gp4vp LandscapeVertexMain HeightMapVertexMain); echo "$cc"
    if [ $dup = 0 ] && [ "$(grep -c rtSeaFoot "$SB/CG.new/Landscape.cg")" -ge 1 ] && ! echo "$cc" | grep -q FAILED; then
      rm -rf "$SB/CG.old" && mv "$SB/CG" "$SB/CG.old" && mv "$SB/CG.new" "$SB/CG" && echo "CG re-patched (old kept as CG.old)"
      grep -q "^shell_sea" "$SB/wumrt.ini" || echo "shell_sea = 0      # textures r15: no grass shell blades under the sea (they showed through the water, cyan) (OFF)" >> "$SB/wumrt.ini"
    else
      rm -rf "$SB/CG.new"; restore "CG patch/guard/compile"
    fi
  fi
else
  echo "apply failed (anchors)"; cp out/textures_backup_r15/* .
fi
rmdir "$R/.patch.lock"; echo "unlock $(date +%H:%M:%S)"
