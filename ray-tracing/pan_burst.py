"""
Consecutive frames while the GAME camera pans (smoke popping check, round 1 item A2).

    py -3 pan_burst.py PREFIX N [DX] [DY] [LEAD]

Turns the game camera with the mouse by DX, DY virtual pixels every frame (PostMessage only, like
mb_shot.py, so it runs alongside the burst; the game turns ~0.25 deg of yaw per pixel). Default
DX 4 = ~1 deg a frame, a slow pan, well under motion_blur_cut (20 deg). The burst starts after
LEAD turning frames (default 3) and the turn keeps going until it ends. DX 0 DY 0 = a still burst.
The free camera must be OFF (python rt.py freecam off): it does not follow the mouse.

Writes PREFIX_000.png ... PREFIX_<N-1>.png like `rt.py burst N PREFIX`. Analysis (smoke stream):
py -3 flicker.py PREFIX N
"""
import sys
import threading
import time
from pathlib import Path

import mb_shot
import rt


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    prefix, n = a[0], int(a[1])
    dx = int(a[2]) if len(a) > 2 else 4
    dy = int(a[3]) if len(a) > 3 else 0
    lead = int(a[4]) if len(a) > 4 else 3
    if not 2 <= n <= 300:
        sys.exit("pan_burst: N must be 2..300")
    c = rt.attach()
    started = []
    th = None
    if dx or dy:
        th = threading.Thread(target=mb_shot.turn, args=(c, dx, dy, lead + n + 2, started), daemon=True)
        th.start()
        t0 = time.time()
        while len(started) < lead and time.time() - t0 < 10:
            time.sleep(0.002)
    raw = f"{prefix}_%03d.raw"
    Path(prefix).parent.mkdir(parents=True, exist_ok=True)
    f0 = c.frame
    c.arg[0] = n
    rt.command(c, 1, raw, timeout=n / 2 + 60)
    c.arg[0] = 0
    turned = len(started)
    for i in range(n):
        r = Path(raw % i)
        rt.png_from_raw(r, Path(prefix + f"_{i:03d}.png"))
        r.unlink()
    if th:
        th.join(timeout=10)
    print(f"{prefix}_000..{n - 1:03d}.png: {n} consecutive frames (frames {f0}..{c.frame}), "
          f"camera turned {dx},{dy} px a frame for {turned} frames" if (dx or dy) else
          f"{prefix}_000..{n - 1:03d}.png: {n} consecutive frames, camera not turned")


if __name__ == "__main__":
    main()
