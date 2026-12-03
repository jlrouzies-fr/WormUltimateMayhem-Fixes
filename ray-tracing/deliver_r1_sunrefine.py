"""
textures -> r1 (round 1, 2026-12-03): sun_refine (penumbra sun rays every other frame), OFF by
default, switchable live from wumrt.ini; plus one README line on steps.py. Needs
deliver_r1_sunprobes.py applied first. Run from r1's ray-tracing folder. Every anchor must match
exactly once, or nothing is written.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("wumrt_trace.comp").read_text(encoding="utf-8")
s = rep(s, "uniform vec4 uSunCut;\n", """uniform vec4 uSunCut;
// textures/perf (sun_refine): x = 1: in every other warp-sized block of threads, in turn each
// frame, the sun is sampled with only every other point of the spiral (4 of 8, spread over the
// whole sun) instead of 4 probes and then, in the penumbra, the other 4. The half set is an
// unbiased estimate; the temporal pass averages the two kinds of frames. y = frame parity.
uniform vec4 uSunRef;
""")
s = rep(s, """            for (int s = samples - 1; s >= 0; s--) {
                float r = uParams.y * sqrt((float(s) + 0.5) / float(samples));
                float a = float(s) * 2.39996323 + phi;
                vec3 sd = normalize(uSun + lu * (r * cos(a)) + lv * (r * sin(a)));
                if (traceScene(p, sd, 1e30, true, unused) < 0.0) lit += 1.0;
                if (early < probes && s == samples - early && ((lit == 0.0 && hs < 0.02) || (lit == float(early) && hs > 0.98))) {
                    lit *= float(samples) / float(early);
                    break;
                }
                if (s == samples - probes && (lit == 0.0 || lit == float(probes))) {
                    lit *= float(samples) / float(probes);
                    break;
                }
            }
            vis = lit / float(samples);""", """            // sun_refine: the half set in the blocks that trace sky rays this frame (gi_rate's
            // pattern, on threads so it holds with gi_res too), the full set in the others.
            bool halfSet = false;
            if (uSunRef.x > 0.5 && samples > probes) {
                ivec2 bp = uGiRes.x > 1.5 ? tid : pix;
                halfSet = (((bp.x >> 3) + (bp.y >> 2)) & 1) == (int(uSunRef.y) & 1);
            }
            float cnt = 0.0;
            bool decided = false;
            for (int s = samples - 1; s >= 0; s--) {
                if (halfSet && ((samples - 1 - s) & 1) != 0) continue;
                float r = uParams.y * sqrt((float(s) + 0.5) / float(samples));
                float a = float(s) * 2.39996323 + phi;
                vec3 sd = normalize(uSun + lu * (r * cos(a)) + lv * (r * sin(a)));
                if (traceScene(p, sd, 1e30, true, unused) < 0.0) lit += 1.0;
                cnt += 1.0;
                if (early < probes && s == samples - early && ((lit == 0.0 && hs < 0.02) || (lit == float(early) && hs > 0.98))) {
                    lit *= float(samples) / float(early);
                    decided = true;
                    break;
                }
                if (!halfSet && s == samples - probes && (lit == 0.0 || lit == float(probes))) {
                    lit *= float(samples) / float(probes);
                    decided = true;
                    break;
                }
            }
            vis = halfSet && !decided ? lit / max(cnt, 1.0) : lit / float(samples);""")
out["wumrt_trace.comp"] = s

s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    int sun_probes; GLint u_sun_cut;", "    int sun_refine; GLint u_sun_ref;                /* textures: penumbra sun rays every other frame (rt_set_sun_refine) */\n    int sun_probes; GLint u_sun_cut;")
s = rep(s, '    R.u_sun_cut = gl.GetUniformLocation(prog, "uSunCut");\n',
        '    R.u_sun_cut = gl.GetUniformLocation(prog, "uSunCut");\n'
        '    R.u_sun_ref = gl.GetUniformLocation(prog, "uSunRef");\n')
s = rep(s, "        gl.Uniform4f(R.u_sun_cut, hist ? (float)R.sun_probes : 0.0f, 0.0f, 0.0f, 0.0f);   /* textures: sun_probes */\n",
        "        gl.Uniform4f(R.u_sun_cut, hist ? (float)R.sun_probes : 0.0f, 0.0f, 0.0f, 0.0f);   /* textures: sun_probes */\n"
        "        gl.Uniform4f(R.u_sun_ref, R.sun_refine ? 1.0f : 0.0f, (float)(R.frame & 1), 0.0f, 0.0f);   /* textures: sun_refine */\n")
s = rep(s, "void rt_set_sun_probes(int n)\n{", """void rt_set_sun_refine(int on)
{
    R.sun_refine = on != 0;
}

void rt_set_sun_probes(int n)
{""")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_sun_probes(int n);\n", """void rt_set_sun_probes(int n);
/* textures: sun_refine = 1: in alternate warp blocks, in turn each frame, the sun takes 4 of its 8
   samples spread over the disc instead of 4 probes + 4 more in the penumbra. 0 = off. */
void rt_set_sun_refine(int on);
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "sun_probes = 0, gpu_profile = 0;", "sun_probes = 0, gpu_profile = 0, sun_refine = 0;")
s = rep(s, '        else if (!strcmp(name, "sun_probes")) sun_probes = (int)v;\n',
        '        else if (!strcmp(name, "sun_probes")) sun_probes = (int)v;\n'
        '        else if (!strcmp(name, "sun_refine")) sun_refine = (int)v;\n')
s = rep(s, "    rt_set_sun_probes(sun_probes);\n", "    rt_set_sun_probes(sun_probes);\n    rt_set_sun_refine(sun_refine);\n")
out["wumrt.c"] = s

s = Path("README.md").read_text(encoding="utf-8")
s = rep(s, "| `steps.py`, `noise.py`, `stability.py` | Work per pixel (BVH steps), noise of the sky term, and noise and flicker of the indirect light on a paused view; none depends on how busy the GPU is |\n",
        "| `steps.py`, `noise.py`, `stability.py` | Work per pixel (BVH steps), noise of the sky term, and noise and flicker of the indirect light on a paused view; none depends on how busy the GPU is |\n"
        "| `steps2.py` | Work per pixel split by ray kind (camera, sun, sky, bounce, reflection, sea). Unlike `steps.py`, it keeps the trace's sun and distance intact while counting: `steps.py` writes its counts over them, which the temporal pass carries into the history, so its numbers are invalid whenever a feature reads last frame (`gi_rate`, `sun_probes`, `sun_refine`): on 2026-12-02 every surface pixel traced all its sky rays under it with `gi_rate = 2` on (textures) |\n")
out["README.md"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
