"""
Shoot the current (paused) view once per settings variant and put the shots in one labelled
sheet, to find which setting causes something on screen.

    python bisect_view.py OUT.png [X0 Y0 X1 Y1] NAME=VALUE[,NAME=VALUE...] ...

Each argument after the optional crop box is one variant: the listed settings are changed in
the sandbox's wumrt.ini for that shot only. The first tile is always the settings as they
are. Everything is put back afterwards.

The light of a paused game still moves: cloud shadows drift and the auto exposure follows
them, so two shots seconds apart differ with no setting changed. Both are therefore switched
off for every shot (FROZEN below), unless a variant sets one of them itself. Pass --control to
shoot the unchanged settings a second time at the end: if the first and last tiles differ,
something else is still moving and the sheet proves nothing.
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
FROZEN = [("cloud_shadows", "0"), ("auto_exposure", "0")]   # these move while the game is paused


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
    control = "--control" in args
    args = [a for a in args if a != "--control"]
    out = Path(args.pop(0))
    box = None
    if len(args) >= 4 and all(a.lstrip("-").isdigit() for a in args[:4]):
        box = tuple(int(a) for a in args[:4]); args = args[4:]
    original = INI.read_text()
    tiles = []
    plain = ("as it is", "as it is, again")
    try:
        for label in ["as it is"] + args + (["as it is, again"] if control else []):
            changes = [] if label in plain else [tuple(c.split("=", 1)) for c in label.split(",")]
            INI.write_text(apply(original, FROZEN + changes))   # a variant's own value wins: it is applied last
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
