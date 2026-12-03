"""
textures -> r1 (round 1, 2026-12-03): sun_probes (fewer sun probe rays where last frame's sun was
uniformly lit or shadowed) and gpu_profile (GPU time per tracer pass), both OFF by default and
switchable live from wumrt.ini. Run from r1's ray-tracing folder:  py -3 PATH/deliver_r1_sunprobes.py
Every anchor must match exactly once, or nothing is written.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}

# ---- shader ----------------------------------------------------------------------------------
s = Path("wumrt_trace.comp").read_text(encoding="utf-8")
s = rep(s, "uniform vec4 uGiRate;", """// textures/perf (sun_probes): x = 1 or 2: where last frame's sun here was fully lit or fully
// shadowed, that many probe rays decide when they agree with it (else the usual four, then all).
uniform vec4 uSunCut;
uniform vec4 uGiRate;""")
s = rep(s, "bool hasHistory(vec3 p)\n", """// Last frame's (filtered) sun visibility at surface point p, if the four pixels around where p
// was last frame that showed the same surface all agree on it to within 0.02; else -1.
float prevSunUniform(vec3 p)
{
    vec4 clip = uPrevVP * vec4(p, 1.0);
    if (clip.w <= 1e-4) return -1.0;
    ivec2 size = imageSize(uPrevMask);
    vec2 pp = (clip.xy / clip.w * 0.5 + 0.5) * vec2(size) - 0.5;
    ivec2 base = ivec2(floor(pp));
    float expect = length(p - uPrevEye), tol = 0.02 * expect + 0.3;
    float lo = 2.0, hi = -1.0;
    for (int j = 0; j < 2; j++)
        for (int i = 0; i < 2; i++) {
            ivec2 q = base + ivec2(i, j);
            if (q.x < 0 || q.y < 0 || q.x >= size.x || q.y >= size.y) return -1.0;
            vec4 pm = imageLoad(uPrevMask, q);
            if (pm.w < 0.5 || abs(pm.y - expect) > tol) return -1.0;
            lo = min(lo, pm.x); hi = max(hi, pm.x);
        }
    return hi - lo < 0.02 ? 0.5 * (lo + hi) : -1.0;
}

bool hasHistory(vec3 p)
""")
s = rep(s, """            int probes = min(samples, 4);
            float lit = 0.0;
            for (int s = samples - 1; s >= 0; s--) {
                float r = uParams.y * sqrt((float(s) + 0.5) / float(samples));
                float a = float(s) * 2.39996323 + phi;
                vec3 sd = normalize(uSun + lu * (r * cos(a)) + lv * (r * sin(a)));
                if (traceScene(p, sd, 1e30, true, unused) < 0.0) lit += 1.0;
                if (s == samples - probes && (lit == 0.0 || lit == float(probes))) {""", """            int probes = min(samples, 4);
            float lit = 0.0;
            // sun_probes: fewer probes first where last frame was all lit or all shadowed here.
            int early = probes;
            float hs = -1.0;
            if (uSunCut.x > 0.5 && uSunCut.x < float(probes) && uGi.x > 0.5) {
                // The stored sun includes the cloud shadows (they drift slowly): judge it without them.
                hs = prevSunUniform(uEye + d * t);
                if (hs >= 0.0) hs = min(hs / max(cloudLight(p), 0.05), 1.0);
                if (hs >= 0.0 && (hs < 0.02 || hs > 0.98)) early = uSunCut.x > 1.5 ? 2 : 1;
            }
            for (int s = samples - 1; s >= 0; s--) {
                float r = uParams.y * sqrt((float(s) + 0.5) / float(samples));
                float a = float(s) * 2.39996323 + phi;
                vec3 sd = normalize(uSun + lu * (r * cos(a)) + lv * (r * sin(a)));
                if (traceScene(p, sd, 1e30, true, unused) < 0.0) lit += 1.0;
                if (early < probes && s == samples - early && ((lit == 0.0 && hs < 0.02) || (lit == float(early) && hs > 0.98))) {
                    lit *= float(samples) / float(early);
                    break;
                }
                if (s == samples - probes && (lit == 0.0 || lit == float(probes))) {""")
out["wumrt_trace.comp"] = s

# ---- core ------------------------------------------------------------------------------------
s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    int gi_rate; float gi_far;", """    int sun_probes; GLint u_sun_cut;                /* textures: fewer sun probes where history is uniform (rt_set_sun_probes) */
    int gpu_profile;                                /* textures: GPU time per pass (rt_set_gpu_profile) */
    GLuint pq[6]; u32 pq_issued; int pq_pending; double pq_sum[6]; int pq_n;
    int gi_rate; float gi_far;""")
s = rep(s, "        gl.GenQueries(1, &R.query);\n", "        gl.GenQueries(1, &R.query);\n        gl.GenQueries(6, R.pq);\n")
s = rep(s, "    if (del_queries && R.query) del_queries(1, &R.query);\n",
        "    if (del_queries && R.query) del_queries(1, &R.query);\n"
        "    if (del_queries && R.pq[0]) del_queries(6, R.pq);\n"
        "    memset(R.pq, 0, sizeof R.pq); R.pq_pending = 0;\n")
s = rep(s, '    R.u_gi_rate = gl.GetUniformLocation(prog, "uGiRate");\n',
        '    R.u_gi_rate = gl.GetUniformLocation(prog, "uGiRate");\n'
        '    R.u_sun_cut = gl.GetUniformLocation(prog, "uSunCut");\n')
s = rep(s, "        gl.Uniform4f(R.u_gi_rate, 1.0f, 0.0f, 0.0f, 0.0f);",
        "        gl.Uniform4f(R.u_sun_cut, hist ? (float)R.sun_probes : 0.0f, 0.0f, 0.0f, 0.0f);   /* textures: sun_probes */\n"
        "        gl.Uniform4f(R.u_gi_rate, 1.0f, 0.0f, 0.0f, 0.0f);")
s = rep(s, "    int i, j, k;\n", "    int i, j, k, prof;\n")
# per-pass queries: 0 trace (with the raster pass), 5 gi_res fill, 1 temporal, 2 filter, 3 indirect-light passes, 4 effects lights
s = rep(s, "    if (i) gl.BeginQuery(GL_TIME_ELAPSED, R.query);     /* the raster pass below counts as the tracer's time */\n",
        """    prof = R.gpu_profile && R.pq[0] && !R.pq_pending && c == &R.cams[R.time_cam];
    if (prof) { i = 0; R.pq_issued = 0; }      /* queries of this kind cannot overlap: one per pass instead */
#define PQ_BEGIN(k) do { if (prof) { gl.BeginQuery(GL_TIME_ELAPSED, R.pq[k]); R.pq_issued |= 1u << (k); } } while (0)
#define PQ_END() do { if (prof) gl.EndQuery(GL_TIME_ELAPSED); } while (0)
    if (i) gl.BeginQuery(GL_TIME_ELAPSED, R.query);     /* the raster pass below counts as the tracer's time */
    PQ_BEGIN(0);
""")
s = rep(s, """            gl.ActiveTexture((GLenum)act);
        }
    }
    if (c->gires) {
        /* fill the pixels that did not trace sky rays from those that did, apply contact shadows */
""", """            gl.ActiveTexture((GLenum)act);
        }
    }
    PQ_END();
    if (c->gires) {
        /* fill the pixels that did not trace sky rays from those that did, apply contact shadows */
        PQ_BEGIN(5);
""")
s = rep(s, """        gl.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        gl.UseProgram(R.prog);
    }
    c->out = c->raw;""", """        gl.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        PQ_END();
        gl.UseProgram(R.prog);
    }
    c->out = c->raw;""")
s = rep(s, """        gl.BindImageTexture(7, c->tmp[0], 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA16F);
        gl.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        /* 2. Sun and sky visibility""", """        gl.BindImageTexture(7, c->tmp[0], 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA16F);
        PQ_BEGIN(1);
        gl.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        PQ_END();
        /* 2. Sun and sky visibility""")
s = rep(s, """        gl.BindImageTexture(0, c->mask[nxt], 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA16F);
        gl.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        /* 3. Indirect light""", """        gl.BindImageTexture(0, c->mask[nxt], 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_RGBA16F);
        PQ_BEGIN(2);
        gl.DispatchCompute((w + 7) / 8, (h + 7) / 8, 1);
        PQ_END();
        /* 3. Indirect light""")
s = rep(s, """            from = c->tmp[0];
            for (it = 0; it < passes; it++) {""", """            from = c->tmp[0];
            PQ_BEGIN(3);
            for (it = 0; it < passes; it++) {""")
s = rep(s, """                from = to;
            }
            if (c->gi) {""", """                from = to;
            }
            PQ_END();
            if (c->gi) {""")
s = rep(s, "                fx_trace(&fv);\n", "                PQ_BEGIN(4);\n                fx_trace(&fv);\n                PQ_END();\n")
s = rep(s, "    if (i) { gl.EndQuery(GL_TIME_ELAPSED); R.query_pending = 1; }\n",
        "    if (i) { gl.EndQuery(GL_TIME_ELAPSED); R.query_pending = 1; }\n    if (prof) R.pq_pending = 1;\n#undef PQ_BEGIN\n#undef PQ_END\n")
s = rep(s, """            rt_stats.trace_gpu_us = ns / 1000;
            R.query_pending = 0;
        }
    }
""", """            rt_stats.trace_gpu_us = ns / 1000;
            R.query_pending = 0;
        }
    }
    if (R.pq_pending && gl_state > 0) {     /* textures: gpu_profile */
        GLuint avail = 1, ns = 0, k, last = 0;
        for (k = 0; k < 6; k++) if (R.pq_issued & (1u << k)) last = k;
        gl.GetQueryObjectuiv(R.pq[last], GL_QUERY_RESULT_AVAILABLE, &avail);
        if (avail) {
            double total = 0;
            for (k = 0; k < 6; k++) {
                if (!(R.pq_issued & (1u << k))) continue;
                gl.GetQueryObjectuiv(R.pq[k], GL_QUERY_RESULT, &ns);
                R.pq_sum[k] += ns / 1000.0; total += ns / 1000.0;
            }
            rt_stats.trace_gpu_us = (u32)total;
            R.pq_pending = 0;
            if (++R.pq_n == 120) {
                rt_log("rt: GPU per pass, mean of 120 frames: trace %.2f ms, gi_res fill %.2f, temporal %.2f, filter %.2f, "
                       "indirect-light passes %.2f, effects lights %.2f; total %.2f ms (mask %ux%u)", R.pq_sum[0] / 120e3,
                       R.pq_sum[5] / 120e3, R.pq_sum[1] / 120e3, R.pq_sum[2] / 120e3, R.pq_sum[3] / 120e3, R.pq_sum[4] / 120e3,
                       (R.pq_sum[0] + R.pq_sum[1] + R.pq_sum[2] + R.pq_sum[3] + R.pq_sum[4] + R.pq_sum[5]) / 120e3,
                       rt_stats.mask_w, rt_stats.mask_h);
                memset(R.pq_sum, 0, sizeof R.pq_sum); R.pq_n = 0;
            }
        }
    }
""")
s = rep(s, "void rt_set_gi_rate(int rate, float far_dist)\n{", """void rt_set_sun_probes(int n)
{
    R.sun_probes = n >= 2 ? 2 : n >= 1 ? 1 : 0;
}

void rt_set_gpu_profile(int on)
{
    if (!on) R.pq_pending = 0;
    R.gpu_profile = on != 0;
}

void rt_set_gi_rate(int rate, float far_dist)
{""")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_gi_rate(int rate, float far_dist);\n", """void rt_set_gi_rate(int rate, float far_dist);
/* textures: sun_probes = 1 or 2: where last frame's sun at the same surface was all lit or all
   shadowed, that many probe rays decide if they agree (else the usual 4, then the full set). 0 = off. */
void rt_set_sun_probes(int n);
/* textures: gpu_profile = 1: GPU time of each tracer pass, logged as a mean every 120 frames. 0 = off. */
void rt_set_gpu_profile(int on);
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "gi_rate = 1, primary = 0, gi_res = 1;", "gi_rate = 1, primary = 0, gi_res = 1, sun_probes = 0, gpu_profile = 0;")
s = rep(s, '        else if (!strcmp(name, "gi_rate")) gi_rate = (int)v;\n',
        '        else if (!strcmp(name, "gi_rate")) gi_rate = (int)v;\n'
        '        else if (!strcmp(name, "sun_probes")) sun_probes = (int)v;\n'
        '        else if (!strcmp(name, "gpu_profile")) gpu_profile = (int)v;\n')
s = rep(s, "    rt_set_gi_rate(gi_rate, gi_far);\n", "    rt_set_gi_rate(gi_rate, gi_far);\n    rt_set_sun_probes(sun_probes);\n    rt_set_gpu_profile(gpu_profile);\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
