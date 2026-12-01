"""
primary = trace vs primary = depth on the paused view of the running sandbox game.

    python primary_check.py dump LABEL      what the tracer wrote this frame (sun, distance, normal)
                                            -> out/primary_LABEL.npz, plus BVH steps per pixel of
                                            the camera rays and of all the other rays
    python primary_check.py compare A B     how two dumps differ (where the camera rays hit)

The steps come from an instrumented copy of wumrt_trace.comp (as steps.py does), swapped in
and out with a shader reload; the reload compiles in the background, so it waits for the log
line that says the new programs are in use.
"""
import struct
import sys
import time
from pathlib import Path

import numpy as np

import rt

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent / "rt-sandbox" / "wumrt_trace.comp"
LOG = HERE.parent.parent / "rt-sandbox" / "wumrt.log"


def rep(s, old, new):
    assert s.count(old) == 1, (old[:50], s.count(old))
    return s.replace(old, new)


def instrument(src):
    s = rep(src, "const float T_MIN = 1e-3;\n", "const float T_MIN = 1e-3;\nuint gSteps = 0u;\n")
    s = rep(s, "        Node nd = nodes[nodeBase + ni];\n", "        Node nd = nodes[nodeBase + ni];\n        gSteps++;\n")
    s = rep(s, "        Tri t = tris[first + k];\n", "        Tri t = tris[first + k];\n        gSteps++;\n")
    s = rep(s, "        Node nd = tlas[ni];\n", "        Node nd = tlas[ni];\n        gSteps++;\n")
    s = rep(s, "    if (t < -1.5) t = traceScene(uEye, d, 1e30, false, n);\n",
            "    if (t < -1.5) t = traceScene(uEye, d, 1e30, false, n);\n    uint gStepsCam = gSteps;\n")
    s = rep(s, "    imageStore(uMask, pix, vec4(vis, dist, nOut));",
            "    imageStore(uMask, pix, vec4(float(gStepsCam) / 16.0, float(gSteps - gStepsCam) / 16.0, nOut));")
    return s


def ready_lines():
    try:
        return LOG.read_text(errors="replace").count("rt: compute programs ready")
    except OSError:
        return 0


def reload(c, src, timeout=60):
    n = ready_lines()
    LIVE.write_text(src, encoding="utf-8", newline="\n")
    rt.command(c, 6, ".")
    t_end = time.time() + timeout
    while ready_lines() <= n:
        if time.time() > t_end:
            sys.exit("the reloaded tracer did not come up (see wumrt.log)")
        time.sleep(0.5)
    time.sleep(1.0)


def dump(c, flags):
    raw = HERE / "out" / "primary_tmp.wrtf"
    c.arg[0] = flags
    rt.command(c, 7, raw)
    d = raw.read_bytes()
    _, w, h = struct.unpack_from("<3I", d, 0)
    raw.unlink()
    return np.frombuffer(d, dtype="<f4", offset=12).reshape(h, w, 2).copy()


def cmd_dump(label):
    c = rt.attach()
    a = dump(c, 0x100)            # sun visibility, distance
    b = dump(c, 0x300)            # normal (octahedral)
    base = (HERE / "wumrt_trace.comp").read_text(encoding="utf-8")
    try:
        reload(c, instrument(base))
        st = dump(c, 0x100) * 16.0
    finally:
        reload(c, base)
    np.savez(HERE / "out" / f"primary_{label}.npz", vis=a[..., 0], dist=a[..., 1], n=b, steps=st)
    cam, rest = float(st[..., 0].mean()), float(st[..., 1].mean())
    print(f"{label}: BVH steps per pixel: camera rays {cam:.1f}, other rays {rest:.1f}, total {cam + rest:.1f}")


def cmd_compare(a, b):
    A, B = (np.load(HERE / "out" / f"primary_{x}.npz") for x in (a, b))
    far = 59000.0
    ha, hb = A["dist"] < far, B["dist"] < far
    both = ha & hb
    npx = ha.size
    rel = np.abs(A["dist"] - B["dist"]) / np.maximum(A["dist"], 1e-3)
    dn = np.abs(A["n"] - B["n"]).max(axis=-1)
    print(f"{a} vs {b}: {npx} pixels; surface in {a} only {int((ha & ~hb).sum())}, in {b} only {int((hb & ~ha).sum())}")
    print(f"  distance differs by >0.1%: {int((both & (rel > 1e-3)).sum())} pixels "
          f"({100.0 * (both & (rel > 1e-3)).sum() / npx:.3f}%), >5%: {int((both & (rel > 0.05)).sum())}")
    print(f"  normal differs by >0.01: {int((both & (dn > 0.01)).sum())} pixels ({100.0 * (both & (dn > 0.01)).sum() / npx:.3f}%)")
    print(f"  mean sun visibility {A['vis'].mean():.4f} vs {B['vis'].mean():.4f} "
          f"(differs by >0.25 at {100.0 * (np.abs(A['vis'] - B['vis']) > 0.25).mean():.2f}% of pixels; the sun samples are random per frame)")


if __name__ == "__main__":
    if sys.argv[1] == "dump":
        cmd_dump(sys.argv[2])
    elif sys.argv[1] == "compare":
        cmd_compare(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
