"""
textures -> r7: per-pass GPU times readable READ-ONLY through the control block, so a playing copy
(rt-play) can be measured without touching its settings: `WUMRT_PLAY=1 py -3 rt.py rtstat 2`.
Uses the control block's unused reserved[9] words (no layout or size change: safe with the permanent
loader and every rt.py): [0] = 'GPUP' marker, [1] = 120-frame windows published so far, [2..7] = mean
us per tracer pass in the last window (trace, gi_res fill, temporal, filter, indirect-light passes,
effects lights; needs gpu_profile = 1), [8] = whole frame GPU us, mean of the last 60 frames (needs
frame_timer = 1). Both stay as configured (rt-play's ini has them at 0: set them there only when the
user is not playing). Cost: a few words copied per frame. Run from r7's ray-tracing folder.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "            if (++R.pq_n == 120) {\n", """            if (++R.pq_n == 120) {
                /* textures: the window's means for the control block ([0] = windows so far) */
                static const int order[6] = { 0, 5, 1, 2, 3, 4 };   /* trace, gi_res fill, temporal, filter, passes, fx */
                for (k = 0; k < 6; k++) rt_pass_us[1 + k] = (u32)(R.pq_sum[order[k]] / 120.0);
                rt_pass_us[0]++;
""")
s = rep(s, "void rt_set_gpu_profile(int on)\n{", "u32 rt_pass_us[7];      /* textures: see rt.h */\n\nvoid rt_set_gpu_profile(int on)\n{")
out["rt_core.c"] = s

s = Path("rt.h").read_text(encoding="utf-8")
s = rep(s, "void rt_set_gpu_profile(int on);\n", """void rt_set_gpu_profile(int on);
/* textures: with gpu_profile on, [0] = 120-frame windows done, [1..6] = mean us per pass in the last one
   (trace, gi_res fill, temporal, filter, indirect-light passes, effects lights); copied to the control block. */
extern u32 rt_pass_us[7];
""")
out["rt.h"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static u32 frame_cap;\n", "static u32 frame_cap;\nstatic u32 frame_gpu_us;       /* textures: frame_timer's last 60-frame mean, for the control block */\n")
s = rep(s, "    ctl->rt = rt_stats;\n", """    ctl->rt = rt_stats;
    {   /* textures: per-pass GPU times, read-only for rt.py (reserved words: no layout change) */
        int k;
        ctl->reserved[0] = 0x50555047u;     /* 'GPUP' */
        for (k = 0; k < 7; k++) ctl->reserved[1 + k] = rt_pass_us[k];
        ctl->reserved[8] = frame_gpu_us;
    }
""")
s = rep(s, "                if (n == 60) {\n                    logmsg(\"frame timer: GPU %.2f ms per frame,",
        "                if (n == 60) {\n                    frame_gpu_us = (u32)(sum_ns / n / 1000);\n                    logmsg(\"frame timer: GPU %.2f ms per frame,")
out["wumrt.c"] = s

s = Path("rt.py").read_text(encoding="utf-8")
s = rep(s, """    print(f"memory: BVH pools {last['pool_bytes'] / 1e6:.1f} MB, buffer mirror {last['shadow_bytes'] / 1e6:.1f} MB")
""", """    print(f"memory: BVH pools {last['pool_bytes'] / 1e6:.1f} MB, buffer mirror {last['shadow_bytes'] / 1e6:.1f} MB")
    r = list(c.reserved)
    if r[0] == 0x50555047:              # 'GPUP' (textures): per-pass GPU times, read-only
        if r[1]:
            names = ["trace", "gi_res fill", "temporal", "filter", "indirect-light passes", "effects lights"]
            parts = ", ".join(f"{n} {v / 1000:.2f}" for n, v in zip(names, r[2:8]))
            print(f"GPU per pass (last 120 frames, ms): {parts}; total {sum(r[2:8]) / 1000:.2f} ({r[1]} windows)")
        else:
            print("GPU per pass: not measured (gpu_profile = 0)")
        print(f"whole frame GPU: {r[8] / 1000:.2f} ms (mean of 60)" if r[8] else "whole frame GPU: not measured (frame_timer = 0)")
""")
out["rt.py"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
