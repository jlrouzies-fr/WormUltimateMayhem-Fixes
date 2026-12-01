#!/bin/sh
# 1K vs 2K terrain colour maps on screen: for each set (installed into this copy's folder, packed),
# each level: 480x270 (the only size allowed), HUD hidden, free camera right above the ground near
# the active worm, two shots + the game's memory. Restores the ini and the 1K set at the end.
cd "$(dirname "$0")"
SB=../../rt-sandbox; INI=$SB/wumrt.ini; CFG=$SB/Default.cfg; DST=$SB/wumrt_textures
VPY=D:/AI-Upscale/venv-restyle/Scripts/python.exe
cp "$INI" out/j2k_ini_backup
setini() { if grep -q "^$1 *=" "$INI"; then sed -i "s/^$1 *=.*/$1 = $2/" "$INI"; else echo "$1 = $2" >> "$INI"; fi; }
cp ../../../../rt-sandbox/wumrt.ini "$INI"; setini hide_hud 1
for set in 1k 2k; do
  if [ $set = 2k ]; then $VPY -I film_textures.py install out/tex_mid --to "$DST" | tail -1
  else $VPY -I film_textures.py install out/tex_mid --no2k --to "$DST" | tail -1; fi
  py -3 texpack.py "$DST" --normals | tail -1
  for lv in "Apple Core" "Grave Danger"; do
    tag=$(echo "$lv" | tr -d ' ' | tr A-Z a-z)_$set
    out=$(LEVEL="$lv" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
    echo "$out" | grep -q "BUSY\|POPPED" && continue
    sleep 14
    py -3 rt.py freecam take | head -1; py -3 rt.py freecam move 0 0 100 >/dev/null; py -3 rt.py freecam turn 0 -40 >/dev/null
    py -3 rt.py key esc; sleep 6
    py -3 rt.py shot "out/j2k_${tag}_a.png" >/dev/null 2>&1
    py -3 rt.py freecam move 0 -25 15 >/dev/null; sleep 4
    py -3 rt.py shot "out/j2k_${tag}_b.png" >/dev/null 2>&1
    py -3 texmem.py mem "j2k $tag" | tail -1
    grep "replacement textures loaded" $SB/wumrt.log | tail -1 | sed 's/.*rt: //'
    py -3 rt.py freecam off >/dev/null; py -3 sandbox.py stop >/dev/null 2>&1
    powershell -NoProfile -Command "(Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='nvlddmkm'} -MaxEvents 1).TimeCreated" | grep -v "^$"
  done
done
cp out/j2k_ini_backup "$INI"
$VPY -I film_textures.py install out/tex_mid --no2k --to "$DST" | tail -1; py -3 texpack.py "$DST" --normals | tail -1
