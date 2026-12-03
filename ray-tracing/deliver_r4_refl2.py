"""
textures -> r4 (run 9 follow-up, 2026-12-03), all OFF unless switched:
1. refl_linear = 1 now smooths the sea's mirrored light IN THE WATER SHADER: the 4 nearest reflection
   texels are blended by distance, only those that show the sea (a > 0.5), and a (sea visible + water
   depth, up to 8192 over open sea) comes from the nearest of them, never blended. The texture stays
   nearest-filtered. The hardware bilinear of run 9 blended a too, so near objects and the shore it
   crossed the 0.5 test and mixed depths: the patches that blinked in motion. refl_linear = 2 keeps
   that hardware filter for comparison.
2. light_edge = 2 (debug, as 1 plus colour): magenta = pixels left with the game's own light (no mask
   pixel matched), cyan = pixels lit from the nearest-depth fallback. To see whether Grave's bright
   stair-steps along gravestones against the night sky are fallback failures (fix: widen the search)
   or the coarse mask's own sky-lit rim (fix: a wider smooth footprint).
Run from r4's ray-tracing folder (light_edge + refl_linear in it); every anchor must match once.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
# 2. RtLight debug colours
s = rep(s, """			if ( bestD <= 0.15f * eyeDist + 1.5f )
			{
				r = bestM;
				bounce = tex2D( rtBounce, bestTc ).xyz;
				spec = tex2D( rtRefl, bestTc ).xyz;
				valid = 1;
			}""", """			if ( bestD <= 0.15f * eyeDist + 1.5f )
			{
				r = bestM;
				bounce = tex2D( rtBounce, bestTc ).xyz;
				spec = tex2D( rtRefl, bestTc ).xyz;
				valid = 2;		// 2 = from the fallback (light_edge = 2 shows it)
			}""")
s = rep(s, """	else
		ambient = ambientCol * lerp( 1, r.z, rtParams2.w ) + diffuseCol * bounce * rtParams.w;
	return r.x;
}""", """	else
		ambient = ambientCol * lerp( 1, r.z, rtParams2.w ) + diffuseCol * bounce * rtParams.w;
	if ( rtParams2.x > 2.5f )		// textures: light_edge = 2, debug colours
	{
		if ( valid < 0.5f )
			ambient = float3( 4, 0, 4 );		// magenta: no mask pixel matched, the game's own light
		else if ( valid > 1.5f )
			ambient = float3( 0, 4, 4 );		// cyan: the nearest-depth fallback
	}
	return r.x;
}""")
# 1. the sea's smooth lookup: a helper at file scope (inserted with the water style helper) ...
s = rep(s, 'WATER_STYLE = r"""// wumrt: stylised sea (water_style)\n', '''WATER_STYLE = r"""// textures (refl_linear = 1): the sea's mirrored light from the 4 nearest reflection texels that
// show the sea, blended by distance; a (sea visible + water depth) from the nearest of them, unblended.
// texel = size of one reflection texel in screen uv.
float4 RtReflSmooth( sampler2D rtRefl, float2 uv, float2 texel )
{
	float2 st = uv / texel - 0.5f;
	float2 b = floor( st );
	float2 f = st - b;
	float4 nearest = float4( 0, 0, 0, 0 );
	float bestW = -1;
	float3 sum = float3( 0, 0, 0 );
	float ws = 0;
	for ( int j = 0; j < 2; j++ )
	{
		for ( int i = 0; i < 2; i++ )
		{
			float4 t = tex2D( rtRefl, ( b + float2( i, j ) + 0.5f ) * texel );
			float w = ( i == 0 ? 1 - f.x : f.x ) * ( j == 0 ? 1 - f.y : f.y );
			if ( t.a > 0.5f )
			{
				sum += t.rgb * w;
				ws += w;
				if ( w > bestW )
				{
					bestW = w;
					nearest = t;
				}
			}
		}
	}
	if ( ws > 0 )
		return float4( sum / ws, nearest.a );
	return tex2D( rtRefl, uv );
}

// wumrt: stylised sea (water_style)
''')
# ... and its use (rtParams.x = 2 + mask/view ratio when refl_linear = 1)
s = rep(s, r'''        "\t\tfloat4 rtR = tex2D( rtRefl, rtUv + vCombinedNormalMap.xy * 0.02f );\n"
        "\t\tif ( rtR.a < 0.5f )\n\t\t\trtR = tex2D( rtRefl, rtUv );\n"''', r'''        "\t\tfloat4 rtR;\n"
        "\t\tif ( rtParams.x > 1.5f )\n\t\t{\n"
        "\t\t\t// textures (refl_linear = 1): x = 2 + reflection size / view size\n"
        "\t\t\tfloat2 rtTx = rtParams.yz / max( rtParams.x - 2.0f, 0.01f );\n"
        "\t\t\trtR = RtReflSmooth( rtRefl, rtUv + vCombinedNormalMap.xy * 0.02f, rtTx );\n"
        "\t\t\tif ( rtR.a < 0.5f )\n\t\t\t\trtR = RtReflSmooth( rtRefl, rtUv, rtTx );\n"
        "\t\t}\n\t\telse\n\t\t{\n"
        "\t\t\trtR = tex2D( rtRefl, rtUv + vCombinedNormalMap.xy * 0.02f );\n"
        "\t\t\tif ( rtR.a < 0.5f )\n\t\t\t\trtR = tex2D( rtRefl, rtUv );\n"
        "\t\t}\n"''')
out["patch_shaders.py"] = s

s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, "    if (c->refl_lin != R.refl_linear) {   /* textures: refl_linear */",
        "    info[3] = c->vw ? (float)c->w / (float)c->vw : 1.0f;     /* reflection size / view size */\n"
        "    if (c->refl_lin != (R.refl_linear == 2)) {   /* textures: refl_linear = 2: hardware bilinear (run 9) */")
s = rep(s, "        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, R.refl_linear ? GL_LINEAR : GL_NEAREST);\n"
           "        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, R.refl_linear ? GL_LINEAR : GL_NEAREST);",
        "        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, R.refl_linear == 2 ? GL_LINEAR : GL_NEAREST);\n"
        "        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, R.refl_linear == 2 ? GL_LINEAR : GL_NEAREST);")
s = rep(s, "        c->refl_lin = R.refl_linear;", "        c->refl_lin = R.refl_linear == 2;")
s = rep(s, "    R.refl_linear = on != 0;", "    R.refl_linear = on >= 2 ? 2 : on > 0 ? 1 : 0;")
out["rt_core.c"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static int light_edge_on, ini_light_edge, ini_refl_linear;", "static int light_edge_on, ini_light_edge, ini_refl_linear, refl_smooth_on;")
s = rep(s, "    light_edge_on = ini_light_edge != 0; ini_light_edge = 0;\n    rt_set_refl_linear(ini_refl_linear); ini_refl_linear = 0;\n",
        "    light_edge_on = ini_light_edge; ini_light_edge = 0;\n    refl_smooth_on = ini_refl_linear == 1;\n    rt_set_refl_linear(ini_refl_linear); ini_refl_linear = 0;\n")
s = rep(s, "msize[0] * inv[0] < 0.999f ? (light_edge_on ? 2.0f : 1.0f) : 0.0f",
        "msize[0] * inv[0] < 0.999f ? (light_edge_on >= 2 ? 3.0f : light_edge_on ? 2.0f : 1.0f) : 0.0f")
s = rep(s, "            float info[3] = { 0, 0, 0 };\n            GLuint rtex = rt_water_reflection(info);",
        "            float info[4] = { 0, 0, 0, 1 };\n            GLuint rtex = rt_water_reflection(info);")
s = rep(s, "                real_cgGLSetParameter4f(fp->p_rt_params, rtex ? 1.0f : 0.0f, info[0], info[1], info[2]);",
        "                real_cgGLSetParameter4f(fp->p_rt_params, rtex ? (refl_smooth_on && info[3] < 0.999f ? 2.0f + info[3] : 1.0f) : 0.0f,\n"
        "                                        info[0], info[1], info[2]);   /* textures: x = 2 + ratio: smooth sea lookup */")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
