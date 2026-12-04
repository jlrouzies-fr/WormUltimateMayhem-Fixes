"""
textures -> r12 (round 12, 2026-12-04): spec_bound (0 = off, as before; 1 = on), live from wumrt.ini.
A texture that wumrt_materials.ini does not list takes its gloss from the game's Phong material:
roughness (2/(power+2))^0.25, reflectivity = the specular colour's brightness. Power 30 with a white
specular gives roughness 0.5 / reflectivity 1, and with Fresnel near 1 at grazing angles the traced
mirror weight reaches ~0.25 x reflect strength: a large wall seen at a grazing angle near the camera
shows a pale, tracer-resolution (blocky at scale 0.25) mirror image over its own paint ("Nobody Rides
For Free"). The game's Phong numbers describe a highlight, not a mirror; things meant to mirror are
labelled in wumrt_materials.ini. spec_bound = 1: for materials NOT from that file and not on the
characters, roughness at least 0.6 and reflectivity at most 0.15 in what the tracer uses (mirror
weight at grazing <= ~0.024). Labelled glass, metal, water-like props and the characters are unchanged.
Applied where the materials go to the GPU, so switching it is live. Run from r12's ray-tracing folder.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    int gi_rate; float gi_far;", "    int spec_bound;                                 /* textures: rt_set_spec_bound */\n    int gi_rate; float gi_far;")
s = rep(s, "                    g[0] = l < LY.used ? mats[l].rough : 1.0f; g[1] = mats[l].refl;",
        """                    g[0] = l < LY.used ? mats[l].rough : 1.0f; g[1] = mats[l].refl;
                    if (R.spec_bound && !mats[l].from_file && !mats[l].chr) {     /* textures: spec_bound */
                        if (g[0] < 0.6f) g[0] = 0.6f;
                        if (g[1] > 0.15f) g[1] = 0.15f;
                    }""")
s = rep(s, "void rt_set_gi_rate(int rate, float far_dist)\n{", """void rt_set_spec_bound(int on)
{
    on = on != 0;
    if (on != R.spec_bound) { R.spec_bound = on; mats_dirty = 1; }
}

void rt_set_gi_rate(int rate, float far_dist)
{""")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_gi_rate(int rate, float far_dist);\n", """void rt_set_gi_rate(int rate, float far_dist);
/* textures: spec_bound = 1: materials the tracer takes from the game (not wumrt_materials.ini, not the
   characters) get roughness >= 0.6 and reflectivity <= 0.15, so no mirror washes a painted wall. 0 = off. */
void rt_set_spec_bound(int on);
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static u32 frame_cap;\n", "static u32 frame_cap;\nstatic int ini_spec_bound;          /* textures: spec_bound, applied and reset at each read */\n")
s = rep(s, '        else if (!strcmp(name, "gi_rate")) gi_rate = (int)v;\n',
        '        else if (!strcmp(name, "gi_rate")) gi_rate = (int)v;\n'
        '        else if (!strcmp(name, "spec_bound")) ini_spec_bound = (int)v;\n')
s = rep(s, "    rt_set_gi_rate(gi_rate, gi_far);\n", "    rt_set_gi_rate(gi_rate, gi_far);\n    rt_set_spec_bound(ini_spec_bound); ini_spec_bound = 0;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
