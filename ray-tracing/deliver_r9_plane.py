"""
textures -> r9 (round 10, 2026-12-03): light_edge = 3, the coarse mask on large smooth surfaces.
Why the blocks: seen at a grazing angle, a floor or wall changes its distance from the eye fast across
the screen, so a mask pixel one step away (4 screen pixels at scale 0.25) is more than RtLight's fixed
3% + 0.25 off and is rejected; often three of the four are, and the pixel takes one sample (or the
nearest-depth fallback): mask-sized blocks and staircase shadow edges. light_edge = 1 already predicts
that change from the surface's own slope, but the fixed test still sat in front of it, and its slope
was clamped at 3% per pixel. light_edge = 3: the plane test alone decides, and the slope is used as it
is up to 12% of the distance per pixel; steeper means the 2 x 2 pixel block straddles an edge, and then
no slope is assumed on that axis (so silhouettes keep the tight test). rtParams2.x = 4; light_edge = 2
(debug colours) keeps 3. Run from r9's ray-tracing folder; every anchor must match exactly once.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("patch_shaders.py").read_text(encoding="utf-8")
s = rep(s, """		float edgeAware = rtParams2.x > 1.5f ? 1.0f : 0.0f;
		float slopeCap = 0.03f * eyeDist;
		float2 slope = clamp( float2( ddx( eyeDist ), ddy( eyeDist ) ), -slopeCap, slopeCap );	// per screen pixel
""", """		float edgeAware = rtParams2.x > 1.5f ? 1.0f : 0.0f;
		// light_edge = 3 (rtParams2.x = 4): only the plane test decides (no fixed 3% test in front of
		// it), with the slope as it is up to 12% of the distance per pixel, so grazing floors and walls
		// blend all four taps; a steeper "slope" is a 2 x 2 pixel block straddling an edge: none then.
		float planeOnly = rtParams2.x > 3.5f ? 1.0f : 0.0f;
		float slopeCap = 0.03f * eyeDist;
		float2 slope0 = float2( ddx( eyeDist ), ddy( eyeDist ) );
		float2 slope = clamp( slope0, -slopeCap, slopeCap );	// per screen pixel
		if ( planeOnly > 0.5f )
		{
			float big = 0.12f * eyeDist;
			slope = float2( abs( slope0.x ) > big ? 0 : slope0.x, abs( slope0.y ) > big ? 0 : slope0.y );
		}
""")
s = rep(s, "				if ( abs( m.y - eyeDist ) <= tol && w > 0 )\n",
        "				if ( ( planeOnly > 0.5f || abs( m.y - eyeDist ) <= tol ) && w > 0 )\n")
s = rep(s, "	if ( rtParams2.x > 2.5f )		// textures: light_edge = 2, debug colours",
        "	if ( rtParams2.x > 2.5f && rtParams2.x < 3.5f )		// textures: light_edge = 2, debug colours")
out["patch_shaders.py"] = s

s = Path("wumrt.c").read_text(encoding="utf-8")
s = rep(s, "(light_edge_on >= 2 ? 3.0f : light_edge_on ? 2.0f : 1.0f)",
        "(light_edge_on >= 3 ? 4.0f : light_edge_on == 2 ? 3.0f : light_edge_on ? 2.0f : 1.0f)")
out["wumrt.c"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
