"""
Compare a sun-ray setting off vs on from sunpair.sh's captures: PREFIX_still_off/on_NNN.png (a burst
of consecutive frames on one paused view) and PREFIX_pan_off/on_NNN.png (the same stepped free-camera
orbit, one shot per step).

    python sunburst.py PREFIX

Still: frame-to-frame change (all pixels, and at picture edges, where shadow edges are), share of
pixels whose brightness wanders (temporal std > 3 and > 6 of 255), and PREFIX_still_map.png: first
frame off | first frame on | where it wanders (red = only on, green = only off, yellow = both).
Pan: whether the two runs took the same path (step 0 must match), the mean difference per step,
and PREFIX_pan_strip.png: steps 0, 1/3, 2/3, last; off on top, on below.
"""
import glob
import sys

import numpy as np
from PIL import Image


def load(pattern):
    files = sorted(glob.glob(pattern))
    return files, (np.stack([np.asarray(Image.open(f).convert("L"), np.float32) for f in files]) if files else None)


def main():
    pre = sys.argv[1]
    std = {}
    for v in ("off", "on"):
        files, a = load(f"{pre}_still_{v}_*.png")
        if a is None or len(a) < 3:
            print(f"still {v}: no burst"); continue
        d = np.abs(np.diff(a, axis=0))
        gy, gx = np.gradient(a.mean(0))
        edge = np.hypot(gx, gy) > 12
        s = a.std(0)
        std[v] = (s, files[0])
        print(f"still {v:3s} ({len(a)} frames): frame-to-frame change {d.mean():.3f}, at edges {d.mean(0)[edge].mean():.3f}"
              f" ({edge.mean() * 100:.1f}% px); px wandering std>3 {(s > 3).mean() * 100:.2f}%, std>6 {(s > 6).mean() * 100:.2f}%")
    if len(std) == 2:
        s0, s1 = std["off"][0], std["on"][0]
        m = np.clip(np.stack([s1 * 25, s0 * 25, np.zeros_like(s0)], -1), 0, 255).astype(np.uint8)
        f0, f1 = Image.open(std["off"][1]).convert("RGB"), Image.open(std["on"][1]).convert("RGB")
        w, h = f0.size
        sheet = Image.new("RGB", (w * 3, h))
        sheet.paste(f0, (0, 0)); sheet.paste(f1, (w, 0)); sheet.paste(Image.fromarray(m), (2 * w, 0))
        sheet.resize((w * 6, h * 2), Image.NEAREST).save(f"{pre}_still_map.png")
        print(f"map: {pre}_still_map.png")
    fo, po = load(f"{pre}_pan_off_*.png")
    fn, pn = load(f"{pre}_pan_on_*.png")
    if po is not None and pn is not None:
        n = min(len(po), len(pn))
        diff = np.abs(po[:n] - pn[:n]).mean((1, 2))
        same = diff[0] < 3.0
        print(f"pan: {n} steps; step 0 difference {diff[0]:.2f} -> {'same path' if same else 'NOT the same view: not comparable'}")
        print("pan: mean |off - on| per step:", " ".join(f"{x:.1f}" for x in diff))
        idx = [0, n // 3, 2 * n // 3, n - 1]
        w, h = Image.open(fo[0]).size
        strip = Image.new("RGB", (w * len(idx), h * 2))
        for j, i in enumerate(idx):
            strip.paste(Image.open(fo[i]).convert("RGB"), (j * w, 0))
            strip.paste(Image.open(fn[i]).convert("RGB"), (j * w, h))
        strip.save(f"{pre}_pan_strip.png")
        print(f"strip: {pre}_pan_strip.png (off on top, on below)")


if __name__ == "__main__":
    main()
