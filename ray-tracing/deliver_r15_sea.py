"""
textures -> r14 (round 15, 2026-12-04): shell_sea + caustics bound. Run from the target ray-tracing
folder; every anchor must match exactly once.

shell_sea (0 = off, as before; 1 = on), live: the game's terrain goes on under its see-through sea,
and where that ground is grass the shell layers stood up under the water as cyan-tinted blades.
With shell_sea a shell layer is drawn only where its blade's foot is far enough above the sea:
none below 0.3 units over the waterline, full height from 2.3 units up (blades get shorter
towards the water, no dither). The game's own ground under the water is untouched. Carried in
rtShore2.w; the sea planes are also set when shell_sea alone is on.

caustics: the brightness is bounded. The term was tex x sunCol x sun x 3 (with HDR sun colours it
went past white on bright ground under shallow water); now at most +60% of the ground's own
lit colour at the brightest line, and the web is 0.12 per unit instead of 0.07 (cells about half
the size, so a near view shows a web, not one wide band).
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:90], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
s = rep(s, """		float c = RtCaustic( w * 0.07f, t * 0.6f );
		add += tex * sunCol * ( sun * c * fade * 3.0f * saturate( s2.y ) * saturate( up * 1.5f ) );""",
        """		float c = RtCaustic( w * 0.12f, t * 0.6f );
		// bounded (textures r15): at most +60% of the ground's own sunlit colour, never past it
		float3 lit = tex * min( sunCol * sun, float3( 1, 1, 1 ) );
		add += lit * ( 0.6f * c * fade * saturate( s2.y ) * saturate( up * 1.5f ) );""")
s = rep(s, """rep("rtShell, rtWind, rtBlade, inTexCoord0, inPos, inNormal,",
    "rtShell, rtWind, rtBlade, rtShoreX, rtShoreY, rtShoreZ, rtShore, rtShore2, inTexCoord0, inPos, inNormal,")
""", """rep("rtShell, rtWind, rtBlade, inTexCoord0, inPos, inNormal,",
    "rtShell, rtWind, rtBlade, rtShoreX, rtShoreY, rtShoreZ, rtShore, rtShore2, inTexCoord0, inPos, inNormal,")
# textures r15, shell_sea (rtShore2.w): no shell blades under the sea. The ground goes on under the
# game's see-through water; its grass shells stood up there as cyan blades. A layer is kept only
# while its height share is under how far the blade's foot is above the waterline (0 at 0.3 units,
# full from 2.3 units), so the blades shorten towards the water.
rep("\\t\\tdiscard;\\n\\n\\t// Test for being in shadow before doing the lighting calculations\\n",
    "\\t\\tdiscard;\\n"
    "\\tif ( rtShore2.w > 0.5f && rtShore2.z > 0.5f && rtShell.z > 0 && rtShell.y > 0 )\\n\\t{\\n"
    "\\t\\tfloat3 rtSeaFoot = inPos + normalize( inNormal ) * ( abs( rtShell.w ) * rtShell.y );\\n"
    "\\t\\tfloat rtSeaH = rtShoreY.w - dot( rtSeaFoot, rtShoreY.xyz );\\n"
    "\\t\\tif ( rtShell.y > saturate( ( rtSeaH - 0.3f ) / 2.0f ) )\\n\\t\\t\\tdiscard;\\n\\t}\\n"
    "\\n\\t// Test for being in shadow before doing the lighting calculations\\n")
""")
out["patch_shaders.py"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static float shore_wet, shore_foam, shore_gloss, shore_sheen, caustics;\n",
        "static float shore_wet, shore_foam, shore_gloss, shore_sheen, caustics;\n"
        "static float shell_sea;   /* textures r15: no shell blades under the sea (rtShore2.w) */\n")
s = rep(s, "float wy = 0, on = shore_wet + shore_foam + shore_gloss + shore_sheen + caustics;",
        "float wy = 0, on = shore_wet + shore_foam + shore_gloss + shore_sheen + caustics + shell_sea;")
s = rep(s, "real_cgGLSetParameter4f(fp->p_rt_shore[4], shore_sheen, caustics, sea ? 1.0f : 0.0f, 0);",
        "real_cgGLSetParameter4f(fp->p_rt_shore[4], shore_sheen, caustics, sea ? 1.0f : 0.0f, shell_sea);")
s = rep(s, "    float wstyle = 0, sh5[5] = { 0, 0, 0, 0, 0 };\n",
        "    float wstyle = 0, sh5[5] = { 0, 0, 0, 0, 0 }, ssea = 0;\n")
s = rep(s, '        else if (!strcmp(name, "caustics")) sh5[4] = v;\n',
        '        else if (!strcmp(name, "caustics")) sh5[4] = v;\n'
        '        else if (!strcmp(name, "shell_sea")) ssea = v;\n')
s = rep(s, "    shore_wet = sh5[0]; shore_foam = sh5[1]; shore_gloss = sh5[2]; shore_sheen = sh5[3]; caustics = sh5[4];\n",
        "    shore_wet = sh5[0]; shore_foam = sh5[1]; shore_gloss = sh5[2]; shore_sheen = sh5[3]; caustics = sh5[4];\n"
        "    shell_sea = ssea > 0 ? 1.0f : 0.0f;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
