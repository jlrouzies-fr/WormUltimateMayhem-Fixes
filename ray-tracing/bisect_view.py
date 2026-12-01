"""
Shoot the current (paused) view once per settings variant and put the shots in one labelled
sheet, to find which setting causes something on screen.

    python bisect_view.py OUT.png [X0 Y0 X1 Y1] NAME=VALUE[,NAME=VALUE...] ... [--drift]

Each argument after the optional crop box is one variant: the listed settings are changed in
the sandbox's wumrt.ini for that shot only. The first tile is always the settings as they
are. Everything is put back afterwards.

For the whole sheet `hold_drift = 1` is set: what moves with the clock even while the game is
paused (cloud shadows, wind on grass and shore) stays where it was, and the auto exposure stays
at the value it had for the first tile, so the tiles differ only by their settings. Without
this, cloud shadows drifting over a close-up make tiles shot seconds apart look different at
the same settings (captures/coarse_afro_drift.png). --drift keeps the old behaviour.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from ab_label import font

HERE = Path(__file__).resolve().parent
INI = HERE.parent.parent / "rt-sandbox" / "wumrt.ini"


def apply(text, changes):
    for name, value in changes:
        new, n = re.subn(rf"(?m)^{re.escape(name)}\s*=\s*[^#\n]*", f"{name} = {value} ", text)
        text = new if n else text.rstrip("\n") + f"\n{name} = {value}\n"
    return text


def shot(path):
    subprocess.run([sys.executable, str(HERE / "rt.py"), "shot", str(path)], capture_output=True)
    return Image.open(path).convert("RGB")


def main():
    args = sys.argv[1:]
    out = Path(args.pop(0))
    box = None
    if len(args) >= 4 and all(a.lstrip("-").isdigit() for a in args[:4]):
        box = tuple(int(a) for a in args[:4]); args = args[4:]
    drift = "--drift" in args
    args = [a for a in args if a != "--drift"]
    original = INI.read_text()
    held = original if drift else apply(original, [("hold_drift", "1")])
    tiles = []
    try:
        if not drift:
            INI.write_text(held)
            time.sleep(1.5)                 # let the harness read it: from here on nothing drifts
        for label in ["as it is"] + args:
            changes = [] if label == "as it is" else [tuple(c.split("=", 1)) for c in label.split(",")]
            INI.write_text(apply(held, changes))
            time.sleep(3.5)                 # the harness re-reads the file once a second; let the light settle
            img = shot(out.with_suffix(".tmp.png"))
            tiles.append((label, img.crop(box) if box else img))
    finally:
        INI.write_text(original)
        out.with_suffix(".tmp.png").unlink(missing_ok=True)
    w, h = tiles[0][1].size
    k = max(1, 420 // w)
    sheet = Image.new("RGB", ((w * k + 6) * len(tiles), h * k + 22), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for i, (label, img) in enumerate(tiles):
        x = i * (w * k + 6)
        sheet.paste(img.resize((w * k, h * k), Image.LANCZOS), (x, 0))
        draw.rectangle([x, h * k, x + w * k - 1, h * k + 21], fill=(20, 20, 20))
        draw.text((x + w * k // 2, h * k + 11), label, font=font(12), fill=(255, 255, 255), anchor="mm")
    sheet.save(out)
    print(out, sheet.size)


if __name__ == "__main__":
    main()
