"""
How fast the accumulated indirect light follows a change: on the paused view, the sky's
brightness (gi_sky) is raised by half at once and the mean of the filtered indirect light is
sampled every frame or so; prints how many frames after it first moves it takes to get 50%
and 90% of the way to its new level. Then puts gi_sky back.

    python lag.py LABEL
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


def level(c):
    raw = HERE / "out" / "lag_tmp.wrtf"
    c.arg[0] = 0x400                    # the indirect light texture (red, green)
    rt.command(c, 7, raw)
    d = raw.read_bytes()
    _, w, h = struct.unpack_from("<3I", d, 0)
    raw.unlink()
    return float(np.frombuffer(d, dtype="<f4", offset=12).mean())


def set_sky(text, value):
    new, n = re.subn(r"(?m)^gi_sky\s*=\s*[^#\n]*", f"gi_sky = {value} ", text)
    INI.write_text(new if n else text.rstrip("\n") + f"\ngi_sky = {value}\n")


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else ""
    c = rt.attach()
    original = INI.read_text()
    m = re.search(r"(?m)^gi_sky\s*=\s*([\d.]+)", original)
    sky = float(m.group(1)) if m else 1.0
    try:
        before = np.mean([level(c) for _ in range(5)])
        set_sky(original, round(sky * 1.5, 3))
        samples, t_end = [], time.time() + 8.0
        while time.time() < t_end:
            samples.append((c.frame, level(c)))
            time.sleep(0.02)
    finally:
        INI.write_text(original)
    after = np.mean([v for _, v in samples[-8:]])
    span = after - before
    if abs(span) < 1e-4:
        sys.exit(f"{label}: the indirect light did not change ({before:.4f} -> {after:.4f})")
    start = next(f for f, v in samples if abs(v - before) > 0.02 * abs(span))
    def reach(share):
        return next((f - start for f, v in samples if (v - before) / span >= share), None)
    print(f"{label:28s} indirect light {before:.4f} -> {after:.4f}: frames from the first change to 50%: {reach(0.5)}, to 90%: {reach(0.9)}")


if __name__ == "__main__":
    main()
