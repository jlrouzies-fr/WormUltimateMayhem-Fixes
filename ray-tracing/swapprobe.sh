#!/bin/sh
# Worm close-up on a quiet GPU, then a forced recompile of the trace kernel (as a kit swap with
# different shaders does) and per-second tracer samples after it. Leaves the game stopped, ini and shader restored.
cd "$(dirname "$0")"
SB=../../rt-sandbox; INI=$SB/wumrt.ini; LOG=$SB/wumrt.log
cp "$INI" out/swap_ini_backup; cp "$SB/wumrt_trace.comp" out/swap_trace_backup.comp
cp ../../../../rt-sandbox/wumrt.ini "$INI"
out=$(LEVEL="Apple Core" sh go.sh 2>&1); echo "$out" | grep -E "pop-up|BUSY|POPPED"
if echo "$out" | grep -q "BUSY\|POPPED"; then cp out/swap_ini_backup "$INI"; exit 3; fi
sleep 8
py -3 rt.py freecam take >/dev/null; py -3 rt.py freecam move 0 0 135 >/dev/null; sleep 1; py -3 rt.py key esc; sleep 4
for s in 1 2 3; do echo "quiet close-up: $(py -3 rt.py rtstat 2 | grep -E 'cost per frame|mask produced' | tr '\n' ' ' | cut -c1-230)"; done
echo "// swapprobe $(date +%s)" >> "$SB/wumrt_trace.comp"
py -3 rt.py reload 2>&1 | grep -v "^ *$" | head -3
for s in 1 2 3 4 5 6 8 10; do sleep 1; echo "  after recompile +${s}s: $(py -3 rt.py rtstat 0 | grep -E 'cost per frame|mask produced' | tr '\n' ' ' | cut -c1-230)"; done
grep -E "wumrt_trace.comp|compute programs" "$LOG" | tail -3
cp out/swap_trace_backup.comp "$SB/wumrt_trace.comp"; py -3 rt.py reload >/dev/null 2>&1
py -3 rt.py freecam off >/dev/null; py -3 sandbox.py stop >/dev/null 2>&1
cp out/swap_ini_backup "$INI"
