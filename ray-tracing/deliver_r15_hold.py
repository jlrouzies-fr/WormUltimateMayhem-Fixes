"""
textures -> r14 (round 15, 2026-12-04): hold_drift also holds the game's sea and the life clock,
so the off and on tiles of a review pair show the same moment. Run from the target ray-tracing
folder; every anchor must match exactly once. Nothing changes while hold_drift = 0 (play).

- water.cg animates its ripples and whitecaps with the uniform pausedTime, which runs on while
  the game is paused (the shore_foam pair of run 19 had different whitecaps in its two tiles).
  New hook on cgGLSetParameter1f (IAT 0x8156c8, read from the exe's import table): while
  hold_drift is on, pausedTime keeps the value it had when the hold began.
- life.c's clock (leaves, fireflies, motes, ember flicker, mark ages) stands still too
  (setting life_hold, set by wumrt.c from hold_drift; not an ini line).
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:90], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "#define IAT_cgGLSetParameter4f 0x8156cc\n", "#define IAT_cgGLSetParameter4f 0x8156cc\n#define IAT_cgGLSetParameter1f 0x8156c8\n")
s = rep(s, "static void __cdecl my_cgGLSetParameter3f(void *param, float x, float y, float z)\n",
        """/* hold_drift also holds the game's own sea: water.cg animates its ripples and whitecaps with the
   uniform pausedTime, which runs on while the game is paused, so two shots of a paused view
   differed on the water. While hold_drift is on, pausedTime keeps the value it had when the hold
   began (textures, round 15: off/on review pairs of the shore foam and caustics). */
static void (__cdecl *real_cgGLSetParameter1f)(void *, float);
static void __cdecl my_cgGLSetParameter1f(void *param, float x)
{
    static int held_on;
    static float held;
    if (hold_drift) {
        const char *name = p_cgGetParameterName ? p_cgGetParameterName(param) : NULL;
        if (name && !strcmp(name, "pausedTime")) {
            if (!held_on) { held = x; held_on = 1; }
            x = held;
        }
    } else held_on = 0;
    real_cgGLSetParameter1f(param, x);
}

static void __cdecl my_cgGLSetParameter3f(void *param, float x, float y, float z)
""")
s = rep(s, "    real_cgGLSetParameter3f = hook_iat(IAT_cgGLSetParameter3f, my_cgGLSetParameter3f);\n",
        "    real_cgGLSetParameter3f = hook_iat(IAT_cgGLSetParameter3f, my_cgGLSetParameter3f);\n"
        "    real_cgGLSetParameter1f = hook_iat(IAT_cgGLSetParameter1f, my_cgGLSetParameter1f);\n")
s = rep(s, "    hold_drift = hold;\n",
        "    hold_drift = hold;\n    life_setting(\"life_hold\", (float)hold);   /* the life clock holds with it (textures r15) */\n")
out["wumrt.c"] = s

s = Path("life.c").read_text(encoding="utf-8")
s = rep(s, "    float smoke_time, smoke_size, smoke_alpha;\n} S;",
        "    float smoke_time, smoke_size, smoke_alpha;\n    int hold;                   /* hold_drift (set by wumrt.c): the life clock stands still */\n} S;")
s = rep(s, """    DWORD t = GetTickCount();
    if (!t0) t0 = t;
    return (float)((t - t0) % 3600000u) / 1000.0f;
}""", """    static float held = -1;
    DWORD t = GetTickCount();
    float v;
    if (!t0) t0 = t;
    v = (float)((t - t0) % 3600000u) / 1000.0f;
    /* hold_drift (textures r15): particles, ember flicker and mark ages stand still, so the off and
       on shots of a review pair show the same moment */
    if (S.hold) { if (held < 0) held = v; return held; }
    held = -1;
    return v;
}""")
s = rep(s, '    I("life_log", S.log)\n', '    I("life_log", S.log) I("life_hold", S.hold)\n')
out["life.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
