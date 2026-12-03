"""
Terrain textures per level (from wumrt_grades.ini's `textures` lists, commented ones included),
with what is already known about each: kind in wumrt_surfaces.ini, description in
wumrt_texstyle.ini / wumrt_materials.ini, and colour statistics of the game's own texture
(out/texdump/HASH.png). Writes out/levelsurf.tsv and a labelled contact sheet per level
(out/levelsurf_LEVEL.png) for classifying by eye.

    python levelsurf.py [MAIN_RAY_TRACING_DIR]
"""
import colorsys
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
MAIN = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent.parent.parent.parent / "WormUltimateMayhem-Fixes" / "ray-tracing"
DUMP = MAIN / "out" / "texdump"


def labels(path, kind_col=False):
    out = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"\s*([0-9a-f]{8})\s+(\S+)?[^#]*(?:#\s*(.*))?", line)
        if m:
            out[m.group(1)] = (m.group(2) or "", (m.group(3) or "").strip())
    return out


def levels():
    cur, out = None, {}
    for line in (MAIN / "wumrt_grades.ini").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(.+?)\]", line)
        if m:
            cur = m.group(1); out[cur] = []
            continue
        m = re.match(r"#?\s*textures\s+(.*)", line)
        if m and cur:
            out[cur] += re.findall(r"\b[0-9a-f]{8}\b", m.group(1))
    return {k: v for k, v in out.items() if v}


def stats(h):
    p = DUMP / f"{h}.png"
    if not p.exists():
        return None
    im = Image.open(p).convert("RGB").resize((64, 64))
    px = list(im.getdata())
    n = len(px)
    r = sum(q[0] for q in px) / n / 255; g = sum(q[1] for q in px) / n / 255; b = sum(q[2] for q in px) / n / 255
    hh, ss, vv = colorsys.rgb_to_hsv(r, g, b)
    green = sum(1 for q in px if q[1] > q[0] * 1.08 and q[1] > q[2] * 1.08) / n
    return dict(r=r, g=g, b=b, hue=hh * 360, sat=ss, val=vv, green=green)


def main():
    surf = labels(MAIN / "wumrt_surfaces.ini")
    style = labels(MAIN / "wumrt_texstyle.ini")
    mats = labels(MAIN / "wumrt_materials.ini")
    lv = levels()
    rows = []
    for name, hs in lv.items():
        for h in hs:
            st = stats(h)
            rows.append((name, h, surf.get(h, ("", ""))[0], style.get(h, ("", ""))[1], mats.get(h, ("", ""))[1], st))
    with open(HERE / "out" / "levelsurf.tsv", "w", encoding="utf-8", newline="\n") as f:
        f.write("level\thash\tsurfaces\tstyle\tmaterial\thue\tsat\tval\tgreen\n")
        for name, h, k, d, m, st in rows:
            s = st or {}
            f.write(f"{name}\t{h}\t{k}\t{d}\t{m}\t{s.get('hue', -1):.0f}\t{s.get('sat', -1):.2f}\t{s.get('val', -1):.2f}\t{s.get('green', -1):.2f}\n")
    try:
        font = ImageFont.truetype("arial.ttf", 13)
    except OSError:
        font = ImageFont.load_default()
    for name, hs in lv.items():
        cols, cell = 8, 160
        rws = (len(hs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell, rws * (cell + 34)), (30, 30, 30))
        d = ImageDraw.Draw(sheet)
        for i, h in enumerate(hs):
            x, y = (i % cols) * cell, (i // cols) * (cell + 34)
            p = DUMP / f"{h}.png"
            if p.exists():
                sheet.paste(Image.open(p).convert("RGB").resize((cell - 6, cell - 6)), (x + 3, y + 3))
            k = surf.get(h, ("", ""))[0]
            d.text((x + 4, y + cell - 2), f"{h} {k}", fill=(255, 255, 120) if k else (255, 255, 255), font=font)
            d.text((x + 4, y + cell + 14), style.get(h, ("", ""))[1][:24], fill=(170, 170, 170), font=font)
        sheet.save(HERE / "out" / f"levelsurf_{re.sub(r'[^A-Za-z]+', '_', name)}.png")
    print(len(rows), "rows,", len(lv), "levels")


if __name__ == "__main__":
    main()
