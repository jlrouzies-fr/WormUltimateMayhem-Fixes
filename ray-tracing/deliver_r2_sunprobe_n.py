"""
textures -> round 2 copy: sun_probe_n (0 = off: the usual 4 probe rays; 2 or 3 = that many). Every
pixel lit or shadowed uniformly pays its probe rays (lit ones are the dearest: they traverse to the
sky with no early exit), and that, not the penumbra refinement, is most of the sun's 46% of the BVH
work. With 2 probes whole warps in plain sun or shade take half the sun rays; penumbrae still get all
8 samples. Risk: a penumbra pixel whose 2 probes agree is taken as fully lit/shadowed for that frame
(the probes turn every frame, so this shows as noise on the edge, which the temporal pass averages).
Works with or without sun_probes. Run from the copy's ray-tracing folder; every anchor must match
exactly once, or nothing is written.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("wumrt_trace.comp").read_text(encoding="utf-8")
s = rep(s, "uniform vec4 uGiRate;", """// textures/perf (sun_probe_n): x = how many sun probe rays decide "fully lit / fully shadowed"
// before the rest of the samples are traced (0 = 4, as before; 2 or 3 = fewer).
uniform vec4 uSunN;
uniform vec4 uGiRate;""")
s = rep(s, "            int probes = min(samples, 4);\n",
        "            int probes = min(samples, uSunN.x > 0.5 ? clamp(int(uSunN.x), 2, 4) : 4);\n")
out["wumrt_trace.comp"] = s

s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    int gi_rate; float gi_far;", "    int sun_probe_n; GLint u_sun_n;                 /* textures: sun probe rays (rt_set_sun_probe_n) */\n    int gi_rate; float gi_far;")
s = rep(s, '    R.u_gi_rate = gl.GetUniformLocation(prog, "uGiRate");\n',
        '    R.u_gi_rate = gl.GetUniformLocation(prog, "uGiRate");\n'
        '    R.u_sun_n = gl.GetUniformLocation(prog, "uSunN");\n')
s = rep(s, "        gl.Uniform4f(R.u_gi_rate, 1.0f, 0.0f, 0.0f, 0.0f);",
        "        gl.Uniform4f(R.u_sun_n, (float)R.sun_probe_n, 0.0f, 0.0f, 0.0f);   /* textures: sun_probe_n */\n"
        "        gl.Uniform4f(R.u_gi_rate, 1.0f, 0.0f, 0.0f, 0.0f);")
s = rep(s, "void rt_set_gi_rate(int rate, float far_dist)\n{", """void rt_set_sun_probe_n(int n)
{
    R.sun_probe_n = n >= 2 && n <= 3 ? n : 0;
}

void rt_set_gi_rate(int rate, float far_dist)
{""")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_gi_rate(int rate, float far_dist);\n", """void rt_set_gi_rate(int rate, float far_dist);
/* textures: sun_probe_n = 2 or 3: that many probe rays decide whether a pixel is fully lit or fully
   shadowed before the other sun samples are traced (0 = off: 4, as before). */
void rt_set_sun_probe_n(int n);
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static void read_settings(void)\n", "static int ini_sun_probe_n;          /* textures: sun_probe_n, applied and reset at each read */\nstatic void read_settings(void)\n")
s = rep(s, '        else if (!strcmp(name, "gi_rate")) gi_rate = (int)v;\n',
        '        else if (!strcmp(name, "gi_rate")) gi_rate = (int)v;\n'
        '        else if (!strcmp(name, "sun_probe_n")) ini_sun_probe_n = (int)v;\n')
s = rep(s, "    rt_set_gi_rate(gi_rate, gi_far);\n",
        "    rt_set_gi_rate(gi_rate, gi_far);\n    rt_set_sun_probe_n(ini_sun_probe_n);\n    ini_sun_probe_n = 0;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
