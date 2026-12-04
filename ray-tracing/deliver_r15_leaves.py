"""
textures -> r14 (round 15, 2026-12-04, after the parent's v2 review): leaves v2 + seashells above the
sea only. Run from the target ray-tracing folder; every anchor must match exactly once. Both stay OFF
(leaves = 0, seashells = 0).

leaves (parent: "huge translucent brown ovals, the size of the grass ledge, read as smudges on the lens"):
- opaque: their alpha no longer follows the day/night measure (dusk made them see-through); they are
  hidden at night (night > 0.6), whole by day; only the fade at the box faces stays soft
- about a third of the size: leaves_size 6 -> 3, and near leaves are capped at 3% of the view height
  (8 px at 270 lines) instead of the general splat cap
- a few: leaves_count 60 -> 24
- green-gold by day (no brown/orange), sunlit with a shadowed half (one side of the midrib 0.72),
  and a lighter sky term so a leaf in shade is never a dark speck
seashells: none on sand below the sea + 0.4 (Dragon's logged shell lay 25 units under the water, so the
review pair showed nothing).
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:90], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("wumrt_trace.comp").read_text(encoding="utf-8")
s = rep(s, """        vec3 tint = mix(vec3(0.45, 0.62, 0.16), vec3(0.85, 0.48, 0.12), step(0.55, r.z));   // green or autumn orange
        vec3 light = uSunCol * (sunVis * 0.9) + vec3(0.25, 0.28, 0.32);                     // sun + a little sky""",
        """        vec3 tint = mix(vec3(0.50, 0.68, 0.16), vec3(0.86, 0.72, 0.22), r.z);   // green-gold to gold (textures r15)
        vec3 light = uSunCol * (sunVis * 0.85) + vec3(0.42, 0.45, 0.48);         // sun + sky: never a dark speck in shade""")
out["wumrt_trace.comp"] = s

s = Path("wumrt_life.comp").read_text(encoding="utf-8")
s = rep(s, """    m.x.w *= kind == 2 ? night : 1.0 - night;          // motes and leaves by day, fireflies at night""",
        """    // motes by day, fireflies at night; leaves whole by day and gone at night, never see-through
    // (textures r15: at dusk they had turned into translucent smudges)
    m.x.w *= kind == 2 ? night : kind == 3 ? 1.0 - smoothstep(0.45, 0.6, night) : 1.0 - night;
    if (kind == 3) m.x.w = smoothstep(0.05, 0.35, m.x.w);""")
s = rep(s, """    float cap = kind == 1 ? max(uSize.y * 0.011, 1.5) : uProj.y;       // motes: small dots at any distance""",
        """    float cap = kind == 1 ? max(uSize.y * 0.011, 1.5)                  // motes: small dots at any distance
              : kind == 3 ? max(uSize.y * 0.03, 4.0) : uProj.y;         // leaves: a near one is a leaf, not a smudge""")
s = rep(s, """                if (rpx * wid > 3.0 && abs(r.y) < 0.6 && abs(u) < 0.85) lc *= 0.72;""",
        """                if (rpx * wid > 3.0 && abs(r.y) < 0.6 && abs(u) < 0.85) lc *= 0.72;
                else if (r.y < 0.0) lc *= 0.78;                 // the shaded half of the fold""")
out["wumrt_life.comp"] = s

s = Path("life.c").read_text(encoding="utf-8")
s = rep(s, "    S.leaves_count = 60; S.leaves_size = 6.0f;\n", "    S.leaves_count = 24; S.leaves_size = 3.0f;      /* textures r15: a few, a third of the old size */\n")
out["life.c"] = s

s = Path("scatter.c").read_text(encoding="utf-8")
s = rep(s, """            sc_lerp_corner(T, 1 - b1 - b2, b1, b2, foot, uv, col);
            sc_seashell(foot, T->fo, uv, rs);""",
        """            sc_lerp_corner(T, 1 - b1 - b2, b1, b2, foot, uv, col);
            {   /* textures r15: none on sand under the sea (the game's see-through water hides them) */
                float wy, fy = (1 - b1 - b2) * T->w[0][1] + b1 * T->w[1][1] + b2 * T->w[2][1];
                if (rt_water_height(&wy) && fy < wy + 0.4f) continue;
            }
            sc_seashell(foot, T->fo, uv, rs);""")
out["scatter.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
