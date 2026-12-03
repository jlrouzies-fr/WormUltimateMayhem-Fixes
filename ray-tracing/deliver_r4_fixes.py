"""
textures -> r4/r5: two fixes from run 7 (2026-12-03), OFF/unchanged unless switched.
1. light_edge: a tap is dropped only beyond 6 tolerances (was 3). Pixels near the cut-off flipped
   between the blend and the single-tap nearest-depth fallback as the camera moved (extra one-frame
   blinks along terrain silhouettes in the Grave night pan); now they stay on the smooth weight.
   (The sea itself never goes through RtLight: its "flicker" in that pan is the sun glints, timing.)
2. refl_linear = 1: the reflection texture the sea reads is filtered bilinearly instead of nearest,
   so at scale 0.25 its mirrored light is no longer 4 x 4 blocks (the pale blocky patches on Dragon's
   wide sea). Every other reader samples it at texel centres, where both filters give the same.
Run from the copy's ray-tracing folder (light_edge must be in it); every anchor must match once.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
s = rep(s, "w = abs( e ) > 3.0f ? 0.0f : w / ( 1.0f + e * e * e * e );",
        "w = abs( e ) > 6.0f ? 0.0f : w / ( 1.0f + e * e * e * e );")
out["patch_shaders.py"] = s

s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    int sun_probe_guard; float gi_reach;", "    int refl_linear;                                /* textures: the sea's reflection filtered bilinearly (rt_set_refl_linear) */\n    int sun_probe_guard; float gi_reach;")
s = rep(s, "        GLuint tmp[2], refl;", "        int refl_lin;               /* textures: filter currently set on refl (1 = linear) */\n        GLuint tmp[2], refl;")
s = rep(s, "    c->refl = make_texture(GL_RGBA16F, w, h);\n", "    c->refl = make_texture(GL_RGBA16F, w, h);\n    c->refl_lin = 0;                    /* made with nearest filtering */\n")
s = rep(s, """    info[0] = 1.0f / (float)c->vw; info[1] = 1.0f / (float)c->vh; info[2] = R.reflect_strength;
    return c->refl;""", """    info[0] = 1.0f / (float)c->vw; info[1] = 1.0f / (float)c->vh; info[2] = R.reflect_strength;
    if (c->refl_lin != R.refl_linear) {   /* textures: refl_linear */
        GLint prev = 0;
        glGetIntegerv(GL_TEXTURE_BINDING_2D, &prev);
        glBindTexture(GL_TEXTURE_2D, c->refl);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, R.refl_linear ? GL_LINEAR : GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, R.refl_linear ? GL_LINEAR : GL_NEAREST);
        glBindTexture(GL_TEXTURE_2D, (GLuint)prev);
        c->refl_lin = R.refl_linear;
    }
    return c->refl;""")
s = rep(s, "void rt_set_sun_probe_guard(int on)\n{", """void rt_set_refl_linear(int on)
{
    R.refl_linear = on != 0;
}

void rt_set_sun_probe_guard(int on)
{""")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_sun_probe_guard(int on);\n", """void rt_set_sun_probe_guard(int on);
/* textures: refl_linear = 1: the sea's reflection texture is filtered bilinearly (smooth at scale < 1). 0 = off. */
void rt_set_refl_linear(int on);
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static int light_edge_on, ini_light_edge;", "static int light_edge_on, ini_light_edge, ini_refl_linear;")
s = rep(s, '        else if (!strcmp(name, "light_edge")) ini_light_edge = (int)v;\n',
        '        else if (!strcmp(name, "light_edge")) ini_light_edge = (int)v;\n'
        '        else if (!strcmp(name, "refl_linear")) ini_refl_linear = (int)v;\n')
s = rep(s, "    light_edge_on = ini_light_edge != 0; ini_light_edge = 0;\n",
        "    light_edge_on = ini_light_edge != 0; ini_light_edge = 0;\n    rt_set_refl_linear(ini_refl_linear); ini_refl_linear = 0;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
