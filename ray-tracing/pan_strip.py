"""
A strip of frames taken while the free camera pans, one row per settings variant, to see what
the temporal passes do in motion (smear, lag, crawling) where a paused view shows nothing.

    python pan_strip.py OUT.png STEPS DYAW DPITCH NAME=VALUE[,NAME=VALUE...] ...

Starts every row from the free camera's current pose: it settles there for 4 s, then turns by
DYAW / DPITCH degrees per step and takes a shot after each of STEPS steps (about 0.2 s apart,
so the history is a few frames old at each shot). The first row is the settings as they are.
Everything is put back afterwards.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from ab_label import font
from bisect_view import INI, apply

HERE = Path(__file__).resolve().parent


def rt(*args):
    return subprocess.run([sys.executable, str(HERE / "rt.py"), *map(str, args)], capture_output=True, text=True).stdout


def main():
    out, steps, dyaw, dpitch = Path(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    variants = ["as it is"] + sys.argv[5:]
    m = re.findall(r"freecam set ([-\d. ]+)", rt("freecam", "get"))
    if not m:
        sys.exit("no free camera pose (freecam take / set first)")
    start = m[-1].split()
    original = INI.read_text()
    rows = []
    tmp = out.with_suffix(".tmp.png")
    try:
        for label in variants:
            changes = [] if label == "as it is" else [tuple(c.split("=", 1)) for c in label.split(",")]
            INI.write_text(apply(original, changes))
            rt("freecam", "set", *start)
            time.sleep(4.0)
            row = []
            for _ in range(steps):
                rt("freecam", "turn", dyaw, dpitch)
                time.sleep(0.2)
                rt("shot", tmp)
                row.append(Image.open(tmp).convert("RGB"))
            rows.append((label, row))
    finally:
        INI.write_text(original)
        rt("freecam", "set", *start)
        tmp.unlink(missing_ok=True)
    w, h = rows[0][1][0].size
    sheet = Image.new("RGB", (120 + (w + 4) * steps, (h + 4) * len(rows)), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for r, (label, row) in enumerate(rows):
        y = r * (h + 4)
        draw.rectangle([0, y, 116, y + h - 1], fill=(20, 20, 20))
        for k, part in enumerate(label.split(",")):
            draw.text((58, y + h // 2 - 8 * len(label.split(",")) + 16 * k + 8), part, font=font(12), fill=(255, 255, 255), anchor="mm")
        for i, img in enumerate(row):
            sheet.paste(img, (120 + i * (w + 4), y))
    sheet.save(out)
    print(out, sheet.size)


if __name__ == "__main__":
    main()
