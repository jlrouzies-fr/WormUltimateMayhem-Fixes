"""
textures -> r9 (round 11, 2026-12-04): refl_linear = 3, the sea's mirrored light at scale 0.25 without
the pale 4 x 4 blocks of the nearest lookup and without the sparkle of refl_linear = 1.
The sea has no depth edges of its own; the edge that matters is sea / not sea (a > 0.5), which the
2 x 2 blend of refl_linear = 1 already kept. Its sparkle comes from the ripple offset (up to 2% of the
screen per pixel, new every frame) sweeping a narrow 2 x 2 footprint across high-contrast reflection
texels. refl_linear = 3: a 3 x 3 tent (radius 1.5 texels) over sea texels only, a from the nearest sea
texel, and half the ripple offset: smooth, and much less change from frame to frame. The sea's colour
and its mirror weight are unchanged (light blue stays). rtParams.x = 4 + reflection/view size ratio.
Run from r9's ray-tracing folder (refl_linear 1/2 in it); every anchor must match exactly once.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
s = rep(s, "\n// wumrt: stylised sea (water_style)\n", """
// textures (refl_linear = 3): a 3 x 3 tent over the reflection texels that show the sea, around uv;
// a from the nearest of them. texel = one reflection texel in screen uv.
float4 RtReflWide( sampler2D rtRefl, float2 uv, float2 texel )
{
	float2 st = uv / texel - 0.5f;
	float2 c = floor( st + 0.5f );
	float4 nearest = float4( 0, 0, 0, 0 );
	float bestW = -1;
	float3 sum = float3( 0, 0, 0 );
	float ws = 0;
	for ( int j = -1; j <= 1; j++ )
	{
		for ( int i = -1; i <= 1; i++ )
		{
			float2 d = c + float2( i, j ) - st;
			float w = max( 1.5f - abs( d.x ), 0 ) * max( 1.5f - abs( d.y ), 0 );
			float4 t = tex2D( rtRefl, ( c + float2( i, j ) + 0.5f ) * texel );
			if ( t.a > 0.5f && w > 0 )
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
""")
s = rep(s, r'''        "\t\tif ( rtParams.x > 1.5f )\n\t\t{\n"
        "\t\t\t// textures (refl_linear = 1): x = 2 + reflection size / view size\n"''', r'''        "\t\tif ( rtParams.x > 3.5f )\n\t\t{\n"
        "\t\t\t// textures (refl_linear = 3): x = 4 + reflection size / view size; half the ripple offset\n"
        "\t\t\tfloat2 rtTx = rtParams.yz / max( rtParams.x - 4.0f, 0.01f );\n"
        "\t\t\trtR = RtReflWide( rtRefl, rtUv + vCombinedNormalMap.xy * 0.01f, rtTx );\n"
        "\t\t\tif ( rtR.a < 0.5f )\n\t\t\t\trtR = RtReflWide( rtRefl, rtUv, rtTx );\n"
        "\t\t}\n\t\telse if ( rtParams.x > 1.5f )\n\t\t{\n"
        "\t\t\t// textures (refl_linear = 1): x = 2 + reflection size / view size\n"''')
out["patch_shaders.py"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "refl_smooth_on && info[3] < 0.999f ? 2.0f + info[3] : 1.0f",
        "refl_smooth_on && info[3] < 0.999f ? (refl_smooth_on == 3 ? 4.0f : 2.0f) + info[3] : 1.0f")
s = rep(s, "    refl_smooth_on = ini_refl_linear == 1;\n    rt_set_refl_linear(ini_refl_linear); ini_refl_linear = 0;\n",
        "    refl_smooth_on = ini_refl_linear == 1 || ini_refl_linear == 3 ? ini_refl_linear : 0;   /* 1, 3: in the water shader */\n"
        "    rt_set_refl_linear(ini_refl_linear == 2 ? 2 : 0); ini_refl_linear = 0;                 /* 2: hardware bilinear */\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
