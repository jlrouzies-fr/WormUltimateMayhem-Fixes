"""
Smoke flicker check on a burst of consecutive frames (python rt.py burst N PREFIX).

    python flicker.py PREFIX N [LABEL] [--dark]

--dark: the game's smoke is dark purple-grey on some levels (Dragon by day: ~(60,50,66)..(92,90,97)):
count dark, low-saturation, blue >= green pixels instead of bright pale ones.
Also reports one-frame VIEW CHANGES (a frame unlike both neighbours while they match each other):
the whole picture swaps for a frame (another camera), which hides smoke too but is not a smoke bug.

Counts, per frame, the pixels that look like smoke puffs (bright, low saturation), skipping the
HUD corners, and reports frames where that count drops sharply and comes back (a puff vanishing
for a frame or two). Writes PREFIX_strip.png: the frames with the most puff pixels and their
neighbours, side by side, labelled with the frame number and count.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


DARK = False
GREY = False


def puff_pixels(img):
    a = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    h, w, _ = a.shape
    mx, mn = a.max(2), a.min(2)
    if GREY:                            # --grey: mid grey puffs (Grave at night: ~(110..190) grey)
        m = (mx > 0.35) & (mx < 0.85) & (mx - mn < 0.08)
    elif DARK:
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        m = (mx > 0.16) & (mx < 0.47) & (mx - mn < 0.10) & (b >= g) & (r >= g - 0.01)
    else:
        m = (mx > 0.70) & (mx - mn < 0.16)
    # skip the HUD: corners (radar, wind, timer, team bars) and the top centre message box
    m[: h // 5, : w // 6] = False
    m[: h // 5, w - w // 6:] = False
    m[h - h // 4:, : w // 6] = False
    m[h - h // 4:, w - w // 4:] = False
    return m


def main():
    global DARK, GREY
    argv = sys.argv[1:]
    outdir = None
    if "--out" in argv:                 # --out DIR: write the strip there, not next to the frames
        k = argv.index("--out"); outdir = argv[k + 1]; del argv[k:k + 2]
    DARK, GREY = "--dark" in argv, "--grey" in argv
    args = [x for x in argv if x not in ("--dark", "--grey")]
    prefix, n = args[0], int(args[1])
    label = args[2] if len(args) > 2 else Path(prefix).name
    frames = [Image.open(f"{prefix}_{i:03d}.png") for i in range(n)]
    masks = [puff_pixels(f) for f in frames]
    counts = np.array([int(m.sum()) for m in masks])
    # a puff that vanishes for a frame: pixels that look like smoke in both neighbours but not in
    # frame i. Counted for every frame; a frame is flagged when that count spikes well above the
    # run's usual frame-to-frame change (bright sky in the mask only adds a steady background).
    gone = [0] * n
    for i in range(1, n - 1):
        gone[i] = int((masks[i - 1] & masks[i + 1] & ~masks[i]).sum())
    g = np.array(gone[1:n - 1]) if n > 2 else np.array([0])
    base = float(np.median(g))
    # fully black frames (hide_hud = 1 known issue) are a different bug: report them, do not flag them
    black = [i for i, f in enumerate(frames) if float(np.asarray(f.convert("L")).mean()) < 8]
    drops = [(i, gone[i], gone[i]) for i in range(1, n - 1)
             if gone[i] >= 40 and gone[i] > 4 * base + 20 and i not in black]
    print(f"{label}: {n} frames, puff pixels per frame: min {counts.min()} median {int(np.median(counts))} max {counts.max()}"
          + (f"; BLACK frames (not counted): {black[:12]}" if black else ""))
    print(f"  vanished pixels per frame (in both neighbours, not in the frame): median {base:.0f} max {int(g.max())};"
          f" frames flagged as a vanish: {len(drops)}" + (": " + ", ".join(f"{i} ({gn} px)" for i, gn, _ in drops[:12]) if drops else ""))
    print("  counts: " + " ".join(str(c) for c in counts))
    # one-frame view changes: frame i unlike both neighbours, which are alike
    arr = [np.asarray(f.convert("L"), dtype=np.float32) for f in frames]
    cuts = []
    for i in range(1, n - 1):
        dprev, dnext = (float(np.abs(arr[i] - arr[j]).mean()) for j in (i - 1, i + 1))
        dnb = float(np.abs(arr[i - 1] - arr[i + 1]).mean())
        if min(dprev, dnext) > 3 * dnb + 6:
            cuts.append(f"{i} ({dprev:.0f}/{dnext:.0f} vs {dnb:.0f})")
    print("  one-frame view changes (mean grey diff to prev/next vs prev-to-next): " + (", ".join(cuts) if cuts else "none"))
    print("  vanished: " + " ".join(str(x) for x in gone))
    # strip: up to 8 consecutive frames around the first drop (else around the max count)
    c = drops[0][0] if drops else int(counts.argmax())
    lo = max(0, min(c - 3, n - 8))
    sel = list(range(lo, min(n, lo + 8)))
    w, h = frames[0].size
    strip = Image.new("RGB", (w * 4, (h + 14) * 2), (20, 20, 20))
    d = ImageDraw.Draw(strip)
    for k, i in enumerate(sel):
        x, y = (k % 4) * w, (k // 4) * (h + 14)
        strip.paste(frames[i].convert("RGB"), (x, y + 14))
        d.text((x + 4, y + 1), f"{label}  frame {i}  puff px {counts[i]}" + ("  <- vanished" if any(i == j for j, _, _ in drops) else ""),
               fill=(255, 255, 0))
    out = f"{prefix}_strip.png" if not outdir else str(Path(outdir) / (Path(prefix).name + "_strip.png"))
    strip.save(out)
    print(f"  strip: {out}")


if __name__ == "__main__":
    main()
