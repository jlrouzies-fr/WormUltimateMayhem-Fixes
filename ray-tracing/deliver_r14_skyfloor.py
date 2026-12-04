"""
textures -> r14 (round 14, 2026-12-04): sky_floor (0 = off, as before; 0.05 .. 0.9 = share), live.
Plaice Holder's cavity under a roof goes black and speckled while the game lights it: with gi on,
RtLight REPLACES the game's ambient by the traced indirect light (ambient = bounce); in an enclosed
spot nearly every sky ray is blocked and what the rays reach is in shadow too, so that light is ~0,
and the few rays that do get out make it noisy. (Without gi, the sky occlusion multiplies the ambient
and can also reach 0.) sky_floor = F: the ambient never falls below F x the game's own ambient colour
(per channel, max). Open ground and ordinary shadows, where the traced light is well above that,
do not change; only the near-black spots are lifted, which also removes the darkest speckles.
Carried in the fraction of rtParams2.x (x + F/10; every test on x is at .5 steps), so no new uniform.
Run from r14's ray-tracing folder; every anchor must match exactly once.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
s = rep(s, """	else
		ambient = ambientCol * lerp( 1, r.z, rtParams2.w ) + diffuseCol * bounce * rtParams.w;
""", """	else
		ambient = ambientCol * lerp( 1, r.z, rtParams2.w ) + diffuseCol * bounce * rtParams.w;
	// textures (sky_floor = fraction of rtParams2.x x 10): never less than this share of the game's own
	// ambient, so an enclosed spot the game lights (a cavity under a roof) cannot go black and speckled
	float skyFloor = frac( rtParams2.x ) * 10.0f;
	if ( skyFloor > 0.001f && valid > 0.5f )
		ambient = max( ambient, ambientCol * skyFloor );
""")
out["patch_shaders.py"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static int light_edge_on, ini_light_edge,", "static float sky_floor_on, ini_sky_floor;   /* textures: sky_floor (share of the game's ambient kept) */\nstatic int light_edge_on, ini_light_edge,")
s = rep(s, "msize[0] * inv[0] < 0.999f ? (light_edge_on >= 2 ? 3.0f : light_edge_on ? 2.0f : 1.0f) : 0.0f, msize[0], msize[1], msize[2]);",
        "(msize[0] * inv[0] < 0.999f ? (light_edge_on >= 2 ? 3.0f : light_edge_on ? 2.0f : 1.0f) : 0.0f) + sky_floor_on * 0.1f,\n"
        "                msize[0], msize[1], msize[2]);   /* textures: the fraction carries sky_floor / 10 */")
s = rep(s, '        else if (!strcmp(name, "light_edge")) ini_light_edge = (int)v;\n',
        '        else if (!strcmp(name, "light_edge")) ini_light_edge = (int)v;\n'
        '        else if (!strcmp(name, "sky_floor")) ini_sky_floor = v;\n')
s = rep(s, "    light_edge_on = ini_light_edge; ini_light_edge = 0;\n",
        "    light_edge_on = ini_light_edge; ini_light_edge = 0;\n"
        "    sky_floor_on = ini_sky_floor < 0 ? 0 : ini_sky_floor > 0.9f ? 0.9f : ini_sky_floor; ini_sky_floor = 0;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
