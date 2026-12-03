"""
textures -> r3 (round 3, 2026-12-03), both OFF by default, live from wumrt.ini:
- sun_probe_guard = 1 (with sun_probe_n = 2): the 2-probe shortcut only where last frame's sun at the
  same surface was uniformly lit or shadowed; elsewhere (shadow edges, no history) the usual 4 probes
  decide. Aims at sun_probe_n's extra edge noise (Grave dusk: std>3 1.24 -> 1.52%) at nearly its cost:
  warps with an edge in them already ran long for their penumbra pixels.
- gi_reach = R (world units; 0 = unlimited, as before): in GI mode the sky rays had no length limit
  (the core passed 1e30), so every gathering sky ray could cross the whole level: 54 steps per ray,
  more than a sun ray. With a reach, what lies farther counts as open sky.
Needs sun_probes and sun_probe_n in the copy. Run from its ray-tracing folder; every anchor must match
exactly once, or nothing is written.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("wumrt_trace.comp").read_text(encoding="utf-8")
s = rep(s, "uniform vec4 uSunN;", """uniform vec4 uSunN;    // y = 1 (sun_probe_guard): fewer probes only where last frame's sun here was uniform""")
s = rep(s, """            int early = probes;
            float hs = -1.0;""", """            int early = probes;
            float hs = -1.0;
            // sun_probe_guard: the history test for the shortcut (no history: no shortcut)
            int probes4 = min(samples, 4);
            bool sunGuard = uSunN.y > 0.5 && probes < probes4;
            float hg = -1.0;
            if (sunGuard && uGi.x > 0.5) {
                hg = prevSunUniform(uEye + d * t);
                if (hg >= 0.0) hg = min(hg / max(cloudLight(p), 0.05), 1.0);
            }""")
s = rep(s, """                if (s == samples - probes && (lit == 0.0 || lit == float(probes))) {
                    lit *= float(samples) / float(probes);
                    break;
                }""", """                if (s == samples - probes && (lit == 0.0 || lit == float(probes))
                    && (!sunGuard || (lit == 0.0 && hg >= 0.0 && hg < 0.02) || (lit == float(probes) && hg > 0.98))) {
                    lit *= float(samples) / float(probes);
                    break;
                }
                if (sunGuard && s == samples - probes4 && (lit == 0.0 || lit == float(probes4))) {
                    lit *= float(samples) / float(probes4);       // the guard said no: 4 probes decide, as before
                    break;
                }""")
out["wumrt_trace.comp"] = s

s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    int sun_probe_n; GLint u_sun_n;", "    int sun_probe_guard; float gi_reach;            /* textures: rt_set_sun_probe_guard, rt_set_gi_reach */\n    int sun_probe_n; GLint u_sun_n;")
s = rep(s, "        gl.Uniform4f(R.u_sun_n, (float)R.sun_probe_n, 0.0f, 0.0f, 0.0f);",
        "        gl.Uniform4f(R.u_sun_n, (float)R.sun_probe_n, R.sun_probe_guard ? 1.0f : 0.0f, 0.0f, 0.0f);")
s = rep(s, "        gl.Uniform4f(R.u_sky, (float)R.sky_rays, gi ? 1e30f : R.sky_dist,",
        "        gl.Uniform4f(R.u_sky, (float)R.sky_rays, gi ? (R.gi_reach > 0 ? R.gi_reach : 1e30f) : R.sky_dist,   /* textures: gi_reach */")
s = rep(s, "void rt_set_sun_probe_n(int n)\n{", """void rt_set_sun_probe_guard(int on)
{
    R.sun_probe_guard = on != 0;
}

void rt_set_gi_reach(float reach)
{
    R.gi_reach = reach > 0 ? reach : 0;
}

void rt_set_sun_probe_n(int n)
{""")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_sun_probe_n(int n);\n", """void rt_set_sun_probe_n(int n);
/* textures: sun_probe_guard = 1: sun_probe_n's shortcut only where last frame's sun was uniform. 0 = off. */
void rt_set_sun_probe_guard(int on);
/* textures: gi_reach = R: sky rays in GI mode stop at R world units (farther = open sky). 0 = unlimited. */
void rt_set_gi_reach(float reach);
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static int ini_sun_probe_n;", "static int ini_sun_probe_guard; static float ini_gi_reach;   /* textures: applied and reset at each read */\nstatic int ini_sun_probe_n;")
s = rep(s, '        else if (!strcmp(name, "sun_probe_n")) ini_sun_probe_n = (int)v;\n',
        '        else if (!strcmp(name, "sun_probe_n")) ini_sun_probe_n = (int)v;\n'
        '        else if (!strcmp(name, "sun_probe_guard")) ini_sun_probe_guard = (int)v;\n'
        '        else if (!strcmp(name, "gi_reach")) ini_gi_reach = v;\n')
s = rep(s, "    rt_set_sun_probe_n(ini_sun_probe_n);\n",
        "    rt_set_sun_probe_n(ini_sun_probe_n);\n"
        "    rt_set_sun_probe_guard(ini_sun_probe_guard); ini_sun_probe_guard = 0;\n"
        "    rt_set_gi_reach(ini_gi_reach); ini_gi_reach = 0;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
