#!/bin/sh
# textures -> r4: light_edge (OFF) under r4's .patch.lock: patch, build, re-patch r4's CG from fresh
# copies of the game's shaders (as stream.sh patch_cg does), duplicate guard, ini line. Everything is
# put back if a step fails.
T=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$T/../../../.." && pwd)
R=$ROOT/streams/r4
RT=$R/WormUltimateMayhem-Fixes/ray-tracing
SB=$R/rt-sandbox
[ -f "$RT/build.sh" ] || { echo "no r4"; exit 1; }
for k in $(seq 1 40); do mkdir "$R/.patch.lock" 2>/dev/null && break; sleep 15; done
[ -d "$R/.patch.lock" ] || { echo "no lock after 10 min"; exit 1; }
echo "lock $(date +%H:%M:%S)"
cd "$RT"
mkdir -p out/textures_backup_r4fix
cp patch_shaders.py rt_core.c rt.h wumrt.c out/textures_backup_r4fix/
restore() { echo "FAILED ($1) - restoring"; cp out/textures_backup_r4fix/* .; sh build.sh 2>&1 | tail -1; }
if py -3 "$T/deliver_r4_fixes.py"; then
  b=$(sh build.sh 2>&1); echo "$b" | tail -2
  if echo "$b" | grep -qi " error\|errors generated"; then
    restore build
  else
    rm -rf "$SB/CG.new" && mkdir "$SB/CG.new" && cp "$ROOT/CG/"* "$SB/CG.new/" && py -3 patch_shaders.py "$SB/CG.new" | tail -1
    dup=0; for f in "$SB/CG.new/"*.cg; do [ "$(grep -c 'float RtLight(' "$f")" -gt 1 ] && dup=1; done
    if [ $dup = 0 ] && [ "$(grep -c "abs( e ) > 6.0f" "$SB/CG.new/Landscape.cg")" -ge 1 ]; then
      rm -rf "$SB/CG.old" && mv "$SB/CG" "$SB/CG.old" && mv "$SB/CG.new" "$SB/CG" && echo "CG re-patched (old kept as CG.old)"
      grep -q '^refl_linear' "$SB/wumrt.ini" || printf 'refl_linear = 0  # textures: 1 = the sea reflection filtered bilinearly (no 4x4 blocks at scale < 1) (OFF)
' >> "$SB/wumrt.ini"
    else
      rm -rf "$SB/CG.new"; restore "CG patch/guard"
    fi
  fi
else
  echo "apply failed (anchors)"
fi
rmdir "$R/.patch.lock"; echo "unlock $(date +%H:%M:%S)"
