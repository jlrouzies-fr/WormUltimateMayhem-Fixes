"""
Measure flicker in the running sandbox match: a run of consecutive screenshots with the free
camera still, then panning in small steps (well under a pixel per frame), and a count of the
pixels that spike: brighter (or darker) than both the frame before and the frame after by more
than a threshold. A slow pan moves edges steadily, so it does not count; what counts is a
pixel that blinks.

    python flicker_probe.py probe NAME TAG "X Y Z YAW PITCH" [FRAMES [PAN]]
        frames to out/flicker/NAME_TAG_still_NN.png and NAME_TAG_pan_NN.png; prints the rates
    python flicker_probe.py analyse NAME TAG_A TAG_B LABEL_A LABEL_B [X0 Y0 X1 Y1]
        rates for both, and captures/NAME_flicker.png: per run (still, pan) a row of crops
        from consecutive frames (box: given, or where TAG_A blinks most), and the blink maps
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
FLK = HERE / "out" / "flicker"
OUT = HERE / "captures"
THR = 0.06          # brightness 0..1


def lum(path):
    a = np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0
    return a @ np.array([0.3, 0.59, 0.11], dtype=np.float32)


def spikes(L):
    d1 = L[1:-1] - L[:-2]
    d2 = L[1:-1] - L[2:]
    return (d1 * d2 > 0) & (np.minimum(abs(d1), abs(d2)) > THR)


def frames(name, tag, kind):
    return sorted(FLK.glob(f"{name}_{tag}_{kind}_*.png"))


def rate(name, tag, kind, box=None):
    L = np.stack([lum(p) for p in frames(name, tag, kind)])
    if box:
        L = L[:, box[1]:box[3], box[0]:box[2]]
    s = spikes(L)
    return s.mean() * 100.0, s.sum(axis=0)


def probe(name, tag, view, n=24, pan=0.05):
    import rt
    from ab_capture import shot
    c = rt.attach()
    FLK.mkdir(parents=True, exist_ok=True)
    for old in FLK.glob(f"{name}_{tag}_*.png"):
        old.unlink()
    pose = [float(v) for v in view.split()]
    for kind in ("still", "pan"):
        rt.freecam_io(c, 1, pose)
        time.sleep(3.0)
        for i in range(n):
            if kind == "pan" and i:
                rt.freecam_io(c, 1, [pose[0] + pan * i * np.cos(np.radians(pose[3])), pose[1],
                                     pose[2] + pan * i * np.sin(np.radians(pose[3])), pose[3], pose[4]])
            rt.wait_frames(c, 1)
            shot(c, FLK / f"{name}_{tag}_{kind}_{i:02d}.png")
        r, _ = rate(name, tag, kind)
        print(f"{name} {tag} {kind}: {r:.3f}% of pixel-frames blink (> {THR} brightness)")


def analyse(name, ta, tb, la, lb, box=None):
    from ab_label import font
    if box is None:
        _, ms = rate(name, ta, "still")
        _, mp = rate(name, ta, "pan")
        m = (ms + mp).astype(np.float32)
        h, w = m.shape
        bw, bh = 96, 54
        best, bx, by = -1, 0, 0
        for y in range(0, h - bh + 1, 6):
            for x in range(0, w - bw + 1, 6):
                v = m[y:y + bh, x:x + bw].sum()
                if v > best:
                    best, bx, by = v, x, y
        box = (bx, by, bx + bw, by + bh)
    print(f"box {box[0]} {box[1]} {box[2]} {box[3]}")
    rows = []
    for tag, label in ((ta, la), (tb, lb)):
        for kind in ("still", "pan"):
            rf, mf = rate(name, tag, kind)
            rb, _ = rate(name, tag, kind, box)
            print(f"{label} {kind}: whole frame {rf:.3f}%, box {rb:.3f}%")
            rows.append((f"{label}, camera {kind}: {rf:.2f}% blink (box {rb:.2f}%)", tag, kind, mf))
    z, k = 3, 6
    bw, bh = (box[2] - box[0]) * z, (box[3] - box[1]) * z
    first = Image.open(frames(name, ta, "still")[0])
    mw = bh * first.width // first.height
    bar, gap = 22, 4
    W = k * (bw + gap) + mw
    sheet = Image.new("RGB", (W, len(rows) * (bh + bar + gap)), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    f = font(13)
    for r, (label, tag, kind, m) in enumerate(rows):
        y = r * (bh + bar + gap)
        d.rectangle([0, y, W - 1, y + bar - 1], fill=(20, 20, 20))
        d.text((6, y + bar // 2), label + f"  |  frames 1-{k} of the box, x{z}  |  blink map (whole frame)",
               font=f, fill=(255, 255, 255), anchor="lm")
        fr = frames(name, tag, kind)
        for i in range(k):
            im = Image.open(fr[1 + i]).convert("RGB").crop(box).resize((bw, bh), Image.NEAREST)
            sheet.paste(im, (i * (bw + gap), y + bar))
        mm = np.clip(m * 80, 0, 255).astype(np.uint8)
        mi = Image.fromarray(np.stack([mm, mm, mm * 0], -1)).resize((mw, bh), Image.NEAREST)
        dm = ImageDraw.Draw(mi)
        sx, sy = mw / first.width, bh / first.height
        dm.rectangle([box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy], outline=(80, 160, 255))
        sheet.paste(mi, (k * (bw + gap), y + bar))
    OUT.mkdir(exist_ok=True)
    sheet.save(OUT / f"{name}_flicker.png")
    print(OUT / f"{name}_flicker.png")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "probe":
        probe(a[1], a[2], a[3], *(int(a[4]),) if len(a) > 4 else (), *(float(a[5]),) if len(a) > 5 else ())
    elif a and a[0] == "analyse":
        analyse(a[1], a[2], a[3], a[4], a[5], tuple(int(v) for v in a[6:10]) if len(a) >= 10 else None)
    else:
        sys.exit(__doc__)
