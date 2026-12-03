"""
How much a settings variant changes the final (filtered) sun, sky and indirect light on the current
paused view, against the settings as they are: the mean difference, the difference near depth
edges, and how much each flickers from frame to frame.

    python giq.py NAME=VALUE[,NAME=VALUE...] ...

Per variant: set it in the sandbox's wumrt.ini, wait for the result to settle, read the filtered
indirect-light texture (sky visibility + light) five times 0.3 s apart. Everything is put back.
"""
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np

import rt

HERE = Path(__file__).resolve().parent
INI = HERE.parent.parent / "rt-sandbox" / "wumrt.ini"


def apply(text, changes):
    for name, value in changes:
        new, n = re.subn(rf"(?m)^{re.escape(name)}\s*=\s*[^#\n]*", f"{name} = {value} ", text)
        text = new if n else text.rstrip("\n") + f"\n{name} = {value}\n"
    return text


def dump(c, flag):
    raw = HERE / "out" / "giq.wrtf"
    c.arg[0] = flag
    rt.command(c, 7, raw)
    d = raw.read_bytes()
    _, w, h = struct.unpack_from("<3I", d, 0)
    m = np.frombuffer(d, dtype="<f4", offset=12).reshape(h, w, 2).copy()
    raw.unlink()
    return m


def grab(c):
    """sky visibility and distance (filtered mask: sun, distance, sky, frames), light luminance
    (indirect-light texture: rgb, variance)."""
    a, b = dump(c, 0x400), dump(c, 0x600)
    lum = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * b[..., 0]
    m0, m1 = dump(c, 0), dump(c, 0x200)
    return m1[..., 0], lum, m0[..., 1], m0[..., 0]


def main():
    c = rt.attach()
    original = INI.read_text()
    res = []
    try:
        for label in ["as it is"] + sys.argv[1:]:
            changes = [] if label == "as it is" else [tuple(x.split("=", 1)) for x in label.split(",")]
            INI.write_text(apply(original, changes))
            time.sleep(9.0)
            shots = []
            for _ in range(5):
                shots.append(grab(c))
                time.sleep(0.3)
            sky = np.stack([s[0] for s in shots]); lum = np.stack([s[1] for s in shots]); sun = np.stack([s[3] for s in shots])
            res.append((label, sky, lum, shots[-1][2], sun))
    finally:
        INI.write_text(original)
    _, sky0, lum0, dist, sun0 = res[0]
    geo = np.isfinite(dist) & (dist < 1e4)
    # depth edges: a neighbour more than 5% (+0.5) nearer or farther
    dz = np.zeros_like(dist, dtype=bool)
    for sy, sx in ((0, 1), (1, 0)):
        a, b = dist[: dist.shape[0] - sy, : dist.shape[1] - sx], dist[sy:, sx:]
        e = np.abs(a - b) > 0.05 * np.minimum(a, b) + 0.5
        dz[: dist.shape[0] - sy, : dist.shape[1] - sx] |= e
        dz[sy:, sx:] |= e
    edge = dz & geo
    m_sky, m_lum, m_sun = sky0.mean(0), lum0.mean(0), sun0.mean(0)
    print(f"view: {geo.mean() * 100:.0f}% surface pixels, {edge.sum() / max(geo.sum(), 1) * 100:.1f}% of them at depth edges")
    for label, sky, lum, _, sun in res:
        s, l, u = sky.mean(0), lum.mean(0), sun.mean(0)
        d_u = np.abs(u - m_sun)[geo].mean() * 100                       # sun: visibility 0..1, in points
        big_u = (np.abs(u - m_sun) > 0.1)[geo].mean() * 100               # pixels whose sun changed by > 0.1
        flick_u = np.abs(np.diff(sun, axis=0)).mean(0)[geo].mean() * 100
        flick_s = np.abs(np.diff(sky, axis=0)).mean(0)[geo].mean() / max(s[geo].mean(), 1e-6) * 100
        flick_l = np.abs(np.diff(lum, axis=0)).mean(0)[geo].mean() / max(l[geo].mean(), 1e-6) * 100
        d_s = np.abs(s - m_sky)[geo].mean() / max(m_sky[geo].mean(), 1e-6) * 100
        d_l = np.abs(l - m_lum)[geo].mean() / max(m_lum[geo].mean(), 1e-6) * 100
        e_l = np.abs(l - m_lum)[edge].mean() / max(m_lum[geo].mean(), 1e-6) * 100 if edge.any() else 0.0
        print(f"  {label:34s} sky {s[geo].mean():.3f} light {l[geo].mean():.3f} | vs as-it-is: sky {d_s:5.2f}% light {d_l:5.2f}%"
              f" (at edges {e_l:5.2f}%) | flicker sky {flick_s:5.2f}% light {flick_l:5.2f}%"
              f" || sun {u[geo].mean():.3f}: vs as-it-is {d_u:5.2f} pts, {big_u:5.2f}% px > 0.1, flicker {flick_u:5.2f} pts")


if __name__ == "__main__":
    main()
