"""
textures -> r4 (round 4, 2026-12-03): light_edge (0 = off, as before; 1 = on), live from wumrt.ini.
With a coarse mask (scale < 1) RtLight blends the four nearest mask pixels that are within 3% (+0.25)
of this pixel's distance. A leaf or a worm a little in front of grass passes that test, so grass light
is blended into its edge and the edge steps in blocks of mask pixels (rt-play's scale 0.25: ~4 px).
light_edge = 1 compares each tap with what THIS surface's plane predicts at the tap's screen position
(the pixel's own depth slope, ddx/ddy of the eye distance, clamped so a silhouette does not fake a
slope), with a tight tolerance (0.6% + 0.05, plus a quarter of the predicted change) and a smooth
weight; taps more than 3 tolerances off are dropped. The nearest-depth fallback stays as it was.
Switched by rtParams2.x = 2 (1 = coarse mask as before), so no new uniform.
Run from the copy's ray-tracing folder; every anchor must match exactly once, or nothing is written.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
s = rep(s, """		float3 ssum = float3( 0, 0, 0 );
		float wsum = 0;
		for ( int j = 0; j < 2; j++ )
		{
			for ( int i = 0; i < 2; i++ )
			{
				float2 tc = ( base + float2( i, j ) + 0.5f ) * inv;
				float3 m = tex2D( rtMask, tc ).xyz;
				float w = ( i == 0 ? 1 - f.x : f.x ) * ( j == 0 ? 1 - f.y : f.y ) + 0.001f;
				if ( abs( m.y - eyeDist ) <= tol )
				{""", """		float3 ssum = float3( 0, 0, 0 );
		float wsum = 0;
		// textures (light_edge, rtParams2.x = 2): weigh each tap by how well it fits this surface's
		// own plane at the tap's screen position, so light from the grass behind a leaf (or the
		// leaf in front of the grass) does not bleed across the edge in blocks of mask pixels.
		float edgeAware = rtParams2.x > 1.5f ? 1.0f : 0.0f;
		float slopeCap = 0.03f * eyeDist;
		float2 slope = clamp( float2( ddx( eyeDist ), ddy( eyeDist ) ), -slopeCap, slopeCap );	// per screen pixel
		for ( int j = 0; j < 2; j++ )
		{
			for ( int i = 0; i < 2; i++ )
			{
				float2 tc = ( base + float2( i, j ) + 0.5f ) * inv;
				float3 m = tex2D( rtMask, tc ).xyz;
				float w = ( i == 0 ? 1 - f.x : f.x ) * ( j == 0 ? 1 - f.y : f.y ) + 0.001f;
				if ( edgeAware > 0.5f )
				{
					float expect = dot( slope, tc / rtParams.yz - wpos.xy );		// this plane's change to the tap
					float te = 0.006f * eyeDist + 0.05f + 0.25f * abs( expect );
					float e = ( m.y - eyeDist - expect ) / te;
					w = abs( e ) > 3.0f ? 0.0f : w / ( 1.0f + e * e * e * e );
				}
				if ( abs( m.y - eyeDist ) <= tol && w > 0 )
				{""")
out["patch_shaders.py"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "static u32 frame_cap;\n", "static u32 frame_cap;\nstatic int light_edge_on, ini_light_edge;   /* textures: light_edge (RtLight edge-aware coarse mask) */\n")
s = rep(s, "fp->p_rt_params2, msize[0] * inv[0] < 0.999f ? 1.0f : 0.0f, msize[0], msize[1], msize[2]);",
        "fp->p_rt_params2, msize[0] * inv[0] < 0.999f ? (light_edge_on ? 2.0f : 1.0f) : 0.0f, msize[0], msize[1], msize[2]);")
s = rep(s, '        else if (!strcmp(name, "sun_probe_n")) ini_sun_probe_n = (int)v;\n',
        '        else if (!strcmp(name, "sun_probe_n")) ini_sun_probe_n = (int)v;\n'
        '        else if (!strcmp(name, "light_edge")) ini_light_edge = (int)v;\n')
s = rep(s, "    rt_set_sun_probe_n(ini_sun_probe_n);\n",
        "    rt_set_sun_probe_n(ini_sun_probe_n);\n    light_edge_on = ini_light_edge != 0; ini_light_edge = 0;\n")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
