"""
Which textures the traced specular (mirror) term comes from, on the current PAUSED view: per material
texture, how much of the view it covers and how much mirrored light it adds. Load-independent, no
screenshots: the trace shader is instrumented for a moment to write each mask pixel's material layer
and the brightness of its specular term into the raw mask's normal channels (the sun and distance stay
intact, so nothing that reads the history breaks), read back, and mapped to texture hashes through the
layer table (rt.py command 12). The live shader is put back at the end.

    python specmap.py [TOP] [--csv OUT.csv]

Columns: hash, share of the mask's surface pixels, share of all specular light, mean specular brightness
where it is drawn, the material (roughness, reflectivity, metal, f = from wumrt_materials.ini, g = from
the game). "top hash" = the first row.
"""
import struct
import sys
import time
from pathlib import Path

import numpy as np

import rt
from steps import reload

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent.parent / "rt-sandbox" / "wumrt_trace.comp"


def rep(s, old, new, count=1):
    assert s.count(old) == count, (old[:60], s.count(old))
    return s.replace(old, new)


def instrument(src):
    s = src
    s = rep(s, "const float T_MIN = 1e-3;\n", "const float T_MIN = 1e-3;\nfloat gPixLayer = -1.0;\n")
    s = rep(s, "        float pLayer = hitLayer();\n", "        float pLayer = hitLayer();\n        gPixLayer = pLayer;\n")
    s = rep(s, "    imageStore(uMask, pix, vec4(vis, dist, nOut));\n",
            "    imageStore(uMask, pix, vec4(vis, dist, gPixLayer, dot(spec, vec3(0.2126, 0.7152, 0.0722))));\n")
    return s


def layers(c):
    raw = HERE / "out" / "specmap.wrtl"
    rt.command(c, 12, raw)
    d = raw.read_bytes()
    raw.unlink()
    magic, n, edge = struct.unpack_from("<3I", d, 0)
    assert magic == 0x4C545257, "not a layer dump"
    off, out = 12, []
    for _ in range(n):
        h, = struct.unpack_from("<I", d, off)
        rough, refl, metal, emis = struct.unpack_from("<4f", d, off + 4)
        flag, = struct.unpack_from("<I", d, off + 20)
        out.append((f"{h:08x}", rough, refl, metal, "f" if flag else "g"))
        off += 24 + edge * edge * 4
    return out


def main():
    if __import__("os").environ.get("WUMRT_PLAY") == "1":
        sys.exit("specmap.py swaps the trace shader for a moment: sandbox copies only, never the play copy")
    top =int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 12
    csv = sys.argv[sys.argv.index("--csv") + 1] if "--csv" in sys.argv else None
    c = rt.attach()
    table = layers(c)
    base = LIVE.read_text(encoding="utf-8")
    acc = None
    try:
        reload(c, instrument(base))
        frames = []
        for _ in range(3):
            raw = HERE / "out" / "specmap.wrtf"
            c.arg[0] = 0x300                    # raw mask, third and fourth channels
            rt.command(c, 7, raw)
            d = raw.read_bytes()
            raw.unlink()
            _, w, h = struct.unpack_from("<3I", d, 0)
            frames.append(np.frombuffer(d, dtype="<f4", offset=12).reshape(h, w, 2).copy())
            time.sleep(0.2)
        acc = np.mean(frames, axis=0)
    finally:
        reload(c, base)
    lay = np.rint(frames[-1][..., 0]).astype(int)       # the layer of the last frame (no averaging of ids)
    spec = acc[..., 1]
    surf = lay >= 0
    total_spec = spec[surf].sum()
    rows = []
    for l in np.unique(lay[surf]):
        m = lay == l
        hsh, rough, refl, metal, src = table[l] if 0 <= l < len(table) else ("?", 0, 0, 0, "?")
        s = spec[m]
        rows.append((s.sum() / max(total_spec, 1e-9), m.sum() / max(surf.sum(), 1), float(s.mean()), hsh, rough, refl, metal, src))
    rows.sort(reverse=True)
    print(f"mask {lay.shape[1]}x{lay.shape[0]}, {surf.mean() * 100:.0f}% surface pixels, mean specular {spec[surf].mean():.4f}")
    print("hash      spec share  area share  mean spec  rough refl metal src")
    for sh, ar, mn, hsh, rough, refl, metal, src in rows[:top]:
        print(f"{hsh}  {sh * 100:8.1f}%  {ar * 100:8.1f}%  {mn:9.4f}  {rough:5.2f} {refl:4.2f} {metal:4.0f}  {src}")
    npz = sys.argv[sys.argv.index("--npz") + 1] if "--npz" in sys.argv else None
    if npz:                                 # per-pixel texture hash (0 = no surface), for aiming at a texture
        hmap = np.zeros(lay.shape, dtype=np.uint32)
        for l in np.unique(lay[surf]):
            if 0 <= l < len(table):
                hmap[lay == l] = int(table[l][0], 16)
        np.savez_compressed(npz, hash=hmap)
    if csv:
        with open(csv, "w", encoding="utf-8", newline="\n") as f:
            f.write("hash,spec_share,area_share,mean_spec,rough,refl,metal,src\n")
            for sh, ar, mn, hsh, rough, refl, metal, src in rows:
                f.write(f"{hsh},{sh:.4f},{ar:.4f},{mn:.5f},{rough:.2f},{refl:.2f},{metal:.0f},{src}\n")


if __name__ == "__main__":
    main()
