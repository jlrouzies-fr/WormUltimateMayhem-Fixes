"""
4K budget table from shareprobe.sh's output (480x270, scale 1, ABAB).

    python sharetable.py out/shareprobe.txt

Each switched-off part costs the mean of the two baselines around it minus the frame with it off.
Extrapolated to rt-play (3840x2160 at scale 0.25): the tracer's own passes x4 (a 960x540 mask
instead of 480x270), everything drawn per screen pixel x64. RtLight (the tracer's light read in the
game's shaders) = what rt = 0 saves minus the tracer's passes. Fixed costs that do not grow with
pixels are scaled too, so the screen parts are an upper bound.
"""
import re
import sys

rows = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    m = re.match(r"frame ([\d.]+) ms per frame, fastest ([\d.]+) ms.*\| tracer (.*)\| (.*)", line.strip())
    if not m:
        continue
    tot = re.search(r"total ([\d.]+) ms", m.group(3))
    rows.append((m.group(4).strip(), float(m.group(1)), float(m.group(2)), float(tot.group(1)) if tot else 0.0))
if not rows:
    sys.exit("no measurements found")
base = [r for r in rows if r[0] == "baseline"]
F = sum(r[1] for r in base) / len(base)
Fmin = sum(r[2] for r in base) / len(base)
Tp = sum(r[3] for r in base) / len(base)
cost = {}
for i, r in enumerate(rows):
    if r[0] == "baseline" or i == 0 or i + 1 >= len(rows):
        continue
    b = (rows[i - 1][1] + rows[i + 1][1]) / 2
    cost[r[0].split(" ")[0]] = b - r[1]
print(f"480x270 scale 1: frame {F:.2f} ms (fastest {Fmin:.2f}), tracer passes {Tp:.2f} ms")
print("ESTIMATE, scaled from 480x270 (not measured at 4K; nothing is switched on or off because of it)")
print("part                       480x270 ms   x     4K estimate ms")
lines = [("tracer passes (mask)", Tp, 4)]
rt = cost.get("rt=0")
if rt is not None:
    lines.append(("RtLight in game shaders", max(rt - Tp, 0.0), 64))
screen = 0.0
for k, name in (("shells=0", "shells (16 layers)"), ("post=0", "post (hdr/bloom/grade)"), ("motion_blur=0", "motion blur"), ("light_edge=0", "light_edge")):
    if k in cost:
        lines.append((name, cost[k], 64)); screen += cost[k]
rest = F - Tp - (max(rt - Tp, 0.0) if rt is not None else 0.0) - screen
lines.append(("rest (game's own drawing)", max(rest, 0.0), 64))
total = 0.0
for name, ms, k in lines:
    total += ms * k
    print(f"{name:26s} {ms:8.2f}   x{k:<3d} {ms * k:10.1f}")
print(f"{'total':26s} {F:8.2f}         {total:10.1f}   (~{1000 / max(total, 1e-6):.0f} fps if GPU-bound)")
for k in ("shells=8", "sun_probe_n=2"):
    if k in cost:
        f = 4 if k.startswith("sun") else 64
        print(f"candidate {k:14s} saves {cost[k]:6.2f} ms here -> ~{cost[k] * f:.1f} ms at 4K ({100 * cost[k] * f / max(total, 1e-6):.0f}%)")
