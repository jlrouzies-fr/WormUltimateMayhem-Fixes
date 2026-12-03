"""
Where the tracer's work goes, per component and independent of GPU load: BVH nodes visited plus
triangles tested ("steps") and rays cast, per pixel, for the camera ray, the sun rays (with the
rays through thin skin), the sky rays, the sun rays sent from where a sky ray lands (bounce
light), the glossy reflection rays (with their own sun ray) and the sea's mirrored ray.

    python steps2.py [VARIANT.comp ...]

Run with the sandbox game paused on the view to measure. Each file (default: this copy's
wumrt_trace.comp) is instrumented, swapped in live six times (each pass reads back two counters
through the raw mask's normal channels; sun and distance stay intact, see instrument()), and the
live shader is put back at the end.
"""
import re
import struct
import sys
import time
from pathlib import Path

import numpy as np

import rt
from steps import reload

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent / "rt-sandbox" / "wumrt_trace.comp"
NAMES = ["camera", "sun", "sky", "sky->sun", "reflection", "sea"]


def rep(s, old, new, count=1):
    assert s.count(old) == count, (old[:60], s.count(old))
    return s.replace(old, new)


def before(s, core, line):
    """Insert `line`, at the same indentation, before the one line that starts with `core`."""
    pat = re.compile(r"^([ \t]*)" + re.escape(core), re.M)
    m = list(pat.finditer(s))
    assert len(m) == 1, (core[:60], len(m))
    i = m[0].start()
    return s[:i] + m[0].group(1) + line + "\n" + s[i:]


def instrument(src, out):
    s = src
    s = rep(s, "const float T_MIN = 1e-3;\n",
            "const float T_MIN = 1e-3;\nuint gS[6] = uint[6](0u, 0u, 0u, 0u, 0u, 0u), gR[6] = uint[6](0u, 0u, 0u, 0u, 0u, 0u);\nint gPh = 0;\n")
    s = rep(s, "        Node nd = nodes[nodeBase + ni];\n", "        Node nd = nodes[nodeBase + ni];\n        gS[gPh]++;\n")
    s = rep(s, "        Tri t = tris[first + k];\n", "        Tri t = tris[first + k];\n        gS[gPh]++;\n")
    s = rep(s, "        Node nd = tlas[ni];\n", "        Node nd = tlas[ni];\n        gS[gPh]++;\n")
    # one ray per traceScene call (the definition, not the forward declarations)
    s = rep(s, "float traceScene(vec3 o, vec3 d, float tmax, bool anyHit, out vec3 nWorld)\n{\n",
            "float traceScene(vec3 o, vec3 d, float tmax, bool anyHit, out vec3 nWorld)\n{\n    gR[gPh]++;\n")
    # phases (the FX_PASS kernel has its own main and is not touched: count only the main pass)
    s = rep(s, "            gTmin = 3.0 * eps;\n            float th = traceScene(q, uSun, 1e30, false, hn);\n",
            "            gTmin = 3.0 * eps;\n            gPh = 1;\n            float th = traceScene(q, uSun, 1e30, false, hn);\n")
    s = rep(s, "        if (smoothN && dot(n, uSun) <= 0.0) gTmin = max(T_MIN, triSize);\n",
            "        gPh = 1;\n        if (smoothN && dot(n, uSun) <= 0.0) gTmin = max(T_MIN, triSize);\n")
    # the sky loop (inline before gi_half, in skyLight() since): matched whatever its indentation
    s = before(s, "for (int s = 0; s < skyRays; s++) {", "gPh = 2;")
    s = before(s, "if (nl > 0.0 && traceScene(hp, uSun, 1e30, true, unused) < 0.0) arriving = (full", "gPh = 3;")
    s = before(s, "if (full) arriving = (arriving + lastLight(hp)) * uGi.w + emit;", "gPh = 2;")
    s = rep(s, "                vec3 rd = reflect(d, n), rn;\n", "                gPh = 4;\n                vec3 rd = reflect(d, n), rn;\n")
    s = rep(s, "            vec3 pw = uEye + d * tw + vec3(0.0, 0.02 + 2e-4 * tw, 0.0);\n",
            "            gPh = 5;\n            vec3 pw = uEye + d * tw + vec3(0.0, 0.02 + 2e-4 * tw, 0.0);\n")
    # Two counters per pass, in the normal's channels: the sun visibility (x) and the distance (y)
    # stay, because the temporal pass and the filters carry them into next frame's history, and
    # everything that reads that history (gi_rate's block skipping, sun_probes' early exit) must
    # keep working while it is counted. (The first version wrote the counters over x and y, as
    # steps.py does: on 2026-12-02 sky rays came out at 1.30 per pixel = every surface pixel
    # tracing both with gi_rate = 2 on, and sun_probes never fired.)
    k = int(out)                               # pass 0..5
    arr, i = ("gS", 2 * k) if k < 3 else ("gR", 2 * (k - 3))
    s = rep(s, "    imageStore(uMask, pix, vec4(vis, dist, nOut));\n",
            f"    imageStore(uMask, pix, vec4(vis, dist, float({arr}[{i}]) / 16.0, float({arr}[{i + 1}]) / 16.0));\n")
    return s


def grab(c, src, out):
    reload(c, instrument(src, out))          # waits for the background compile (steps.py)
    acc = np.zeros(2)
    for _ in range(3):                         # three frames (gi_rate alternates its blocks)
        raw = HERE / "out" / "steps2.wrtf"
        c.arg[0] = 0x300                       # the raw mask's third and fourth channels
        rt.command(c, 7, raw)
        d = raw.read_bytes()
        _, w, h = struct.unpack_from("<3I", d, 0)
        m = np.frombuffer(d, dtype="<f4", offset=12).reshape(h, w, 2) * 16.0
        raw.unlink()
        acc += [float(m[..., 0].mean()), float(m[..., 1].mean())]
        time.sleep(0.2)
    return list(acc / 3)


def main():
    c = rt.attach()
    base = (HERE / "wumrt_trace.comp").read_text(encoding="utf-8")
    files = [HERE / "wumrt_trace.comp"] + [Path(a) for a in sys.argv[1:]]
    try:
        for f in files:
            src = f.read_text(encoding="utf-8")
            v = [grab(c, src, str(k)) for k in range(6)]
            steps = v[0] + v[1] + v[2]
            rays = v[3] + v[4] + v[5]
            tot_s, tot_r = sum(steps), sum(rays)
            print(f"{f.name}: per pixel, steps (nodes + triangles) and rays")
            for i, n in enumerate(NAMES):
                print(f"  {n:11s} steps {steps[i]:8.1f} ({100 * steps[i] / max(tot_s, 1e-9):5.1f}%)   rays {rays[i]:6.2f}"
                      f"   steps per ray {steps[i] / max(rays[i], 1e-9):6.1f}")
            print(f"  {'total':11s} steps {tot_s:8.1f}            rays {tot_r:6.2f}")
    finally:
        reload(c, base)


if __name__ == "__main__":
    main()
