"""
Edit copies of the game's shaders so that sunlight, ambient light, reflections and the sea's
mirror image come from the traced textures.

    python patch_shaders.py DIR      DIR holds unmodified FixedFunction.cg, Landscape.cg and water.cg

The harness (wumrt.c) feeds the extra uniforms; with them left at zero the shaders behave
exactly like the originals.
"""
from pathlib import Path
import sys

cg = Path(sys.argv[1])
s = ""


def rep(old, new, count=1):
    global s
    assert s.count(old) == count, (old[:70], s.count(old))
    s = s.replace(old, new)


HELPER = """
// --- ray-traced sun shadows, indirect light and reflections (wumrt) ------------
// rtMask holds, for every pixel of the frame, what was traced for the nearest shadow
// caster before the scene is drawn: x = how much of the sun it sees, y = its distance
// from the eye, z = how much of the sky it sees. rtBounce holds the sunlight that
// nearby surfaces reflect onto it (rgb). rtRefl holds what the surface mirrors (rgb),
// already weighted by how reflective its material is.
// rtParams = (enabled, 1/width, 1/height of the view, strength of bounced sunlight).
// rtParams2 = (1 if the mask has fewer pixels than the view, mask width, mask height,
// strength of the sky occlusion or 0 for none).
// A negative rtParams2.w means rtBounce holds all the indirect light (sky and surfaces),
// which then takes the place of the ambient colour.
// Returns the sun visibility; ambient gets the light to use instead of ambientCol, spec
// the mirrored light to add.
float RtLight( sampler2D rtMask, sampler2D rtBounce, sampler2D rtRefl, float4 rtParams, float4 rtParams2,
			   float4 wpos, float eyeDist, float3 ambientCol, float3 diffuseCol, out float3 ambient,
			   out float3 spec )
{
	float3 bounce = float3( 0, 0, 0 );
	float valid = 0;
	ambient = ambientCol;
	spec = float3( 0, 0, 0 );
	if ( rtParams.x < 0.5f )
		return 1;
	float2 uv = wpos.xy * rtParams.yz;
	float tol = 0.03f * eyeDist + 0.25f;
	float3 r = float3( 1, 0, 1 );
	if ( rtParams2.x < 0.5f )
	{
		float3 m = tex2D( rtMask, uv ).xyz;
		// If this surface is not the one the mask was traced for, leave it lit
		if ( abs( m.y - eyeDist ) <= tol )
		{
			r = m;
			bounce = tex2D( rtBounce, uv ).xyz;
			spec = tex2D( rtRefl, uv ).xyz;
			valid = 1;
		}
	}
	else
	{
		// Coarser mask: blend the four nearest mask pixels that lie on this surface
		float2 st = uv * rtParams2.yz - 0.5f;
		float2 base = floor( st );
		float2 f = st - base;
		float2 inv = 1.0f / rtParams2.yz;
		float3 sum = float3( 0, 0, 0 );
		float3 bsum = float3( 0, 0, 0 );
		float3 ssum = float3( 0, 0, 0 );
		float wsum = 0;
		// textures (light_edge, rtParams2.x = 2): weigh each tap by how well it fits this surface's
		// own plane at the tap's screen position, so light from the grass behind a leaf (or the
		// leaf in front of the grass) does not bleed across the edge in blocks of mask pixels.
		// film-post (light_fallback = 1: rtParams2.x + 4): the nearest-depth fallback below only takes
		// a mask pixel at this surface's own distance, not the ground behind a small prop
		float tightFb = rtParams2.x > 3.5f ? 1.0f : 0.0f;
		float edgeAware = rtParams2.x - 4.0f * tightFb > 1.5f ? 1.0f : 0.0f;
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
					w = abs( e ) > 6.0f ? 0.0f : w / ( 1.0f + e * e * e * e );
				}
				if ( abs( m.y - eyeDist ) <= tol && w > 0 )
				{
					sum += m * w;
					bsum += tex2D( rtBounce, tc ).xyz * w;
					ssum += tex2D( rtRefl, tc ).xyz * w;
					wsum += w;
				}
			}
		}
		if ( wsum > 0 )
		{
			r = sum / wsum;
			bounce = bsum / wsum;
			spec = ssum / wsum;
			valid = 1;
		}
		else
		{
			// None of the four lies on this surface. That happens all over small, curved or thin
			// things (hair, glasses, a hat's rim) once a mask pixel covers several screen pixels,
			// and leaving those pixels with the game's own flat light shows as bright blotches.
			// Take the mask pixel nearest in depth among the sixteen around instead, as long as
			// it is roughly at this surface's distance; only what the mask really does not
			// contain keeps the game's light.
			float bestD = 1e30f;
			float2 bestTc = uv;
			float3 bestM = float3( 1, 0, 1 );
			for ( int j = -1; j < 3; j++ )
			{
				for ( int i = -1; i < 3; i++ )
				{
					float2 tc = ( base + float2( i, j ) + 0.5f ) * inv;
					float3 m = tex2D( rtMask, tc ).xyz;
					float dz = abs( m.y - eyeDist );
					if ( dz < bestD )
					{
						bestD = dz;
						bestTc = tc;
						bestM = m;
					}
				}
			}
			if ( bestD <= ( tightFb > 0.5f ? tol : 0.15f * eyeDist + 1.5f ) )
			{
				r = bestM;
				bounce = tex2D( rtBounce, bestTc ).xyz;
				spec = tex2D( rtRefl, bestTc ).xyz;
				valid = 2;		// 2 = from the fallback (light_edge = 2 shows it)
			}
		}
	}
	if ( rtParams2.w < 0 )
	{
		if ( valid > 0.5f )
			ambient = bounce;
	}
	else
		ambient = ambientCol * lerp( 1, r.z, rtParams2.w ) + diffuseCol * bounce * rtParams.w;
	// textures (sky_floor = fraction of rtParams2.x x 10): never less than this share of the game's own
	// ambient, so an enclosed spot the game lights (a cavity under a roof) cannot go black and speckled
	float skyFloor = frac( rtParams2.x ) * 10.0f;
	if ( skyFloor > 0.001f && valid > 0.5f )
		ambient = max( ambient, ambientCol * skyFloor );
	if ( rtParams2.x - ( rtParams2.x > 3.5f ? 4.0f : 0.0f ) > 2.5f )		// textures: light_edge = 2, debug colours
	{
		if ( valid < 0.5f )
			ambient = float3( 4, 0, 4 );		// magenta: no mask pixel matched, the game's own light
		else if ( valid > 1.5f )
			ambient = float3( 0, 4, 4 );		// cyan: the nearest-depth fallback
	}
	return r.x;
}

// Normal mapping. rtNormal is a tangent-space normal map that goes with the material's
// colour texture (same coordinates); strength 0 means there is none. The meshes carry no
// tangents, so the surface's u and v directions are worked out per pixel from how position
// and texture coordinate change across the screen.
float3 RtBump( sampler2D rtNormal, float2 uv, float3 n, float3 pos, float strength )
{
	n = normalize( n );
	if ( strength == 0 )
		return n;
	float3 t = tex2D( rtNormal, uv ).xyz * 2 - 1;
	// The frame built below comes out mirrored for this game's position input (judged on a
	// carved door at 1080p: raised mouldings must catch light on their upper edges).
	t.xy = -t.xy;
	float3 dp1 = ddx( pos );
	float3 dp2 = ddy( pos );
	float2 du1 = ddx( uv );
	float2 du2 = ddy( uv );
	float3 dp2perp = cross( dp2, n );
	float3 dp1perp = cross( n, dp1 );
	float3 T = dp2perp * du1.x + dp1perp * du2.x;
	float3 B = dp2perp * du1.y + dp1perp * du2.y;
	float scale = rsqrt( max( dot( T, T ), dot( B, B ) ) + 1e-20f );
	return normalize( T * ( t.x * strength * scale ) + B * ( t.y * strength * scale ) + n * t.z );
}

// The indirect light was traced for the flat triangle under this pixel. On a smooth-shaded
// shape the shading normal differs from the triangle's, which shows as one brightness per
// triangle. This rescales the light for the smooth normal by the same hemisphere-light rule
// as RtHemi below; the triangle's own normal comes from how position changes across the
// screen. p3.yzw = the world's up direction in eye space (zero switches this off).
float RtSmooth( float3 ns, float3 pos, float4 p3 )
{
	float3 nf = normalize( cross( ddx( pos ), ddy( pos ) ) );
	ns = normalize( ns );
	if ( dot( nf, ns ) < 0 )
		nf = -nf;
	return clamp( ( 1 + dot( ns, p3.yzw ) ) / max( 1 + dot( nf, p3.yzw ), 0.3f ), 0.6f, 1.5f );
}

// How much more or less of the traced indirect light a normal-mapped surface point gets than
// the flat surface it was traced for. That light comes mostly from the sky, so a point
// tilted upwards gets more and one tilted downwards less (the hemisphere-light rule).
// p3 = rtParams3: x = normal map strength (0 = none), yzw = the world's up direction in eye space.
float RtHemi( float3 bumped, float3 flat, float4 p3 )
{
	if ( p3.x == 0 )
		return 1;
	return clamp( ( 1 + dot( bumped, p3.yzw ) ) / max( 1 + dot( normalize( flat ), p3.yzw ), 0.3f ), 0.5f, 1.6f );
}

// Parallax relief. The alpha of rtNormal holds a height (1 = the top of the relief; a normal
// map without heights is 1 everywhere, so nothing moves). The view ray is walked into the
// relief in texture space until it drops below the height, so carved detail shifts with the
// view and hides what lies behind it; from there a ray towards the light is walked back up,
// and relief in its way shades the point (self-shadowing).
// rtRelief = (depth of height 0 in texture repeats, self-shadow strength, 0, 0); x = 0 is off.
// pos: from the point towards the eye, l: towards the light, n: the surface normal (eye
// space, any length). Returns the texture coordinate to use; shadow scales the sunlight.
// Both loops have fixed bounds.
float2 RtRelief( sampler2D rtNormal, float2 uv, float3 n, float3 pos, float3 l, float4 rtRelief, out float shadow )
{
	shadow = 1;
	if ( rtRelief.x <= 0 )
		return uv;
	n = normalize( n );
	// pos points at the eye: its screen derivatives are those of the point's position, negated
	float3 dp1 = -ddx( pos );
	float3 dp2 = -ddy( pos );
	float2 du1 = ddx( uv );
	float2 du2 = ddy( uv );
	float det = du1.x * du2.y - du2.x * du1.y;
	if ( abs( det ) < 1e-14f )
		return uv;
	// how position changes per unit of u and of v, and the gradients of u and v along the surface
	float3 pu = ( dp1 * du2.y - dp2 * du1.y ) / det;
	float3 pv = ( dp2 * du1.x - dp1 * du2.x ) / det;
	float3 gu = cross( pv, n );
	gu /= dot( pu, gu );
	float3 gv = cross( n, pu );
	gv /= dot( pv, gv );
	float depth = rtRelief.x * sqrt( length( pu ) * length( pv ) );		// world units
	float3 v = -normalize( pos );		// the view ray, into the surface
	float vn = dot( v, n );
	if ( vn > -0.02f )
		return uv;
	// texture coordinate shift from the top of the relief to its bottom along the view ray
	float2 dive = float2( dot( v, gu ), dot( v, gv ) ) * ( depth / max( -vn, 0.25f ) );
	const int STEPS = 16;
	float prevRay = 1;
	float prevGap = 1 - tex2D( rtNormal, uv, du1, du2 ).a;		// ray height minus surface height
	float hitT = 1;
	for ( int i = 1; i <= STEPS; i++ )
	{
		float t = (float)i / STEPS;
		float ray = 1 - t;
		float gap = ray - tex2D( rtNormal, uv + dive * t, du1, du2 ).a;
		if ( gap <= 0 )
		{
			// between the last step above the surface and this one below it
			float f = prevGap / max( prevGap - gap, 1e-5f );
			hitT = ( (float)( i - 1 ) + f ) / STEPS;
			break;
		}
		prevGap = gap;
	}
	float2 hitUv = uv + dive * hitT;
	float hitH = 1 - hitT;
	float3 L = normalize( l );
	float ln = dot( L, n );
	if ( rtRelief.y > 0 && ln > 0.02f && hitH < 0.999f )
	{
		float2 rise = float2( dot( L, gu ), dot( L, gv ) ) * ( depth / max( ln, 0.2f ) );	// shift per full height
		float occ = 0;
		for ( int k = 1; k <= 8; k++ )
		{
			float ray = hitH + ( 1 - hitH ) * k / 8.0f;
			float above = tex2D( rtNormal, hitUv + rise * ( ray - hitH ), du1, du2 ).a - ray;
			occ = max( occ, above * ( 1 - k / 10.0f ) );
		}
		shadow = saturate( 1 - occ * rtRelief.y );
	}
	return hitUv;
}
"""

UNIFORMS = ("float4 inWPos : WPOS,\n\t\t\t\t\t\tuniform sampler2D rtMask,\n\t\t\t\t\t\tuniform sampler2D rtBounce,\n"
            "\t\t\t\t\t\tuniform sampler2D rtRefl,\n"
            "\t\t\t\t\t\tuniform float4 rtParams,\n\t\t\t\t\t\tuniform float4 rtParams2,\n"
            "\t\t\t\t\t\tuniform sampler2D rtNormal,\n\t\t\t\t\t\tuniform float4 rtParams3,\n"
            "\t\t\t\t\t\tuniform float4 rtRelief,\n")
CALL = "RtLight( rtMask, rtBounce, rtRefl, rtParams, rtParams2, inWPos, length( inPos ), %s, %s, rtAmbient, rtSpec )"
CALL_FF = CALL % ("lightAmbientCol", "lightDiffuseCol")
CALL_LS = (CALL % ("globalAmbient", "globalDiffuse")).replace("inWPos, length( inPos )", "float4( rtShellW, inWPos.zw ), rtShellEye")
DECL = "\tfloat3 rtAmbient;\n\tfloat3 rtSpec;\n\tfloat rtSun = "

# Shell layers for grass and moss (terrain only). See the comment inside.
SHELL_HELPER = """
// moss: 1 if the traced mask holds the surface at this distance at screen position wpos (the
// same test RtLight makes; with a coarser mask, any of the four mask pixels around counts).
float RtMaskHolds( sampler2D rtMask, float4 rtParams, float4 rtParams2, float2 wpos, float eyeDist )
{
	float2 uv = wpos * rtParams.yz;
	float tol = 0.03f * eyeDist + 0.25f;
	if ( uv.x < 0 || uv.y < 0 || uv.x > 1 || uv.y > 1 )
		return 0;
	if ( rtParams2.x < 0.5f )
		return abs( tex2D( rtMask, uv ).y - eyeDist ) <= tol ? 1 : 0;
	float2 base = floor( uv * rtParams2.yz - 0.5f );
	float2 inv = 1.0f / rtParams2.yz;
	float ok = 0;
	for ( int j = 0; j < 2; j++ )
		for ( int i = 0; i < 2; i++ )
			if ( abs( tex2D( rtMask, ( base + float2( i, j ) + 0.5f ) * inv ).y - eyeDist ) <= tol )
				ok = 1;
	return ok;
}

// --- shell layers (wumrt) -------------------------------------------------------
// Grass and moss are drawn as a stack of copies of the terrain, each pushed a little further
// out along the surface normal, and every copy keeps only the pixels that lie inside a blade
// at its height. A blade is a cone standing in a cell of a grid laid over the texture
// coordinates: random place in the cell, random height, a lean that grows towards the tip,
// and one colour (the texture's at its foot). Two grids of different cell size and direction
// overlap, so the blades never line up in rows.
// The grids are sized in world units: how many texture repeats a world unit spans is worked
// out per pixel from how texture coordinate and position change across the screen, and
// rounded to a step of the square root of two so that it holds still.
// rtShell = (grid cells per world unit, this copy's height as a share of the full height
// (0 = the ground itself), the radius of a blade's foot in cells (0 = this texture carries no
// shells), the full height in world units: positive when the blades shade each other and the
// ground from the sun, negative when not).
// Returns 0 if the pixel is to be dropped; uv = where to read the colour texture, shade = a
// brightness factor (dark at the roots, light at the tips), sun = how much of the sun reaches
// the pixel past the other blades.
float3 RtShellHash( float2 c )
{
	float3 q = float3( dot( c, float2( 127.1f, 311.7f ) ), dot( c, float2( 269.5f, 183.3f ) ), dot( c, float2( 419.2f, 371.9f ) ) );
	return frac( sin( q ) * 43758.5453f );
}

// Wind and painted colour over the grass, both from w = a position on the surface in world
// units (texture coordinate times world units per texture unit). Both are a few sines: no
// loops, bounded. rtWind = (time in seconds, wind strength, colour patch strength, 0).
// How far the wind bends the blades right now at w, 0..1: waves of gusts roll across the
// field (about 180 units apart, 30 units a second), slowly swelling and fading.
float RtGust( float2 w, float time )
{
	float roll = 0.55f + 0.45f * sin( time * 1.1f - dot( w, float2( 0.8f, 0.6f ) ) * 0.035f );
	float swell = 0.7f + 0.3f * sin( time * 0.23f + dot( w, float2( -0.6f, 0.8f ) ) * 0.013f );
	return roll * swell;
}

// A colour factor for grass at w: big soft patches (40 to 80 units across) of drier, yellower
// grass and of lusher, bluer green, and a second set of patches a little darker or lighter.
float3 RtPatches( float2 w, float strength )
{
	float a = sin( w.x * 0.072f + sin( w.y * 0.05f ) * 1.7f ) * sin( w.y * 0.083f + sin( w.x * 0.043f + 1.3f ) * 1.9f );
	float b = sin( w.x * 0.034f + sin( w.y * 0.069f + 2.1f ) * 1.5f + 0.7f ) * sin( w.y * 0.038f - 0.4f );
	float3 dry = float3( 1.3f, 1.1f, 0.55f ), lush = float3( 0.78f, 0.97f, 1.0f );
	float3 tint = lerp( float3( 1, 1, 1 ), a > 0 ? dry : lush, saturate( abs( a ) * 2.2f ) * strength );
	return tint * ( 1 + 0.2f * b * strength );
}

// The tallest blade that covers grid point g at height t (a share of the full height), or -1;
// footOut = its foot in the grid, shade = its brightness there.
float RtShellCover( float2 g0, float t, float radius, float lod, float3 wind, float time, float smoothOn, out float2 footOut, out float shade )
{
	footOut = g0;
	shade = 1;
	float best = -1;
	// The second grid is the first turned by 37 degrees with cells 1.31 times smaller
	const float2 rx = float2( 0.7986f, -0.6018f );
	const float2 ry = float2( 0.6018f, 0.7986f );
	for ( int k = 0; k < 2; k++ )
	{
		float2 g = g0;
		if ( k == 1 )
			g = float2( dot( g0, rx ), dot( g0, ry ) ) * 1.31f + 7.3f;
		float3 w = wind;
		if ( k == 1 )
			w.xy = float2( dot( wind.xy, rx ), dot( wind.xy, ry ) ) * 1.31f;
		// The four cells whose centres are nearest: a blade can reach into its neighbours
		float2 first = floor( g - 0.5f );
		for ( int j = 0; j < 2; j++ )
		{
			for ( int i = 0; i < 2; i++ )
			{
				float2 cell = first + float2( i, j );
				float3 rnd = RtShellHash( cell + k * 53.0f );
				float h = ( 0.35f + 0.65f * rnd.z ) * lod;
				float along = t / max( h, 0.001f );		// 0 at the foot, 1 at the tip
				float2 foot = cell + 0.5f + ( rnd.xy - 0.5f ) * 0.6f;
				float2 d = g - foot - ( rnd.yx - 0.5f ) * ( 0.5f * t * t );
				// wind: the blade bends along wind.xy (in this grid's own axes), more towards its
				// tip, by the gust plus a flutter of its own
				d -= w.xy * ( w.z * ( 1 + 0.25f * sin( time * 2.3f + rnd.x * 6.283f ) ) * t * t );
				float r = radius * ( 1 - along );
				// Of the blades that cover this pixel, show the tallest
				if ( along < 1 && dot( d, d ) < r * r && h > best )
				{
					best = h;
					if ( k == 1 )
					{
						foot = ( foot - 7.3f ) / 1.31f;
						foot = rx * foot.x + ry * foot.y;
					}
					footOut = foot;
					// moss shell_smooth: brightness from the cone's true height above this point, not the layer's
					float alongS = smoothOn > 0.5f ? max( along, 1 - sqrt( dot( d, d ) ) / max( radius, 1e-4f ) ) : along;
					shade = ( 0.8f + 0.4f * rnd.x ) * lerp( 0.72f, 1.45f, alongS );
				}
			}
		}
	}
	return best;
}

float RtShell( float4 rtShell, float4 rtWind, float upY, float2 texUv, float3 pos, float3 n, float3 l, out float2 uv, out float3 shade, out float sun, float calmPx, out float calm )
{
	uv = texUv;
	shade = 1;
	sun = 1;
	float coverShade = 1;
	calm = 0;
	// moss shell_smooth rides on calmPx + 1000
	float smoothOn = calmPx > 999 ? 1 : 0;
	calmPx -= 1000 * smoothOn;
	if ( rtShell.z <= 0 )
		return 1;
	float t = rtShell.y;
	float2 dux = ddx( texUv );
	float2 duy = ddy( texUv );
	float3 dpx = ddx( pos );
	float3 dpy = ddy( pos );
	// Grid cells per texture repeat, along u and along v separately: from how far the surface
	// stretches per unit of u and of v, so that cells (and blades) are round in world units even
	// where the texture is stretched, as on steep faces.
	float repeats = sqrt( ( dot( dux, dux ) + dot( duy, duy ) ) / max( dot( dpx, dpx ) + dot( dpy, dpy ), 1e-12f ) );
	float2 cells = rtShell.x / max( repeats, 1e-6f );
	float det = dux.x * duy.y - duy.x * dux.y;
	float3 pu = 0, pv = 0;
	if ( abs( det ) > 1e-14f )
	{
		// how the surface moves per unit of u and of v (pos points at the eye: its derivatives
		// are the position's, negated)
		pu = ( dpy * dux.y - dpx * duy.y ) / det;
		pv = ( dpx * duy.x - dpy * dux.x ) / det;
		cells = rtShell.x * float2( length( pu ), length( pv ) );
		// never more than eight times as many cells one way as the other (degenerate mappings)
		float m = max( cells.x, cells.y ) / 8;
		cells = max( cells, m );
	}
	// Far away, where a cell would get smaller than about three pixels (it would only sparkle),
	// the grid gets coarser instead, in steps of the square root of two, so the blades cover the
	// whole map: bigger blades in the distance rather than none.
	float2 uvPerPixel = abs( dux ) + abs( duy );
	float perPixel = max( uvPerPixel.x * cells.x, uvPerPixel.y * cells.y );		// cells per pixel
	cells /= exp2( max( ceil( log2( max( perPixel, 1e-6f ) / 0.35f ) * 2 ), 0 ) * 0.5f );
	cells = exp2( floor( log2( cells ) * 2 + 0.5f ) * 0.5f );
	// moss shell_calm (rtBlade.w = N pixels): far away a blade is only a few pixels, and the
	// spread of its brightness (dark root, bright tip, random per blade) and colour turns the
	// field into speckle. Below N pixels a cell, all of that fades towards an even tone.
	if ( calmPx > 0 )
	{
		float pxCell = 1 / max( perPixel, 1e-6f );		// continuous: before the grid is coarsened and rounded
		calm = saturate( ( calmPx - pxCell ) / ( 0.6f * calmPx ) );
		// seen at a grazing angle the blades crowd into streaks of tips and gaps: calm there too
		float graze = abs( dot( n, normalize( pos ) ) );
		calm = max( calm, saturate( ( 0.3f - graze ) / 0.2f ) );
	}
	// calm blades are cut to half their height: fewer tip pixels far away
	if ( t > 1 - 0.5f * calm )
		return 0;
	float2 g0 = texUv * cells;
	// The layers are flat slices: seen at a grazing angle their steps line up into visible
	// bands. A fixed noise over the surface (finer than a cell) moves each pixel's slice height
	// by up to half a layer, which breaks the bands into grain.
	if ( t > 0 && smoothOn > 0.5f )
	{
		// moss shell_smooth: near the camera a sixth of a cell is many pixels (blocky steps on the blade
		// outlines): the noise fades out where a cell is big on screen (none over 60 px a cell)
		float jAmp = saturate( ( 60 - 1 / max( perPixel, 1e-6f ) ) / 40 );
		t = saturate( t + ( RtShellHash( floor( g0 * 6 ) + 91 ).x - 0.5f ) * 0.06f * jAmp );
	}
	else if ( t > 0 )
		t = saturate( t + ( RtShellHash( floor( g0 * 6 ) + 91 ).x - 0.5f ) * 0.06f );
	const float lod = 1;
	// Sun shading from the other blades (rtShell.w > 0): a step from this point towards the sun,
	// up to a higher layer; if a blade stands there, it is in the way. Only the lower part of
	// the blades and the ground under them are tested (the tips see the sky).
	// Wind (rtWind.y > 0): a gust from the place on the surface, along a fixed direction of the
	// texture; up to 0.7 cells at the tip in the first grid (the second is turned and finer)
	float2 wpos = texUv * float2( length( pu ), length( pv ) );
	float3 wind0 = float3( 0.8f, 0.6f, rtWind.y > 0 ? rtWind.y * 0.7f * RtGust( wpos, rtWind.x ) : 0 );
	float2 footG, footS;
	float shadeS;
	float best = t > 0 ? RtShellCover( g0, t, min( rtShell.z, 0.45f ), lod, wind0, rtWind.x, smoothOn, footG, coverShade ) : 1;
	if ( best <= 0 )
		return 0;
	// ---- moss: moss on rock tops (rtWind.w > 0, rock textures; see wumrt_surfaces.ini) ----
	// Only where the rock faces up (upY = the world-up share of its normal) and a big soft
	// noise says so; there the blades are cut off at the mask's height, so the moss makes
	// soft cushions that thin out towards their edges, tinted green.
	float mossMask = 1;
	if ( rtWind.w > 0 )
	{
		float2 mw = wpos / 36;
		float mn = sin( mw.x * 1.7f + sin( mw.y * 1.3f ) * 1.6f ) * sin( mw.y * 1.9f + sin( mw.x * 1.1f + 0.8f ) * 1.4f );
		mossMask = saturate( smoothstep( 0.55f, 0.85f, upY ) * smoothstep( -0.25f, 0.35f, mn ) * rtWind.w );
		if ( t > mossMask * 0.999f )
			return 0;
	}
	// ---- end moss: moss on rock tops ----
	float ln = dot( l, n );
	if ( rtShell.w > 0 && t < 0.6f && ln > 0.05f && dot( pu, pu ) > 0 )
	{
		const float rise = 0.35f;
		float3 lt = l - n * ln;
		float uu = dot( pu, pu ), uv2 = dot( pu, pv ), vv = dot( pv, pv );
		float dt = uu * vv - uv2 * uv2;
		if ( dt > 1e-20f )
		{
			float a = ( dot( lt, pu ) * vv - dot( lt, pv ) * uv2 ) / dt;
			float b = ( dot( lt, pv ) * uu - dot( lt, pu ) * uv2 ) / dt;
			float2 shift = float2( a, b ) * cells * ( rise * rtShell.w / ln );
			float sl = length( shift );
			if ( sl > 3 )
				shift *= 3 / sl;
			if ( RtShellCover( g0 + shift, t + rise, min( rtShell.z, 0.45f ), lod, wind0, rtWind.x, smoothOn, footS, shadeS ) > 0 )
				sun = 0.3f;
		}
	}
	sun = lerp( sun, 0.8f, calm );
	if ( t == 0 )
	{
		// The ground under the blades is in their shade: less where the blades' own sun shadows
		// already darken it
		shade = lerp( 1, rtShell.w > 0 ? 0.8f : 0.65f, lod );
		shade = lerp( shade, 0.92f, calm );
		if ( rtWind.w > 0 )		// moss: rock ground is shaded and greened only under the moss
			shade = lerp( float3( 1, 1, 1 ), shade * float3( 0.8f, 1.0f, 0.65f ), mossMask );
		if ( rtWind.z > 0 )
			shade *= RtPatches( wpos, rtWind.z * ( 1 - 0.7f * calm ) );
		return 1;
	}
	uv = footG / cells;
	shade = lerp( coverShade, 1.0f, calm );
	if ( rtWind.w > 0 )		// moss: rock-coloured blades turned moss green
		shade *= float3( 0.62f, 1.12f, 0.42f );
	// a blade takes the patch colour at its foot, so it is one colour
	if ( rtWind.z > 0 )
		shade *= RtPatches( uv * float2( length( pu ), length( pv ) ), rtWind.z * ( 1 - 0.7f * calm ) );
	return 1;
}
"""

# ---- FixedFunction.cg: objects ----
p = cg / "FixedFunction.cg"
s = p.read_text(encoding="latin1")
rep("float4x4 BlendMat[35]\t: register(c8);\n", "float4x4 BlendMat[35]\t: register(c8);\n" + HELPER)
rep("\t\t\t\t\t\tfloat specularPower,\n\t\t\t\t\t\tout float3 outBaseCol,\n\t\t\t\t\t\tout float3 outAdditiveCol )",
    "\t\t\t\t\t\tfloat specularPower,\n\t\t\t\t\t\tfloat rtSun,\n\t\t\t\t\t\tfloat3 rtAmbient,\n\t\t\t\t\t\tfloat3 rtSpec,\n"
    "\t\t\t\t\t\tout float3 outBaseCol,\n\t\t\t\t\t\tout float3 outAdditiveCol )")
rep("\tfloat diffuse = saturate( dot( n, l ) );\n", "\tfloat diffuse = saturate( dot( n, l ) ) * rtSun;\n")
rep("\t\telse\n\t\t\tspecular = 1;\n\n\toutBaseCol = lightDiffuseCol",
    "\t\telse\n\t\t\tspecular = 1;\n\tspecular *= rtSun;\n\n\toutBaseCol = lightDiffuseCol")
rep("\t\t\t\t lightAmbientCol * materialAmbientCol +\n", "\t\t\t\t rtAmbient * materialAmbientCol +\n")
rep("\toutAdditiveCol = lightSpecularCol * materialSpecularCol * specular;\n",
    "\toutAdditiveCol = lightSpecularCol * materialSpecularCol * specular + rtSpec;\n")
rep("\tCalculateLighting(\tinNormal, inPos, inLightVector,\n",
    DECL + CALL_FF + ";\n\tCalculateLighting(\tinNormal, inPos, inLightVector,\n", count=4)
# RtSmooth is not called: tried on 2026-11-14, it drew stripes along the worm's triangles
# (the traced light is already blended across triangles by the filter, so rescaling it per
# triangle puts the triangles back). Smooth normals have to come from the tracer instead.
rep("\t\t\t\t\t\tmaterialFresnelPower, specularPower,\n\t\t\t\t\t\tbaseCol, additiveCol );",
    "\t\t\t\t\t\tmaterialFresnelPower, specularPower, rtSun, rtAmbient, rtSpec,\n\t\t\t\t\t\tbaseCol, additiveCol );", count=4)
rep("uniform float4x4 materialMatrix,\n", "uniform float4x4 materialMatrix,\n\t\t\t\t\t\t" + UNIFORMS, count=4)
# The two textured variants light with the normal-mapped normal (rtParams3.x = strength).
for name in ("void FFFragmentMainTexLit(", "void FFFragmentMainTexLitCol("):
    start = s.index(name)
    call = "\tCalculateLighting(\tinNormal, inPos, inLightVector,\n"
    at = s.index(call, start)
    assert at - start < 3000, name
    s = (s[:at] + "\tfloat rtReliefShadow;\n"
         "\tfloat2 rtUv = RtRelief( rtNormal, inTexCoord0, inNormal, inPos, -inLightVector, rtRelief, rtReliefShadow );\n"
         "\trtSun *= rtReliefShadow;\n"
         "\tfloat3 rtN = RtBump( rtNormal, rtUv, inNormal, inPos, rtParams3.x );\n"
         "\trtAmbient *= RtHemi( rtN, inNormal, rtParams3 );\n"
         "\tCalculateLighting(\trtN, inPos, inLightVector,\n"
         + s[at + len(call):])
    # and the colour texture is read where the relief says
    old = "tex2D( texture0, inTexCoord0 )"
    at2 = s.index(old, start)
    assert at2 - start < 4000, name
    s = s[:at2] + "tex2D( texture0, rtUv, ddx( inTexCoord0 ), ddy( inTexCoord0 ) )" + s[at2 + len(old):]
p.write_text(s, encoding="latin1", newline="")


# Characters (wumrt_characters.ini): soft skin, light through thin parts, rim light, catchlights.
CHAR_HELPER = """
// --- characters (wumrt) -------------------------------------------------------------
// The worms are the stars of every shot, lit like animated-film characters:
// - light wrap: sunlight reaches a little past the line where the skin turns away from the
//   sun, warm-tinted, as in skin where light scatters under the surface;
// - light through thin parts: for skin turned away from the sun the tracer measured how much
//   body lies between the point and the sun (rtRefl.w = minus the share of light that gets
//   through, 0 where none does), and that glows warm;
// - rim light: a soft light along the edge the viewer sees, as strong as the point sees the
//   sky (the mask's z), so it does not glow in caves; warmer where the sun is behind;
// - catchlights: a small sharp highlight on the eyes, from above and a little from the sun.
// rtChar = (what this draw is: 0 = not a character, 1 = skin, 2 = skin whose texture also
// holds the eyes (their near-white texels), 3 = an eye; light wrap; rim light; light through
// thin parts), strengths 0 = off. rtChar2 = (catchlight strength, the world's up direction in
// eye space). The tracer's sun visibility on skin turned away from the sun is the far side's.
void RtSkin( float4 rtChar, float4 rtChar2, float4 rtChar3, sampler2D rtMask, sampler2D rtRefl, float4 rtParams, float4 rtParams2,
			 float4 wpos, float eyeDist, float3 inNormal, float3 inCamera, float3 inLight, float3 lightDiffuseCol,
			 float3 lightAmbientCol, float rtSun, float3 texCol, float2 hairUv, inout float3 baseCol, inout float3 additiveCol )
{
	if ( rtChar.x < 0.5f || rtParams.x < 0.5f )
		return;
	float sky = 1;
	float trans = 0;
	float2 uv = wpos.xy * rtParams.yz;
	float tol = 0.03f * eyeDist + 0.25f;
	if ( rtParams2.x < 0.5f )
	{
		float4 m = tex2D( rtMask, uv );
		if ( abs( m.y - eyeDist ) <= tol )
		{
			sky = m.z;
			trans = max( -tex2D( rtRefl, uv ).w, 0 );
		}
	}
	else
	{
		float2 st = uv * rtParams2.yz - 0.5f;
		float2 base = floor( st );
		float2 f = st - base;
		float2 inv = 1.0f / rtParams2.yz;
		float2 sum = float2( 0, 0 );
		float wsum = 0;
		for ( int j = 0; j < 2; j++ )
		{
			for ( int i = 0; i < 2; i++ )
			{
				float2 tc = ( base + float2( i, j ) + 0.5f ) * inv;
				float4 m = tex2D( rtMask, tc );
				float w = ( i == 0 ? 1 - f.x : f.x ) * ( j == 0 ? 1 - f.y : f.y ) + 0.001f;
				if ( abs( m.y - eyeDist ) <= tol )
				{
					sum += float2( m.z, max( -tex2D( rtRefl, tc ).w, 0 ) ) * w;
					wsum += w;
				}
			}
		}
		if ( wsum > 0 )
		{
			sky = sum.x / wsum;
			trans = sum.y / wsum;
		}
	}
	float3 n = normalize( inNormal );
	float3 v = normalize( inCamera );
	float3 l = normalize( -inLight );
	float3 up = rtChar2.yzw;
	float ndl = dot( n, l );
	float behind = saturate( dot( -v, l ) );		// 1 when the sun is straight behind the subject
	const float3 warm = float3( 1.0f, 0.45f, 0.3f );
	if ( rtChar.w < 0 )
	{
		// Debug view (skin_translucency < 0): red = light through the body, green = sky
		// visibility, blue = sun visibility, as the tracer left them
		baseCol = float3( 0, 0, 0 );
		additiveCol = float3( trans, sky, rtSun );
		return;
	}
	if ( rtChar.x > 4.5f )
	{
		// Accessories (caps, helmets, hair): no skin light, but the same sky-fed rim as the
		// skin so the whole character reads as one shape, in a neutral colour, and a broad
		// soft sheen of the sun
		float rimA = pow( 1 - saturate( dot( n, v ) ), 3 ) * sky * ( 0.6f + 0.4f * saturate( dot( n, up ) + 0.5f ) );
		float3 rimColA = lerp( lightAmbientCol * 1.2f, lightDiffuseCol * rtSun, behind );
		baseCol += rimColA * ( rimA * rtChar.z );
		float3 hA = normalize( l + v );
		additiveCol += lightDiffuseCol * ( pow( saturate( dot( n, hA ) ), 12 ) * rtSun * 0.25f * rtChar.z );
		if ( rtChar.x > 5.5f && rtChar.w > 0 )
		{
			// Hair (hair_sheen = rtChar.w): strands run down the head (the world's up, flattened
			// onto the surface), so the light makes a band across them, as on a cartoon afro.
			// The band fades out on the crown (no strand direction there: it would make a pale
			// cap), is broken into chunky curls along the texture (stays on the model, no fine
			// fur), and takes the hair's own colour; sun where it reaches, the sky softly in shade.
			float3 tH = up - n * dot( n, up );
			float tLen = length( tH );
			tH /= max( tLen, 1e-3f );
			float side = smoothstep( 0.35f, 0.8f, tLen );		// 0 on the crown, 1 from ~45 degrees down
			float tS = dot( tH, hA );
			float bandS = smoothstep( 0.35f, 0.85f, pow( saturate( 1 - tS * tS ), 10 ) ) * saturate( ndl * 2 + 0.2f ) * rtSun;
			float3 hU = normalize( up + v );
			float tU = dot( tH, hU );
			float bandU = smoothstep( 0.35f, 0.85f, pow( saturate( 1 - tU * tU ), 10 ) ) * sky;
			float curls = 1;
			if ( any( hairUv != float2( 0, 0 ) ) )
			{
				float2 q = hairUv * 4.0f * 6.2832f;
				float c = sin( q.x + 1.6f * sin( q.y * 0.5f ) ) * sin( q.y + 1.3f * sin( q.x * 0.7f ) );
				curls = 0.25f + 0.75f * smoothstep( -0.2f, 0.5f, c );
			}
			float3 hue = texCol / max( max( texCol.r, max( texCol.g, texCol.b ) ), 0.03f );
			float3 tint = lerp( hue, float3( 1, 1, 1 ), 0.2f );
			additiveCol += ( lightDiffuseCol * ( bandS * 0.3f ) + lightAmbientCol * ( bandU * 0.12f ) ) * tint * ( side * curls * rtChar.w );
			baseCol += rimColA * tint * ( rimA * 0.3f * rtChar.w );
		}
		return;
	}
	if ( rtChar.x > 3.5f )
	{
		// Foliage (leaves, bushes, grass and flower cut-outs). Sunlight through the leaf where
		// the sun is behind it (the tracer found the far side lit), stronger looking into the
		// sun, tinted warm yellow-green: multiplied by the leaf texture it glows like a backlit
		// leaf in a film. A soft wrap keeps canopies from looking flat.
		const float3 glowTint = float3( 1.15f, 1.2f, 0.5f );
		baseCol += lightDiffuseCol * glowTint * ( trans * ( 0.35f + 0.65f * behind ) * rtChar.w * 1.5f );
		float wl = rtChar.y;
		float wrappedL = saturate( ( ndl + wl ) / ( 1 + wl ) );
		baseCol += lightDiffuseCol * float3( 0.9f, 1.0f, 0.6f ) * ( max( wrappedL - saturate( ndl ), 0 ) * rtSun );
		return;
	}
	if ( rtChar.x < 2.5f )
	{
		float w = rtChar.y;
		// Skin in shade stays warm (light that went under the skin comes out reddened): the
		// light falling on it keeps its brightness but takes a warm hue instead of the colour
		// of what is around (green grass, blue sky)
		const float3 LUM = float3( 0.3f, 0.59f, 0.11f );
		float shade = 1 - saturate( ndl ) * rtSun;
		float3 warmHue = float3( 1.18f, 0.94f, 0.82f );
		float3 warmed = dot( baseCol, LUM ) * warmHue / dot( warmHue, LUM );
		baseCol = lerp( baseCol, warmed, saturate( w ) * 0.8f * shade );
		float wrapped = saturate( ( ndl + w ) / ( 1 + w ) );
		baseCol += lightDiffuseCol * warm * ( max( wrapped - saturate( ndl ), 0 ) * rtSun );
		if ( rtChar3.x > 0 )
		{
			// skin_terminator (rtChar3.x): where the skin turns away from the sun it goes a
			// saturated warm red, as in film skin (light scattered under the skin comes out at the
			// light's edge): one broad soft band, centred a little on the shadow side, no detail
			float term = 1 - smoothstep( 0.0f, 0.4f, abs( ndl + 0.08f ) );
			baseCol += lightDiffuseCol * float3( 0.5f, 0.12f, 0.05f ) * ( term * rtSun * rtChar3.x );
		}
		baseCol += lightDiffuseCol * warm * ( trans * saturate( -ndl * 3 ) * ( 0.4f + 0.6f * behind ) * rtChar.w );
		float rim = pow( 1 - saturate( dot( n, v ) ), 3 ) * sky * ( 0.6f + 0.4f * saturate( dot( n, up ) + 0.5f ) );
		float3 rimCol = lerp( lightAmbientCol * 1.3f, lightDiffuseCol * float3( 1.2f, 0.95f, 0.75f ) * rtSun, behind );
		baseCol += rimCol * ( rim * rtChar.z );
	}
	if ( rtChar.x > 2.5f && rtChar2.x > 0 )
	{
		// Catchlights: the pupil texture has a small glint painted in, which the game's lighting
		// dims to grey; it is shown at full brightness, as a film character's eyes catch light
		float glint = saturate( ( min( texCol.r, min( texCol.g, texCol.b ) ) - 0.6f ) / 0.2f );
		additiveCol += float3( 1, 1, 1 ) * ( glint * rtChar2.x * ( 0.6f + 0.4f * sky ) );
	}
}
"""
CHAR_UNIFORMS = "\t\t\t\t\t\tuniform float4 rtChar,\n\t\t\t\t\t\tuniform float4 rtChar2,\n\t\t\t\t\t\tuniform float4 rtChar3,\n"
p = cg / "FixedFunction.cg"
s = p.read_text(encoding="latin1")
rep("\nvoid CalculateLighting(", CHAR_HELPER + "\nvoid CalculateLighting(")
rep("\t\t\t\t\t\tuniform float4 rtParams3,\n", "\t\t\t\t\t\tuniform float4 rtParams3,\n" + CHAR_UNIFORMS, count=4)
for name, tex in (("void FFFragmentMainLit(", "float3( 0.5f, 0.5f, 0.5f )"),
                  ("void FFFragmentMainTexLit(", "tex2D( texture0, inTexCoord0 ).rgb"),
                  ("void FFFragmentMainLitCol(", "float3( 0.5f, 0.5f, 0.5f )"),
                  ("void FFFragmentMainTexLitCol(", "tex2D( texture0, inTexCoord0 ).rgb")):
    start = s.index(name)
    end = "\t\t\t\t\t\tbaseCol, additiveCol );\n"
    at = s.index(end, start) + len(end)
    assert at - start < 3500, name
    s = (s[:at] + "\tRtSkin( rtChar, rtChar2, rtChar3, rtMask, rtRefl, rtParams, rtParams2, inWPos, length( inPos ), inNormal, inPos,\n"
         "\t\t\tinLightVector, lightDiffuseCol, lightAmbientCol, rtSun, " + tex + ", "
         + ("inTexCoord0" if "Tex" in name else "float2( 0, 0 )") + ", baseCol, additiveCol );\n" + s[at:])
p.write_text(s, encoding="latin1", newline="")

# ---- FixedFunction.cg: smoke puffs lit like soft volumes (wumrt.c sets rtSmoke for smoke only) ----
# rtSmoke = (on, strength, texture step for the alpha slope, slope gain; negative flips v).
# rtSmokeSun = (direction towards the sun in view space, x right, y up, z towards the eye; visibility).
# rtSmokeSunCol = (sun colour, debug split: only pixels left of this x are lit, 0 = all); rtSmokeAmb = (ambient colour, how much the underside keeps).
# rtSmokeFx = (brightest effect light in view space, its radius), rtSmokeFxCol = (its power, z sign).
# The puff's alpha slope gives a normal that bends out at its edges and along its billows, so
# the sunny side is bright, the far side falls off softly and the underside is darker.
p = cg / "FixedFunction.cg"
s = p.read_text(encoding="latin1")
rep("""	FFVertexMainTex(	inPos, inTexCoord0,
						outPos, outTexCoord0,
						model, view, projection, texTransform );
	outColour = inColour;
}""", """	FFVertexMainTex(	inPos, inTexCoord0,
						outPos, outTexCoord0,
						model, view, projection, texTransform );
	outColour = inColour;
	outVPos = mul( mul( float4( inPos, 1 ), model ), view ).xyz;
}""")
rep("""							out float4 outColour : COLOR,
							uniform float4x4 model,
							uniform float4x4 view,
							uniform float4x4 projection,
							uniform float4x4 texTransform )
{
	FFVertexMainTex(""", """							out float4 outColour : COLOR,
							out float3 outVPos : TEXCOORD1,
							uniform float4x4 model,
							uniform float4x4 view,
							uniform float4x4 projection,
							uniform float4x4 texTransform )
{
	FFVertexMainTex(""")
rep("""void FFFragmentMainTexCol(	float2 inTexCoord0 : TEXCOORD0,
							float4 inCol : COLOR,
							uniform sampler2D texture0,
							out float4 outCol : COLOR )
{
	outCol = tex2D( texture0, inTexCoord0 ) * inCol;
}""", """void FFFragmentMainTexCol(	float2 inTexCoord0 : TEXCOORD0,
							float4 inCol : COLOR,
							float3 inVPos : TEXCOORD1,
							float4 inWPos : WPOS,
							uniform sampler2D texture0,
							uniform float4 rtSmoke,
							uniform float4 rtSmokeSun,
							uniform float4 rtSmokeSunCol,
							uniform float4 rtSmokeAmb,
							uniform float4 rtSmokeFx,
							uniform float4 rtSmokeFxCol,
							out float4 outCol : COLOR )
{
	outCol = tex2D( texture0, inTexCoord0 ) * inCol;
	if ( rtSmoke.x > 0.5f && ( rtSmokeSunCol.w <= 0 || inWPos.x < rtSmokeSunCol.w ) )
	{
		float d = rtSmoke.z;
		float ax = tex2D( texture0, inTexCoord0 + float2( d, 0 ) ).a - tex2D( texture0, inTexCoord0 - float2( d, 0 ) ).a;
		float ay = tex2D( texture0, inTexCoord0 + float2( 0, d ) ).a - tex2D( texture0, inTexCoord0 - float2( 0, d ) ).a;
		float3 n = normalize( float3( -ax * abs( rtSmoke.w ), -ay * rtSmoke.w, 1.0f ) );
		float wrap = saturate( ( dot( n, rtSmokeSun.xyz ) + 0.5f ) / 1.5f );
		float up = saturate( n.y * 0.7f + 0.5f );
		float3 light = rtSmokeAmb.rgb * lerp( rtSmokeAmb.w, 1.0f, up ) + rtSmokeSunCol.rgb * ( wrap * wrap * rtSmokeSun.w );
		float3 tl = rtSmokeFx.xyz - inVPos;
		float d2 = dot( tl, tl );
		tl.z *= rtSmokeFxCol.w;
		float fw = saturate( ( dot( n, tl * rsqrt( d2 + 1e-4f ) ) + 0.7f ) / 1.7f );
		light += rtSmokeFxCol.rgb * ( fw / ( d2 + rtSmokeFx.w * rtSmokeFx.w ) );
		outCol.rgb *= light * rtSmoke.y;
	}
}""")
p.write_text(s, encoding="latin1", newline="")

# ---- Landscape.cg: terrain ----
p = cg / "Landscape.cg"
s = p.read_text(encoding="latin1")
rep("// If we're in shadow, return zero, otherwise return 1\n", HELPER + SHELL_HELPER + "\n// If we're in shadow, return zero, otherwise return 1\n")
# Shell layers: the vertex programs push the mesh out along its normals by rtShell.x (0 for
# the game's own draw); the harness repeats grass draws with growing offsets.
SHELL_UNIFORM = "\t\t\t\t\t\tuniform float4 rtShell,\n"
WIND_UNIFORM = "\t\t\t\t\t\tuniform float4 rtWind,\n"
# characters stream: backlit blades, rtBlade = (glow strength, tip highlight, moss shell_foot, 0)
WIND_UNIFORM += "\t\t\t\t\t\tuniform float4 rtBlade,\n"
rep("\t\t\t\t\t\tuniform float4x4 texTransform,\n\t\t\t\t\t\tuniform float4x4 shadowMatrix )\n{\n\tfloat4x4 modelView, modelViewProjection;\n",
    "\t\t\t\t\t\tuniform float4x4 texTransform,\n" + SHELL_UNIFORM +
    "\t\t\t\t\t\tuniform float4x4 shadowMatrix )\n{\n\tfloat4x4 modelView, modelViewProjection;\n"
    "\tinPos.xyz += inNormal * rtShell.x;\n"
    "\t// wumrt scatter draws: rtShell = (0, time, wind strength, 1). A tuft vertex's colour alpha\n"
    "\t// is 1 at the root and 0 at the tip; the tip sways with the same gusts as the shells.\n"
    "\tif ( rtShell.w > 0.5f )\n\t{\n"
    "\t\tfloat tip = 1 - inColour.a;\n"
    "\t\tfloat gust = ( 0.55f + 0.45f * sin( rtShell.y * 1.1f - dot( inPos.xz, float2( 0.8f, 0.6f ) ) * 0.035f ) )\n"
    "\t\t\t* ( 0.7f + 0.3f * sin( rtShell.y * 0.23f + dot( inPos.xz, float2( -0.6f, 0.8f ) ) * 0.013f ) );\n"
    "\t\tfloat flutter = 0.25f * sin( rtShell.y * 2.3f + inPos.x * 0.7f + inPos.z * 0.5f );\n"
    "\t\tinPos.xz += float2( 0.8f, 0.6f ) * ( tip * rtShell.z * 1.6f * ( gust + flutter ) );\n"
    "\t\tinColour.a = 1;\n\t}\n")
rep("\toutTexCoord0 = mul( inTexCoord0, texTransform );\n\toutColour = inColour;\n",
    "\toutTexCoord0 = mul( inTexCoord0, texTransform );\n"
    "\t// wumrt moss: how much the surface faces world up, for moss on rock tops (z is unused)\n"
    "\toutTexCoord0.z = normalize( mul( float4( inNormal, 0 ), model ).xyz ).y;\n"
    "\t// wumrt moss decor (scatter draws only): tex coord z >= 1 means drawn in the vertex colour alone\n"
    "\t// (z - 1 = the item's size); decor_min_px N > 0 rides in rtShell.w = 1 + N: w = 2 + size / N\n"
    "\toutTexCoord0.w = rtShell.w > 0.5f ? ( rtShell.w > 1.5f && inTexCoord0.z > 0.5f ? 2 + ( inTexCoord0.z - 1 ) / ( rtShell.w - 1 ) : min( inTexCoord0.z, 1 ) ) : 0;\n"
    "\toutColour = inColour;\n")
rep("\t\t\t\t\t\tuniform float4x4 texTransform,\n\t\t\t\t\t\tuniform float4x4 shadowMatrix )\n{\n\tLandscapeVertexMain(",
    "\t\t\t\t\t\tuniform float4x4 texTransform,\n" + SHELL_UNIFORM +
    "\t\t\t\t\t\tuniform float4x4 shadowMatrix )\n{\n\tLandscapeVertexMain(")
rep("\t\t\t\t\t\t model, view, projection, globalLightDir, texTransform, shadowMatrix );",
    "\t\t\t\t\t\t model, view, projection, globalLightDir, texTransform, rtShell, shadowMatrix );")
rep("LandscapeFragmentMain(\tfloat4 inTexCoord0 : TEXCOORD0,", "LandscapeFragmentMain(\t" + UNIFORMS + SHELL_UNIFORM + WIND_UNIFORM + "\t\t\t\t\t\tfloat4 inTexCoord0 : TEXCOORD0,")
rep("\t// If the current pixel is outside the shadow map, then it's not in shadow\n\tif ( shadowPosWithDivide.x < 0",
    "\t// A blade pixel takes the traced light of the ground at its own foot: the point this layer\n"
    "\t// was pushed out from (inPos runs from the point to the eye, so the foot is at inPos + n h),\n"
    "\t// found on screen through the projection (x/z and y/z change linearly across the screen).\n"
    "\t// It used to read the ground behind it along the line of sight, at a distance guessed from\n"
    "\t// a flat ground; where the guess missed the mask's distance check (slopes, grazing views,\n"
    "\t// the coarse mask) the pixel fell back to full sun, which flickered lit inside shadows as\n"
    "\t// the camera moved. Where the foot is hidden or off screen, the old way is kept.\n"
    "\tfloat2 rtShellW = inWPos.xy;\n"
    "\tfloat rtShellEye = length( inPos );\n"
    "\tif ( rtShell.y > 0 && rtParams.x > 0.5f )\n\t{\n"
    "\t\tfloat3 rtFoot = inPos + normalize( inNormal ) * ( abs( rtShell.w ) * rtShell.y );\n"
    "\t\tfloat2 rtQ = inPos.xy / inPos.z;\n"
    "\t\tfloat2 rtDq = float2( ddx( rtQ.x ), ddy( rtQ.y ) );\n"
    "\t\tfloat2 rtK = float2( ddx( inWPos.x ), ddy( inWPos.y ) ) / ( sign( rtDq ) * max( abs( rtDq ), 1e-7f ) );\n"
    "\t\tfloat2 rtFw = inWPos.xy + ( rtFoot.xy / rtFoot.z - rtQ ) * rtK;\n"
    "\t\tif ( rtBlade.z > 0.5f && RtMaskHolds( rtMask, rtParams, rtParams2, rtFw, length( rtFoot ) ) > 0.5f )\n\t\t{\n"
    "\t\t\trtShellW = rtFw;\n\t\t\trtShellEye = length( rtFoot );\n\t\t}\n"
    "\t\telse\n"
    "\t\t\trtShellEye += abs( rtShell.w ) * rtShell.y / max( abs( dot( normalize( inNormal ), normalize( inPos ) ) ), 0.25f );\n"
    "\t}\n"
    + DECL + CALL_LS + ";\n"
    "\tif ( rtParams.x > 0.5f )\n\t{\n\t\t// Traced sun visibility replaces the shadow map\n\t\tfShadowScale = rtSun;\n\t}else\n"
    "\t// If the current pixel is outside the shadow map, then it's not in shadow\n\tif ( shadowPosWithDivide.x < 0")
rep("\tbaseCol = globalDiffuse * diffuse + globalAmbient;\n", "\tbaseCol = globalDiffuse * diffuse + rtAmbient;\n")
rep("\tadditiveCol = globalSpecular * materialSpecularCol * specular;\n",
    "\tadditiveCol = globalSpecular * materialSpecularCol * specular + rtSpec;\n")
rep("HeightMapFragmentMain(\tfloat4 inTexCoord0 : TEXCOORD0,", "HeightMapFragmentMain(\t" + UNIFORMS + SHELL_UNIFORM + WIND_UNIFORM + "\t\t\t\t\t\tfloat4 inTexCoord0 : TEXCOORD0,")
rep("\tLandscapeFragmentMain( inTexCoord0, inPos, inNormal,",
    "\tLandscapeFragmentMain( inWPos, rtMask, rtBounce, rtRefl, rtParams, rtParams2, rtNormal, rtParams3, rtRelief, rtShell, rtWind, rtBlade, inTexCoord0, inPos, inNormal,")
# moss: heightmap terrain passes a white vertex colour; decor (scatter draws, w > 0.5) keeps its own
rep(" inLightVector, float4(1,1,1,inVertexColour.a), inShadowPos,",
    " inLightVector, inTexCoord0.w > 0.5f ? inVertexColour : float4(1,1,1,inVertexColour.a), inShadowPos,")
rep("\tfloat3 n = normalize( inNormal );\n",
    "\tfloat rtReliefShadow;\n"
    "\tfloat2 rtUv = RtRelief( rtNormal, inTexCoord0.xy, inNormal, inPos, -inLightVector, rtRelief, rtReliefShadow );\n"
    "\tfShadowScale *= rtReliefShadow * rtShellSun;\n"
    "\tfloat3 n = RtBump( rtNormal, rtUv, inNormal, inPos, rtParams3.x );\n"
    "\trtAmbient *= RtHemi( n, inNormal, rtParams3 );\n")
rep("\t// Test for being in shadow before doing the lighting calculations\n",
    "\tfloat2 rtShellUv;\n\tfloat3 rtShellShade;\n\tfloat rtShellSun;\n\tfloat rtShellCalm;\n"
    "\tif ( RtShell( rtShell, rtWind, inTexCoord0.z, inTexCoord0.xy, inPos, normalize( inNormal ), normalize( -inLightVector ), rtShellUv, rtShellShade, rtShellSun, rtBlade.w, rtShellCalm ) < 0.5f )\n\t\tdiscard;\n\n"
    "\t// Test for being in shadow before doing the lighting calculations\n")
rep("\tfloat4 texCol = tex2D( texture0, inTexCoord0.xy );\n    outCol = float4( saturate( baseCol * texCol.rgb + additiveCol ), texCol.a ) * inVertexColour;",
    "\tfloat4 texCol = tex2D( texture0, rtShellUv + rtUv - inTexCoord0.xy, ddx( inTexCoord0.xy ) * ( 1 + 6 * rtShellCalm ), ddy( inTexCoord0.xy ) * ( 1 + 6 * rtShellCalm ) );\n"
    "\t// moss decor_min_px: a decor item under its cut-off (N to 1.35 N pixels, per item) is not drawn; up to\n"
    "\t// 2 N pixels its colour blends into the ground's (the terrain texture at its foot, blurred), so it never pops\n"
    "\tfloat rtDecUpp = max( min( length( ddx( inPos ) ), length( ddy( inPos ) ) ), 1e-6f );\n"
    "\tfloat rtDecF = 1;\n"
    "\tif ( inTexCoord0.w > 1.5f )\n\t{\n"
    "\t\tfloat rtDecR = ( inTexCoord0.w - 2 ) / rtDecUpp;\n"
    "\t\tfloat rtDecTh = 1 + 0.35f * frac( inTexCoord0.w * 137.13f );\n"
    "\t\tif ( rtDecR < rtDecTh )\n\t\t\tdiscard;\n"
    "\t\trtDecF = saturate( ( rtDecR - rtDecTh ) / ( 2 - rtDecTh ) );\n\t}\n"
    "\tif ( inTexCoord0.w > 0.5f )\t\t// wumrt moss decor: flowers, mushrooms, shells, vines in their vertex colours\n\t{\n"
    "\t\tfloat3 rtDecGround = tex2Dbias( texture0, float4( inTexCoord0.xy, 0, 7 ) ).rgb * 0.85f;\n"
    "\t\ttexCol = float4( lerp( rtDecGround, float3( 1, 1, 1 ), rtDecF ), 1 );\n"
    "\t\tinVertexColour = lerp( float4( 1, 1, 1, 1 ), inVertexColour, rtDecF );\n\t}\n"
    "\ttexCol.rgb *= rtShellShade;\n"
    # ---- characters stream: backlit blades (rtBlade; off unless blade_glow > 0) ----
    "\t// Backlit blades (characters stream): with the sun behind the grass as seen from the\n"
    "\t// camera, light comes through the blades, warm yellow-green, more towards the thin tips\n"
    "\t// and only where the traced sun reaches; plus a soft bright rim on the tips\n"
    "\tif ( rtBlade.x > 0 && rtShell.z > 0 && rtShell.y > 0 )\n\t{\n"
    "\t\tfloat3 rtBl = normalize( -inLightVector );\n"
    "\t\tfloat rtBehind = saturate( dot( -normalize( inPos ), rtBl ) );\n"
    "\t\tfloat rtThin = 0.35f + 0.65f * rtShell.y;\n"
    "\t\tfloat rtThrough = rtSun * lerp( 0.5f, 1.0f, rtShellSun ) * rtBehind * rtBehind * rtThin * ( 1 - 0.8f * rtShellCalm );\n"
    "\t\tbaseCol += globalDiffuse * float3( 1.15f, 1.2f, 0.5f ) * ( rtThrough * rtBlade.x );\n"
    "\t\tadditiveCol += globalDiffuse * texCol.rgb * float3( 1.1f, 1.1f, 0.7f ) * ( rtBlade.y * rtSun * rtBehind * saturate( rtShell.y * 3 - 2 ) * ( 1 - rtShellCalm ) );\n"
    "\t}\n"
    # ---- end characters stream block ----
    "    outCol = float4( saturate( baseCol * texCol.rgb + additiveCol ), texCol.a ) * inVertexColour;")
p.write_text(s, encoding="latin1", newline="")

# Stylised sea (water_style > 0): rtRefl.a = 1 + how far the camera ray runs under the water
# to the seabed (wumrt_trace.comp), so shallow water turns turquoise and deep water a saturated
# blue, a soft chunky foam band rolls in where the water is shallow (shores, around rocks), and
# the sun leaves bright glints on the ripples for the film post's bloom. The game's own water
# brightness scales it all, so night levels stay dark. Fixed-size loops only.
WATER_STYLE = r"""// film-post (refl_linear = 3): the sea's mirrored light through a smooth 4 x 4 cubic B-spline
// over the reflection texels that show the sea (a > 0.5), so a 0.25 reflection has no blocks.
// Texels that do not show the sea (land, a hull) take no part. a: from the nearest sea texel.
float RtBs( float t, int k )
{
	float t2 = t * t, t3 = t2 * t;
	return k == 0 ? ( 1 - t ) * ( 1 - t ) * ( 1 - t ) / 6.0f
	     : k == 1 ? ( 3 * t3 - 6 * t2 + 4 ) / 6.0f
	     : k == 2 ? ( -3 * t3 + 3 * t2 + 3 * t + 1 ) / 6.0f
	     : t3 / 6.0f;
}

float4 RtReflCubic( sampler2D rtRefl, float2 uv, float2 texel )
{
	float2 st = uv / texel - 0.5f;
	float2 b = floor( st );
	float2 f = st - b;
	float3 sum = float3( 0, 0, 0 );
	float ws = 0;
	float4 nearest = float4( 0, 0, 0, 0 );
	float bestW = -1;
	for ( int j = 0; j < 4; j++ )
	{
		float wy = RtBs( f.y, j );
		for ( int i = 0; i < 4; i++ )
		{
			float4 t = tex2D( rtRefl, ( b + float2( i - 1, j - 1 ) + 0.5f ) * texel );
			float w = RtBs( f.x, i ) * wy;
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
	if ( ws > 0.05f )
		return float4( sum / ws, nearest.a );
	return tex2D( rtRefl, uv );
}

// textures (refl_linear = 1): the sea's mirrored light from the 4 nearest reflection texels that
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
float4 RtWaterStyle( float4 rtWater, float4 rtR, float4 rtR0, float fres, float3 game, float3 nm,
                     float3 eye, float2 uv, float time, sampler2D nmap )
{
	// Depth along the view ray (steady lookup; the ripple-shifted one if that missed the sea)
	float d = ( rtR0.a > 0.5f ? rtR0.a : rtR.a ) - 1;
	float h = d * abs( eye.y );                          // depth straight down
	float k = rtWater.x;
	// How bright the game paints its sea here (dark at night, bright by day)
	float lum = dot( game, float3( 0.2126f, 0.7152f, 0.0722f ) );
	float bright = clamp( lum / 0.32f, 0.15f, 1.3f );
	float deep = 1 - exp( -d / 32.0f );
	float3 shallowC = float3( 0.22f, 0.86f, 0.80f );
	float3 midC = float3( 0.05f, 0.52f, 0.72f );
	float3 deepC = float3( 0.04f, 0.28f, 0.60f );
	float3 body = lerp( lerp( shallowC, midC, saturate( deep * 2 ) ), deepC, saturate( deep * 2 - 1 ) );
	// Ripples shade the body a little (broad, not fine)
	body *= 0.88f + 0.24f * saturate( nm.y * 0.5f + 0.5f );
	body *= bright;
	// Dark (night, dusk) seas keep the game's own hue with the depth's light and dark: the bright
	// palette only fully takes over where the game paints its sea bright (day)
	float3 hue = game * ( dot( body, float3( 0.2126f, 0.7152f, 0.0722f ) ) / max( lum, 0.01f ) );
	body = lerp( hue, body, smoothstep( 0.3f, 0.6f, lum ) );
	// Less mirror than the game's Fresnel: on bright days the sky would hide the colours
	float3 c = lerp( lerp( game, body, saturate( k ) ), rtR.rgb, saturate( fres ) * lerp( 1.0f, 0.6f, saturate( k ) ) );
	// Shore foam: chunky soft blobs from a slow, coarse sample of the ripple map (its values sit
	// near 0.5, so they are spread to 0..1 first), in rings that roll in towards the shore and
	// thin out over about 10 units of depth, plus a broken rim right at the shore.
	float n1 = tex2D( nmap, uv * 0.11f + time * float2( 0.011f, 0.007f ) ).r;
	float n2 = tex2D( nmap, uv * 0.23f - time * float2( 0.006f, 0.013f ) ).g;
	float blob = saturate( ( n1 * 0.6f + n2 * 0.4f - 0.38f ) * 4.0f );
	float band = 0.5f + 0.5f * sin( h * 0.9f - time * 1.6f + blob * 3.0f );
	float near = saturate( 1 - h / 10.0f );
	float lip = saturate( 1 - h / 2.0f );
	float f = smoothstep( 0.42f, 0.6f, near * near * ( 0.5f + 0.5f * band ) * ( 0.55f + 0.65f * blob ) );
	f = max( f, smoothstep( 0.45f, 0.7f, lip + blob * 0.35f - 0.15f ) ) * ( d < 8000.0f ? 1.0f : 0.0f );
	float3 foamC = float3( 1.0f, 1.0f, 1.0f ) * clamp( bright * 1.05f, 0.3f, 1.4f );
	f *= saturate( k );
	c = lerp( c, foamC, f );
	// Sun glints on the ripples: a tight highlight of the sun, strong enough for bloom
	float3 n = normalize( float3( nm.x * 0.55f, 1.0f, nm.y * 0.55f ) );
	float3 hv = normalize( rtWater.yzw - eye );
	float g = pow( saturate( dot( n, hv ) ), 2000.0f );
	float day = saturate( rtWater.z * 4.0f ) * saturate( lum * 3.0f );
	c += float3( 1.0f, 0.95f, 0.82f ) * g * 6.0f * k * day * ( 1 - f );
	// a: foam and deep water are opaque (the game's sea is see-through, and over open sea only
	// a pale backdrop lies behind it); the clear shallows stay see-through to the seabed
	return float4( c, max( f, saturate( deep * 1.3f ) * saturate( k ) ) );
}

"""
# ---- edges (stream "edges"): sculpted soil where the terrain turns over -------------------
# Explosions cut the landscape into hard walls. Where the ground turns from up-facing into a
# wall over a tight convex bend (the cut's lip), the soil gets a soft, light bevel band that
# catches the sun; the wall below gets a darker, richer colour, concave creases darken, and
# lips/walls get a sky rim light. Curvature comes from screen derivatives of the mesh normal,
# so no extra geometry. rtRelief.z = strength (0 = off, < 0 = debug colours), .w = lip radius
# in world units (wumrt.ini edges / edges_radius). Kept in its own block for clean merges.
EDGE_HELPER = """
// --- wumrt edges: rounded, rim-lit soil lips on cut terrain ---------------------------------
// rel.z = strength (0 off, < 0 debug: red = lip, green = wall, blue = crease), rel.w = lip
// radius (world units); p1.x = traced light on; p3.yzw = world up in eye space (0 = unknown).
// pos: from the point towards the eye; nIn: mesh normal; n: bumped normal; v, l: towards the
// eye and the light; sun: sun visibility; amb: sky light; sunCol: sun colour.
void RtEdge( float4 rel, float4 p1, float4 p3, float3 pos, float3 nIn, float3 n, float3 v, float3 l,
             float sun, float3 amb, float3 sunCol, inout float3 col, inout float3 add )
{
	if ( rel.z == 0 || p1.x < 0.5f )
		return;
	float s = min( abs( rel.z ), 2.0f );
	float3 nn = normalize( nIn );
	// curvature along the screen: > 0 convex (about 1 / radius), < 0 concave
	float3 dpx = ddx( pos );
	float3 dpy = ddy( pos );
	float k = -( dot( ddx( nn ), dpx ) + dot( ddy( nn ), dpy ) ) / max( dot( dpx, dpx ) + dot( dpy, dpy ), 1e-6f );
	float kr = k * max( rel.w, 0.01f );
	float lip = smoothstep( 0.15f, 0.9f, kr );
	float crease = smoothstep( 0.15f, 0.9f, -kr );
	float hasUp = dot( p3.yzw, p3.yzw ) > 0.5f ? 1.0f : 0.0f;
	float u = dot( nn, p3.yzw );				// 1 flat ground, 0 wall, < 0 overhang
	float wall = hasUp * smoothstep( 0.4f, 0.85f, 1 - u );
	// the lip's band: the convex bend where the ground turns over towards the wall
	float band = lip * ( hasUp > 0.5f ? saturate( 1 - abs( u - 0.55f ) / 0.5f ) : 1.0f );
	if ( rel.z < 0 )
	{
		add = float3( lip, wall, crease );
		col = 0;
		return;
	}
	float a = saturate( s );
	// darker, richer soil inside the cut
	float lum = dot( col, float3( 0.3f, 0.59f, 0.11f ) );
	float3 rich = max( lerp( lum.xxx, col, 1.4f ), 0 ) * float3( 0.82f, 0.76f, 0.72f );
	col = lerp( col, rich, wall * ( 1 - band ) * a );
	col *= 1 - 0.3f * crease * a;
	// soft bevel highlight along the lip, strongest where it faces the sun
	float hl = band * s * ( 0.4f + 0.6f * saturate( dot( n, l ) ) * ( 0.3f + 0.7f * sun ) );
	col *= 1 + 0.4f * hl;
	add += 0.1f * hl * ( sunCol * sun + amb ) * col;
	// sky rim light on lips and walls
	float r = 1 - saturate( dot( n, v ) );
	add += ( r * r * r ) * s * 0.35f * max( band, 0.5f * wall ) * amb;
}
"""
p = cg / "Landscape.cg"
s = p.read_text(encoding="latin1")
rep("\n// If we're in shadow, return zero, otherwise return 1\n", EDGE_HELPER + "\n// If we're in shadow, return zero, otherwise return 1\n")
rep("\ttexCol.rgb *= rtShellShade;\n",
    "\ttexCol.rgb *= rtShellShade;\n"
    "\tRtEdge( rtRelief, rtParams, rtParams3, inPos, inNormal, n, v, normalize( -inLightVector ), fShadowScale,\n"
    "\t\trtAmbient, globalDiffuse, texCol.rgb, additiveCol );\n")
p.write_text(s, encoding="latin1", newline="")
# ---- end edges ----

# ---- shore (stream "water"): where the sea meets the land -----------------------------------
# rtShoreX/Y/Z give the world x, the height above the sea and the world z from the eye-space
# position (value = w - dot(inPos, xyz)); rtShore = (time, wet band, foam line, soft reflection
# on the wet band), rtShore2 = (sheen on wet rock, caustics, 1 when the sea is there, 0). Each
# strength 0 = off (wumrt.ini shore_wet, shore_foam, shore_gloss, shore_sheen, caustics).
# Chunky, world-anchored shapes; the waves are a slow swash running up and down the beach.
# Fixed-size loops only.
SHORE_HELPER = r"""
// --- wumrt shore: wet band, foam line, wet sheen, caustics ----------------------------------
float RtShoreHash( float2 p )
{
	return frac( sin( dot( p, float2( 127.1f, 311.7f ) ) ) * 43758.5453f );
}
float RtShoreNoise( float2 p )
{
	float2 i = floor( p );
	float2 f = frac( p );
	f = f * f * ( 3 - 2 * f );
	return lerp( lerp( RtShoreHash( i ), RtShoreHash( i + float2( 1, 0 ) ), f.x ),
	             lerp( RtShoreHash( i + float2( 0, 1 ) ), RtShoreHash( i + float2( 1, 1 ) ), f.x ), f.y );
}
// Soft caustic web (bright lines where light focuses), 0..1; four fixed iterations
float RtCaustic( float2 q, float t )
{
	float2 p = q - 6.2831853f * floor( q / 6.2831853f ) - 250.0f;     // tiles every 2 pi, also below 0
	float2 i = p;
	float c = 1;
	for ( int k = 0; k < 4; k++ )
	{
		float tt = t * ( 1 - 3.5f / ( k + 1 ) );
		i = p + float2( cos( tt - i.x ) + sin( tt + i.y ), sin( tt - i.y ) + cos( tt + i.x ) );
		c += 1 / length( float2( p.x / ( sin( i.x + tt ) / 0.005f ), p.y / ( cos( i.y + tt ) / 0.005f ) ) );
	}
	c = 1.17f - pow( c / 4, 1.4f );
	return saturate( pow( abs( c ), 6.0f ) );
}
void RtShore( float4 sx, float4 sy, float4 sz, float4 s1, float4 s2, float3 pos, float3 nIn, float3 n, float3 v,
              float3 l, float sun, float3 amb, float3 sunCol, inout float3 tex, inout float3 add )
{
	if ( s2.z < 0.5f )
		return;
	float h = sy.w - dot( pos, sy.xyz );                 // height above the sea
	float2 w = float2( sx.w - dot( pos, sx.xyz ), sz.w - dot( pos, sz.xyz ) );
	// world units per screen pixel, taken before any per-pixel branch (derivatives need the whole 2x2 quad)
	float wpp = max( length( ddx( w ) ), length( ddy( w ) ) ) + 0.0001f;
	if ( h > 14.0f || h < -30.0f )
		return;
	float t = s1.x;
	float3 ng = normalize( nIn );
	float up = dot( ng, sy.xyz );                        // 1 flat ground, 0 wall
	// Waves: the waterline runs up and down the beach, the phase travelling along the shore
	float ph = dot( w, float2( 0.013f, 0.009f ) ) + 0.5f * RtShoreNoise( w * 0.02f );
	float swash = 0.6f + 1.4f * sin( t * 0.8f + ph * 6.2831f ) + 0.5f * sin( t * 1.9f + ph * 9.0f + 1.3f );
	float nz = RtShoreNoise( w * 0.09f );                // big soft blotches
	// Wet band: ragged top 1.5 to 3.5 units above the sea, plus what the waves reach
	float wetTop = 1.5f + 2.0f * nz + max( swash, 0 ) * 1.2f;
	float wet = saturate( ( wetTop - h ) / 1.0f );
	// on walls the spray reaches higher
	float rock = saturate( ( 0.65f - up ) * 3 );
	wet = max( wet, rock * saturate( ( wetTop + 3.0f - h ) / 2.0f ) );
	// under the sea plane the game's see-through sea shows the seabed: leave the sea's own colour there
	wet *= saturate( ( h + 0.5f ) / 0.8f );
	float k = saturate( s1.y );
	if ( s1.y > 0 )
		tex = lerp( tex, pow( max( tex, 0 ), 1.6f ) * 0.8f, wet * k );
	// Foam line riding the swash: a thin, broken band just above the moving waterline
	float foam = 0;
	// Foam: round chunky clumps lying on the waterline where the sea meets a BEACH (shallow slope). One
	// clump per 6-unit cell (jittered; about a third of the cells empty), radius 1.6 to 4 units, shrinking
	// up the beach, on steeper ground, under the water and at the top of lips. A clump whose radius there
	// is under ~3.5 screen pixels fades out, so no 1-px flecks remain (far-away shores simply get none).
	float beach = smoothstep( 0.80f, 0.94f, up );          // full below ~20 degrees, gone by ~37
	if ( s1.z > 0 && beach > 0 )
	{
		// measured ALONG the ground, in units from the moving waterline (the swash moves it -1..+2 units)
		float tanS = sqrt( saturate( 1 - up * up ) ) / max( up, 0.2f );
		float d = h / max( tanS, 0.04f ) - 0.8f * swash;
		float reach = 2.5f + 3.5f * RtShoreNoise( w * 0.05f + 17.0f );      // 2.5 to 6 units up the beach
		float grad = saturate( 1 - d / reach );
		grad = grad * grad * smoothstep( -1.5f, 0.0f, d ) * saturate( ( 1.5f - h ) / 0.5f );
		float gate = grad * beach;
		float2 q = w / 6.0f + float2( t * 0.03f, -t * 0.02f );   // cells of 6 units, drifting slowly
		float2 ci = floor( q );
		float best = -10000.0f, bestPx = 0;
		for ( int j = -1; j <= 1; j++ )        // fixed 3x3: the cells whose clump can reach this pixel
			for ( int i = -1; i <= 1; i++ )
			{
				float2 c = ci + float2( i, j );
				float h1 = RtShoreHash( c ), h2 = RtShoreHash( c + 31.7f ), h3 = RtShoreHash( c + 7.3f );
				float rad = ( 1.6f + 2.4f * saturate( ( h3 - 0.35f ) / 0.65f ) ) * gate;   // units
				float dist = 6.0f * length( q - ( c + 0.2f + 0.6f * float2( h1, h2 ) ) );
				float radPx = rad / wpp;
				// pixels inside the clump's edge; empty cells and clumps under 3 px in radius drop out
				float sd = ( h3 > 0.35f && radPx > 3.0f ) ? ( rad - dist ) / wpp : -10000.0f;
				if ( sd > best )
				{
					best = sd;
					bestPx = radPx;
				}
			}
		// one-pixel antialiased edge; clumps 3 to 4.5 px in radius fade in instead of popping
		foam = saturate( best + 0.5f ) * smoothstep( 3.0f, 4.5f, bestPx );
		foam *= ( 0.55f + 0.45f * grad ) * saturate( s1.z );          // fades towards the land
		tex = lerp( tex, float3( 0.95f, 0.97f, 1.0f ), foam );
		// foam is bright even in shade (it scatters the sky and the sun through itself)
		add += foam * ( amb * 0.8f + sunCol * 0.2f );
	}
	float3 hv = normalize( l + v );
	float fres = 1 - saturate( dot( ng, v ) );
	fres = 0.04f + 0.96f * fres * fres * fres * fres * fres;
	// Sheen on wet rock: a tighter highlight that follows the rock's bumps
	if ( s2.x > 0 )
	{
		float g = wet * rock * ( 1 - foam ) * saturate( s2.x );
		add += g * ( fres * amb * 1.2f + sunCol * sun * 1.4f * pow( saturate( dot( n, hv ) ), 45.0f ) );
		tex *= 1 - 0.12f * g;
	}
	// Caustics on the shallow seabed: sunlight focused by the waves, fading with depth
	if ( s2.y > 0 && h < 0 )
	{
		float d = -h;
		float fade = saturate( d / 0.6f ) * saturate( 1 - d / 22.0f );
		float c = RtCaustic( w * 0.12f, t * 0.6f );
		// bounded (textures r15): at most +60% of the ground's own sunlit colour, never past it
		float3 lit = tex * min( sunCol * sun, float3( 1, 1, 1 ) );
		add += lit * ( 0.6f * c * fade * saturate( s2.y ) * saturate( up * 1.5f ) );
	}
}
"""
p = cg / "Landscape.cg"
s = p.read_text(encoding="latin1")
rep("\n// If we're in shadow, return zero, otherwise return 1\n", SHORE_HELPER + "\n// If we're in shadow, return zero, otherwise return 1\n")
SHORE_UNIFORMS = ("\t\t\t\t\t\tuniform float4 rtShoreX,\n\t\t\t\t\t\tuniform float4 rtShoreY,\n\t\t\t\t\t\tuniform float4 rtShoreZ,\n"
                  "\t\t\t\t\t\tuniform float4 rtShore,\n\t\t\t\t\t\tuniform float4 rtShore2,\n")
n = s.count("\t\t\t\t\t\tuniform float4 rtBlade,\n")
assert n == 2, n
s = s.replace("\t\t\t\t\t\tuniform float4 rtBlade,\n", "\t\t\t\t\t\tuniform float4 rtBlade,\n" + SHORE_UNIFORMS)
rep("rtShell, rtWind, rtBlade, inTexCoord0, inPos, inNormal,",
    "rtShell, rtWind, rtBlade, rtShoreX, rtShoreY, rtShoreZ, rtShore, rtShore2, inTexCoord0, inPos, inNormal,")
# textures r15, shell_sea (rtShore2.w): no shell blades under the sea. The ground goes on under the
# game's see-through water; its grass shells stood up there as cyan blades. A layer is kept only
# while its height share is under how far the blade's foot is above the waterline (0 at 0.3 units,
# full from 2.3 units), so the blades shorten towards the water.
rep("\t\tdiscard;\n\n\t// Test for being in shadow before doing the lighting calculations\n",
    "\t\tdiscard;\n"
    "\tif ( rtShore2.w > 0.5f && rtShore2.z > 0.5f && rtShell.z > 0 && rtShell.y > 0 )\n\t{\n"
    "\t\tfloat3 rtSeaFoot = inPos + normalize( inNormal ) * ( abs( rtShell.w ) * rtShell.y );\n"
    "\t\tfloat rtSeaH = rtShoreY.w - dot( rtSeaFoot, rtShoreY.xyz );\n"
    "\t\tif ( rtShell.y > saturate( ( rtSeaH - 0.3f ) / 2.0f ) )\n\t\t\tdiscard;\n\t}\n"
    "\n\t// Test for being in shadow before doing the lighting calculations\n")
# the RtShore call goes right before the terrain fragment's final colour
at = s.index("\n}\n\n// This function is used during the lighting pass")
at = s.rindex("\n    outCol = ", 0, at) + 1
s = (s[:at] + "\tRtShore( rtShoreX, rtShoreY, rtShoreZ, rtShore, rtShore2, inPos, inNormal, n, v, normalize( -inLightVector ), fShadowScale,\n"
     "\t\trtAmbient, globalDiffuse, texCol.rgb, additiveCol );\n" + s[at:])
p.write_text(s, encoding="latin1", newline="")
# ---- end shore ----

# ---- water.cg: the sea mirrors what the tracer found ----
p = cg / "water.cg"
if p.exists():
    s = p.read_text(encoding="latin1")
    rep("\t\t\t\t\t\tuniform float4x4 combinedWaterParams,\n",
        "\t\t\t\t\t\tuniform float4x4 combinedWaterParams,\n"
        "\t\t\t\t\t\tfloat4 inWPos : WPOS,\n\t\t\t\t\t\tuniform sampler2D rtRefl,\n\t\t\t\t\t\tuniform float4 rtParams,\n\t\t\t\t\t\tuniform float4 rtWater,\n")
    rep("\toutCol = float4( vDiffuse + vSphericalDiffuse + vSphericalSpecular, nearOpacity );",
        "\t// rtRefl: what the traced mirror ray saw at this pixel (a = 1 where the sea was visible).\n"
        "\t// rtParams = (enabled, 1/width, 1/height of the view, strength). The ripples shift the lookup.\n"
        "\tfloat3 rtCol = vDiffuse + vSphericalDiffuse;\n\tfloat rtA = nearOpacity;\n"
        "\tif ( rtParams.x > 0.5f )\n\t{\n"
        "\t\tfloat2 rtUv = inWPos.xy * rtParams.yz;\n"
        "\t\tfloat4 rtR;\n"
        "\t\tif ( rtParams.x > 3.5f )\n\t\t{\n"
        "\t\t\t// film-post (refl_linear = 3): x = 4 + reflection size / view size\n"
        "\t\t\tfloat2 rtTx = rtParams.yz / max( rtParams.x - 4.0f, 0.01f );\n"
        "\t\t\trtR = RtReflCubic( rtRefl, rtUv + vCombinedNormalMap.xy * 0.02f, rtTx );\n"
        "\t\t\tif ( rtR.a < 0.5f )\n\t\t\t\trtR = RtReflCubic( rtRefl, rtUv, rtTx );\n"
        "\t\t}\n\t\telse if ( rtParams.x > 1.5f )\n\t\t{\n"
        "\t\t\t// textures (refl_linear = 1): x = 2 + reflection size / view size\n"
        "\t\t\tfloat2 rtTx = rtParams.yz / max( rtParams.x - 2.0f, 0.01f );\n"
        "\t\t\trtR = RtReflSmooth( rtRefl, rtUv + vCombinedNormalMap.xy * 0.02f, rtTx );\n"
        "\t\t\tif ( rtR.a < 0.5f )\n\t\t\t\trtR = RtReflSmooth( rtRefl, rtUv, rtTx );\n"
        "\t\t}\n\t\telse\n\t\t{\n"
        "\t\t\trtR = tex2D( rtRefl, rtUv + vCombinedNormalMap.xy * 0.02f );\n"
        "\t\t\tif ( rtR.a < 0.5f )\n\t\t\t\trtR = tex2D( rtRefl, rtUv );\n"
        "\t\t}\n"
        "\t\tif ( rtR.a > 0.5f )\n\t\t{\n"
        "\t\t\t// More mirror-like the flatter the view (Fresnel)\n"
        "\t\t\tfloat rtF = 1 - saturate( dot( -inEyeVec, inNormal ) );\n"
        "\t\t\trtF = 0.06f + 0.94f * rtF * rtF * rtF * rtF * rtF;\n"
        "\t\t\trtCol = lerp( vDiffuse, rtR.rgb, saturate( rtF * rtParams.w ) );\n"
        "\t\t\tif ( rtWater.x > 0 )\n\t\t\t{\n"
        "\t\t\t\tfloat4 rtWS = RtWaterStyle( rtWater, rtR, tex2D( rtRefl, rtUv ), rtF * rtParams.w, vDiffuse + vSphericalDiffuse,\n"
        "\t\t\t\t                      vCombinedNormalMap, inEyeVec, inTexCoord0.xy, pausedTime, texture1 );\n"
        "\t\t\t\trtCol = rtWS.rgb;\n\t\t\t\trtA = lerp( nearOpacity, 1.0f, rtWS.a );\n\t\t\t}\n"
        "\t\t}\n\t}\n"
        "\toutCol = float4( rtCol + vSphericalSpecular, rtA );")
    # Stylised animated-film sea (water_style in wumrt.ini; rtWater = (strength, towards the sun)).
    s = s.replace("void WaterFragmentMain(", WATER_STYLE + "void WaterFragmentMain(", 1)
    p.write_text(s, encoding="latin1", newline="")

# ---- matte-painting sky (wumrt.c sky_style; off = the game's shader) ----
# The sky is drawn with the unlit FFFragmentMainTex. With rtSky.x > 0 (set by the harness for the
# sky's own draws only) it becomes a clean painted gradient (the game's sky, softened, deeper and
# more saturated overhead, lighter and warmer at the horizon), a soft sun disc with a corona, and
# a layer of soft stylised clouds drifting slowly (value noise, 4 fixed octaves, no loops).
SKY_FN = """
// --- matte-painting sky (wumrt sky_style) --------------------------------------------
// rtSky = (strength 0 = off, cloud amount, seconds, night 0..1); rtSkyR / rtSkyU = world direction
// per unit of screen x / y (w = 2 / viewport width / height); rtSkyF = world direction at the screen
// centre (w = viewport x); rtSkySun = direction towards the sun (w = disc strength); rtSkySunCol =
// its colour (w = viewport y).
float RtSkyHash( float2 p ) { return frac( sin( dot( p, float2( 127.1f, 311.7f ) ) ) * 43758.5453f ); }
float RtSkyNoise( float2 p )
{
	float2 i = floor( p );
	float2 f = frac( p );
	f = f * f * ( 3 - 2 * f );
	return lerp( lerp( RtSkyHash( i ), RtSkyHash( i + float2( 1, 0 ) ), f.x ),
				 lerp( RtSkyHash( i + float2( 0, 1 ) ), RtSkyHash( i + float2( 1, 1 ) ), f.x ), f.y );
}
float3 RtSky( float3 base, float3 soft, float4 wpos, float4 rtSky, float4 rtSkyR, float4 rtSkyU, float4 rtSkyF,
			  float4 rtSkySun, float4 rtSkySunCol )
{
	float2 ndc = ( wpos.xy - float2( rtSkyF.w, rtSkySunCol.w ) ) * float2( rtSkyR.w, rtSkyU.w ) - 1;
	float3 d = normalize( rtSkyF.xyz + ndc.x * rtSkyR.xyz + ndc.y * rtSkyU.xyz );
	float k = saturate( rtSky.x );
	float night = rtSky.w;
	float h = saturate( d.y );
	// 1. clean: the game's painted sky with its fine detail softened
	float3 c = lerp( base, soft, 0.3f );
	float lum = dot( c, float3( 0.299f, 0.587f, 0.114f ) );
	// 2. gradient: deeper and more saturated overhead, lighter and warmer near the horizon
	float up = smoothstep( 0.0f, 0.55f, h );
	float3 deep = max( lerp( float3( lum, lum, lum ), c, 1.4f ), 0 ) * lerp( 0.9f, 0.82f, night );
	float3 sc = rtSkySunCol.rgb / max( max( rtSkySunCol.r, rtSkySunCol.g ), max( rtSkySunCol.b, 0.05f ) );
	float3 warm = c * lerp( float3( 1, 1, 1 ), sc, 0.1f ) + sc * ( 0.035f * ( 1 - 0.75f * night ) );
	float3 g = lerp( warm, deep, up );
	// 3. clouds: soft rounded puffs on a dome, drifting slowly
	float a = 0;
	float3 cloud = g;
	if ( rtSky.y > 0 && d.y > -0.05f )
	{
		float2 p = d.xz / ( h + 0.18f ) * 0.75f + rtSky.z * float2( 0.010f, 0.0045f );	// same heading as the cloud shadows (cloud_shadows: drift x, 0.45 x)
		float n = 0.5f * RtSkyNoise( p ) + 0.25f * RtSkyNoise( p * 2.03f + 1.7f ) +
				  0.125f * RtSkyNoise( p * 4.07f + 3.1f ) + 0.0625f * RtSkyNoise( p * 8.13f + 5.3f );
		n *= 1.0667f;
		float cover = 0.84f - 0.26f * rtSky.y;
		a = smoothstep( cover, cover + 0.06f, n ) * smoothstep( 0.08f, 0.32f, h );
		// thicker inside = shaded underside; lit from above and from the sun's side
		float thick = saturate( ( n - cover ) * 3.5f );
		float3 litCol = lerp( g, saturate( lum * 2.2f + 0.12f ) * float3( 1.0f, 0.98f, 0.95f ), 0.7f );
		float3 shadeCol = lerp( g, litCol, 0.5f ) * float3( 0.9f, 0.92f, 1.0f );
		cloud = lerp( litCol, shadeCol, thick * 0.7f );
		float s = saturate( dot( d, rtSkySun.xyz ) );
		cloud += rtSkySunCol.rgb * ( pow( s, 6.0f ) * 0.35f * ( 1 - thick ) ) * ( 1 - night );
	}
	float3 col = lerp( g, cloud, a * 0.75f );
	// 4. the sun: a soft glowing disc and corona (smaller and cooler for the moon), behind the clouds
	if ( rtSkySun.w > 0 )
	{
		float s = dot( d, rtSkySun.xyz );
		float r = lerp( 0.99955f, 0.99972f, night );
		float disc = smoothstep( r - 0.00035f, r, s );
		float corona = pow( saturate( s ), 1200.0f ) * 0.25f + pow( saturate( s ), 60.0f ) * 0.04f * ( 1 - night );
		float3 discCol = lerp( float3( 1.0f, 0.97f, 0.9f ), sc, 0.25f ) * lerp( 1.3f, 1.0f, night );
		col += ( discCol * disc * ( 1 - a ) + sc * corona * ( 1 - 0.6f * a ) ) * rtSkySun.w;
	}
	return lerp( base, col, k );
}

"""
p = cg / "FixedFunction.cg"
s = p.read_text(encoding="latin1")
rep("void FFFragmentMainTex(\tfloat2 inTexCoord0 : TEXCOORD0,\n"
    "\t\t\t\t\t\tuniform sampler2D texture0,\n"
    "\t\t\t\t\t\tout float4 outCol : COLOR )\n"
    "{\n"
    "\toutCol = tex2D( texture0, inTexCoord0 );\n"
    "}\n",
    SKY_FN +
    "void FFFragmentMainTex(\tfloat2 inTexCoord0 : TEXCOORD0,\n"
    "\t\t\t\t\t\tfloat4 inWPos : WPOS,\n"
    "\t\t\t\t\t\tuniform sampler2D texture0,\n"
    "\t\t\t\t\t\tuniform float4 rtSky,\n"
    "\t\t\t\t\t\tuniform float4 rtSkyR,\n"
    "\t\t\t\t\t\tuniform float4 rtSkyU,\n"
    "\t\t\t\t\t\tuniform float4 rtSkyF,\n"
    "\t\t\t\t\t\tuniform float4 rtSkySun,\n"
    "\t\t\t\t\t\tuniform float4 rtSkySunCol,\n"
    "\t\t\t\t\t\tout float4 outCol : COLOR )\n"
    "{\n"
    "\toutCol = tex2D( texture0, inTexCoord0 );\n"
    "\tif ( rtSky.x > 0 )\n"
    "\t\toutCol.rgb = RtSky( outCol.rgb, tex2Dbias( texture0, float4( inTexCoord0, 0, 2.5f ) ).rgb, inWPos, rtSky,\n"
    "\t\t\t\t\t\t\trtSkyR, rtSkyU, rtSkyF, rtSkySun, rtSkySunCol );\n"
    "}\n")
# the sky's meshes are drawn with the vertex-coloured variant (also the smoke stream's lit smoke, above,
# which already gives it inWPos: declaring it twice breaks every program in FixedFunction.cg)
rep("\t\t\t\t\t\t\tuniform float4 rtSmokeFxCol,\n"
    "\t\t\t\t\t\t\tout float4 outCol : COLOR )\n",
    "\t\t\t\t\t\t\tuniform float4 rtSmokeFxCol,\n"
    "\t\t\t\t\t\t\tuniform float4 rtSky,\n"
    "\t\t\t\t\t\t\tuniform float4 rtSkyR,\n"
    "\t\t\t\t\t\t\tuniform float4 rtSkyU,\n"
    "\t\t\t\t\t\t\tuniform float4 rtSkyF,\n"
    "\t\t\t\t\t\t\tuniform float4 rtSkySun,\n"
    "\t\t\t\t\t\t\tuniform float4 rtSkySunCol,\n"
    "\t\t\t\t\t\t\tout float4 outCol : COLOR )\n")
rep("\t\toutCol.rgb *= light * rtSmoke.y;\n\t}\n}",
    "\t\toutCol.rgb *= light * rtSmoke.y;\n\t}\n"
    "\tif ( rtSky.x > 0 )\n"
    "\t\toutCol.rgb = RtSky( outCol.rgb, tex2Dbias( texture0, float4( inTexCoord0, 0, 2.5f ) ).rgb * inCol.rgb, inWPos,\n"
    "\t\t\t\t\t\t\trtSky, rtSkyR, rtSkyU, rtSkyF, rtSkySun, rtSkySunCol );\n"
    "}")
p.write_text(s, encoding="latin1", newline="")

# ---- track S (round 16): surface relief, cavity, shine and sheen (surf_* in wumrt.ini; all 0 = off) ----
# One relief per surface. Where an installed normal map exists (bump > 0) its normal is the relief and
# its alpha (relief.py heights) the height; elsewhere the colour texture's brightness is the height, read
# at a coarse level (about 2^rtSurf.w texels per repeat: the big painted shapes, never per-texel grain)
# and its contrast-normalised slope bends the normal (at most about 35 degrees). From the height:
# - cavity: the traced indirect light is scaled by the height above the local mean (hollows darker in
#   shade, filled in sun; never the sun term);
# - shine: a soft sun lobe, width from the roughness label (satin at most), energy-normalised.
# Independent of the texture: sheen, the traced indirect light mirrored at grazing angles (Fresnel),
# only where the mirrored direction looks at the sky. It uses the traced light, so shade and night stay
# dark. The height-based terms fade out where a coarse texel covers fewer than 3 pixels.
# rtSurf  = (luminance relief strength (< 0: dark is high; 0 = none), shine strength, shine exponent, log2 texels per repeat)
# rtSurf2 = (the world's up direction in eye space, 0)
# rtSurf3 = (cavity strength, sheen strength, debug view (1: grey = height, red/blue = sun term up/down), 1 = height from rtNormal's alpha)
SURF_HELPER = """
// --- track S: relief, cavity, shine and sheen (wumrt) ---
float RtSurfH( sampler2D tex, float2 uv, float d, float alpha )
{
	float4 c = tex2D( tex, uv, float2( d, 0 ), float2( 0, d ) );
	return alpha > 0.5f ? c.a : dot( c.rgb, float3( 0.3f, 0.55f, 0.15f ) );
}

// nb: the normal so far (normal-mapped or not), flat: the mesh normal, pos: point -> eye.
// hi: 0..1, the coarse height above the local mean (0.5 = level); fade: 0..1, how much shows.
float3 RtSurf( sampler2D tex, sampler2D nrm, float2 uv, float3 nb, float3 flat, float3 pos, float4 rtSurf, float4 rtSurf3, out float hi, out float fade )
{
	hi = 0.5f;
	fade = 0;
	if ( rtSurf.x == 0 && rtSurf.y == 0 && rtSurf3.x == 0 && rtSurf3.z == 0 )
		return nb;
	float d = exp2( -rtSurf.w );					// one coarse texel, in texture repeats
	float2 du1 = ddx( uv );
	float2 du2 = ddy( uv );
	float px = d / max( max( length( du1 ), length( du2 ) ), 1e-8f );	// pixels per coarse texel
	fade = saturate( ( px - 1.5f ) / 1.5f );
	// the surface's u and v gradients (RtBump's frame; pos runs towards the eye, so the frame
	// comes out negated, which is the sign n - grad(height) needs)
	float3 n = normalize( flat );
	float3 dp1 = ddx( pos );
	float3 dp2 = ddy( pos );
	float3 dp2perp = cross( dp2, n );
	float3 dp1perp = cross( n, dp1 );
	float3 T = dp2perp * du1.x + dp1perp * du2.x;
	float3 B = dp2perp * du1.y + dp1perp * du2.y;
	// a stretched mapping turns one coarse texel into a long ramp (bands): full relief up to
	// about 1.8:1, none from 3:1 (st is the squared ratio)
	float st = min( dot( T, T ), dot( B, B ) ) / max( max( dot( T, T ), dot( B, B ) ), 1e-20f );
	fade *= saturate( ( st - 0.1f ) / 0.2f );
	if ( fade <= 0 )
		return nb;
	float hx0, hx1, hy0, hy1, hm;
	if ( rtSurf3.w > 0.5f )
	{
		hx0 = RtSurfH( nrm, uv - float2( d, 0 ), d, 1 );
		hx1 = RtSurfH( nrm, uv + float2( d, 0 ), d, 1 );
		hy0 = RtSurfH( nrm, uv - float2( 0, d ), d, 1 );
		hy1 = RtSurfH( nrm, uv + float2( 0, d ), d, 1 );
		hm = RtSurfH( nrm, uv, 4 * d, 1 );
	}
	else
	{
		hx0 = RtSurfH( tex, uv - float2( d, 0 ), d, 0 );
		hx1 = RtSurfH( tex, uv + float2( d, 0 ), d, 0 );
		hy0 = RtSurfH( tex, uv - float2( 0, d ), d, 0 );
		hy1 = RtSurfH( tex, uv + float2( 0, d ), d, 0 );
		hm = RtSurfH( tex, uv, 4 * d, 0 );			// the local mean, two levels coarser
	}
	float sg = rtSurf3.w > 0.5f ? 1 : sign( rtSurf.x + 1e-6f );
	float mean4 = ( hx0 + hx1 + hy0 + hy1 ) * 0.25f;
	float c = 0.25f * ( abs( hx0 - hm ) + abs( hx1 - hm ) + abs( hy0 - hm ) + abs( hy1 - hm ) ) + 0.03f;
	// a real height (the normal map's alpha) keeps its own scale, so tiny noise on flat panels stays tiny;
	// painted brightness is normalised by its local contrast
	hi = rtSurf3.w > 0.5f ? lerp( 0.5f, saturate( 0.5f + 10.0f * ( mean4 - hm ) ), fade )
		: lerp( 0.5f, saturate( 0.5f + 0.5f * sg * ( mean4 - hm ) / c ), fade );
	if ( rtSurf.x == 0 )
		return nb;
	float2 sl = float2( hx1 - hx0, hy1 - hy0 ) / c;			// about -2..2
	float k = 0.35f * abs( rtSurf.x );
	float2 tilt = sl * ( k * rsqrt( 1 + k * k * dot( sl, sl ) ) );	// never past about 35..45 degrees
	float scale = rsqrt( max( dot( T, T ), dot( B, B ) ) + 1e-20f );
	return normalize( nb + ( T * tilt.x + B * tilt.y ) * ( scale * sg * fade ) );
}

// The traced indirect light for the bent normal (hemisphere rule) and the cavity term.
// sun: the traced sun times the facing, 0..1. In skylight real relief is far gentler than in sun,
// so shaded faces barely move (no soft bands from blurred texture brightness).
float RtSurfAmb( float3 bent, float3 before, float hi, float sun, float4 rtSurf2, float4 rtSurf3 )
{
	float h = clamp( ( 1 + dot( bent, rtSurf2.xyz ) ) / max( 1 + dot( before, rtSurf2.xyz ), 0.3f ), 0.9f, 1.1f );
	h = lerp( 1, h, 0.3f + 0.7f * saturate( sun ) );
	return h * clamp( lerp( 1, 0.6f + 0.8f * hi, rtSurf3.x ), 0.6f, 1.05f );	// darkens hollows; level ground 1, tops at most +5%
}

// Soft sun lobe; raised parts shine more, hollows less (only where the height shows).
float RtSurfShine( float3 n, float3 pos, float3 lightVector, float hi, float fade, float4 rtSurf )
{
	if ( rtSurf.y <= 0 )
		return 0;
	float3 l = normalize( -lightVector );
	float3 h = normalize( l + normalize( pos ) );
	float m = lerp( 1, 0.3f + 1.4f * hi, fade );
	return rtSurf.y * m * pow( saturate( dot( n, h ) ), rtSurf.z ) * saturate( dot( n, l ) * 4 );
}

// Sheen of the traced indirect light: what a slightly glossy surface mirrors of the sky at grazing
// angles. amb is the traced indirect light at this point, so hollows, shade and night stay dark by
// themselves. A mirrored direction that looks into the ground gets none. Not times the texture colour.
float3 RtSurfSheen( float3 n, float3 pos, float3 amb, float hi, float fade, float4 rtSurf2, float4 rtSurf3 )
{
	if ( rtSurf3.y <= 0 )
		return float3( 0, 0, 0 );
	float3 v = normalize( pos );
	float f = min( 1 - saturate( dot( n, v ) ), 0.8f );   // capped: no pale rim on silhouettes
	float fres = 0.04f + 0.96f * f * f * f;
	float3 r = 2 * dot( n, v ) * n - v;
	float sky = saturate( 0.5f + dot( r, rtSurf2.xyz ) );
	float m = lerp( 1, 0.4f + 1.2f * hi, fade );
	float up = saturate( dot( n, rtSurf2.xyz ) );
	m *= 1 - 0.6f * up * up;   // flat ground seen at a grazing angle would read wet: keep the sheen on slopes and faces
	return amb * ( 2.5f * rtSurf3.y * fres * sky * m );
}

// Debug view (rtSurf3.z > 0.5): grey = the height, red = the relief raised the sun term, blue = lowered it.
float3 RtSurfDebug( float3 nNew, float3 nOld, float3 lightVector, float hi )
{
	float3 l = normalize( -lightVector );
	float dl = saturate( dot( nNew, l ) ) - saturate( dot( nOld, l ) );
	return float3( hi, hi, hi ) * 0.7f + float3( max( dl, 0 ), 0, max( -dl, 0 ) ) * 4;
}
"""
SURF_UNIFORMS = "\t\t\t\t\t\tuniform float4 rtSurf,\n\t\t\t\t\t\tuniform float4 rtSurf2,\n\t\t\t\t\t\tuniform float4 rtSurf3,\n"
p = cg / "FixedFunction.cg"
s = p.read_text(encoding="latin1")
rep("\nvoid CalculateLighting(", SURF_HELPER + "\nvoid CalculateLighting(")
rep("\t\t\t\t\t\tuniform float4 rtRelief,\n", "\t\t\t\t\t\tuniform float4 rtRelief,\n" + SURF_UNIFORMS, count=4)
rep("\trtAmbient *= RtHemi( rtN, inNormal, rtParams3 );\n",
    "\trtAmbient *= RtHemi( rtN, inNormal, rtParams3 );\n"
    "\tfloat rtSurfHi, rtSurfFade;\n"
    "\tfloat3 rtNs = RtSurf( texture0, rtNormal, rtUv, rtN, inNormal, inPos, rtSurf, rtSurf3, rtSurfHi, rtSurfFade );\n"
    "\trtAmbient *= RtSurfAmb( rtNs, rtN, rtSurfHi, rtSun * saturate( 4 * dot( rtN, normalize( -inLightVector ) ) ), rtSurf2, rtSurf3 );\n"
    "\tfloat3 rtNPre = rtN;\n"
    "\trtN = rtNs;\n", count=2)
SURF_SHINE_FF = ("\tadditiveCol += lightDiffuseCol * ( rtSun * RtSurfShine( rtN, inPos, inLightVector, rtSurfHi, rtSurfFade, rtSurf ) )\n"
                 "\t\t\t+ RtSurfSheen( rtN, inPos, rtAmbient, rtSurfHi, rtSurfFade, rtSurf2, rtSurf3 );\n"
                 "\tif ( rtSurf3.z > 0.5f )\n\t{\n\t\tbaseCol = float3( 0, 0, 0 );\n"
                 "\t\tadditiveCol = rtSurf3.z > 1.5f ? RtSurfDebug( rtNPre, normalize( inNormal ), inLightVector, rtSurfHi )\n"
                 "\t\t\t: RtSurfDebug( rtN, rtNPre, inLightVector, rtSurfHi );\n\t}\n")
rep("\tfloat4 texCol = tex2D( texture0, rtUv, ddx( inTexCoord0 ), ddy( inTexCoord0 ) );\n",
    SURF_SHINE_FF + "\tfloat4 texCol = tex2D( texture0, rtUv, ddx( inTexCoord0 ), ddy( inTexCoord0 ) );\n")
rep("\toutCol = float4( saturate( baseCol * inCol.rgb * tex2D( texture0, rtUv,",
    SURF_SHINE_FF + "\toutCol = float4( saturate( baseCol * inCol.rgb * tex2D( texture0, rtUv,")
p.write_text(s, encoding="latin1", newline="")

p = cg / "Landscape.cg"
s = p.read_text(encoding="latin1")
rep("\n// If we're in shadow, return zero, otherwise return 1\n", SURF_HELPER + "\n// If we're in shadow, return zero, otherwise return 1\n")
rep("\t\t\t\t\t\tuniform float4 rtRelief,\n", "\t\t\t\t\t\tuniform float4 rtRelief,\n" + SURF_UNIFORMS, count=2)
rep("rtParams3, rtRelief, rtShell,", "rtParams3, rtRelief, rtSurf, rtSurf2, rtSurf3, rtShell,")
# decor items (inTexCoord0.w > 0.5) keep their own look; shell layers (grass blades, rtShell.y > 0)
# get no sheen (wumrt.c also sends none for grass and moss textures)
rep("\trtAmbient *= RtHemi( n, inNormal, rtParams3 );\n",
    "\trtAmbient *= RtHemi( n, inNormal, rtParams3 );\n"
    "\tfloat4 rtSurfU = inTexCoord0.w > 0.5f ? float4( 0, 0, 0, 6 ) : rtSurf;\n"
    "\tfloat4 rtSurfU3 = inTexCoord0.w > 0.5f || rtShell.y > 0 ? float4( 0, 0, rtSurf3.z, rtSurf3.w ) : rtSurf3;\n"
    "\tfloat rtSurfHi, rtSurfFade;\n"
    "\tfloat3 rtNs = RtSurf( texture0, rtNormal, rtUv, n, inNormal, inPos, rtSurfU, rtSurfU3, rtSurfHi, rtSurfFade );\n"
    "\trtAmbient *= RtSurfAmb( rtNs, n, rtSurfHi, rtSun * saturate( 4 * dot( n, normalize( -inLightVector ) ) ), rtSurf2, rtSurfU3 );\n"
    "\tfloat3 rtNPre = n;\n"
    "\tn = rtNs;\n")
# the game's own terrain highlight (power 20) stays on the normal before the relief: on the bent one it
# made hot glints along every ridge (glossy, wet-looking rock); the varying shine is RtSurfShine's
rep("\t\t\tspecular = fShadowScale * pow( saturate( dot( n, halfVector ) ), specularPower );\n",
    "\t\t\tspecular = fShadowScale * pow( saturate( dot( rtNPre, halfVector ) ), specularPower );\n")
rep("\tadditiveCol = globalSpecular * materialSpecularCol * specular + rtSpec;\n",
    "\tadditiveCol = globalSpecular * materialSpecularCol * specular + rtSpec;\n"
    "\tif ( inTexCoord0.w <= 0.5f )\n"
    "\t\tadditiveCol += globalDiffuse * ( fShadowScale * RtSurfShine( n, inPos, inLightVector, rtSurfHi, rtSurfFade, rtSurfU ) )\n"
    "\t\t\t+ RtSurfSheen( n, inPos, rtAmbient, rtSurfHi, rtSurfFade, rtSurf2, rtSurfU3 );\n"
    "\tif ( rtSurf3.z > 0.5f )\n\t{\n\t\tbaseCol = float3( 0, 0, 0 );\n"
    "\t\tadditiveCol = rtSurf3.z > 1.5f ? RtSurfDebug( rtNPre, normalize( inNormal ), inLightVector, rtSurfHi )\n"
    "\t\t\t: RtSurfDebug( n, rtNPre, inLightVector, rtSurfHi );\n\t}\n")
p.write_text(s, encoding="latin1", newline="")

# ---- HDR for the film post-processing (post.c, hdr = 1 in wumrt.ini) ----
# The lit shaders clamp their colour to 0..1. Into the game's 8-bit scene texture the hardware
# clamps the same way, so nothing changes there; with hdr = 1 the scene texture holds 16-bit
# floats and bright sunlit surfaces and highlights keep values above 1 for the tone curve
# and the bloom. Negative values are still cut, and a very large limit keeps out infinities.
HDR_FN = ("// wumrt: the lit colour, unclamped above (see the film post-processing)\n"
          "float3 RtHdr( float3 c ) { return clamp( c, 0.0f, 64.0f ); }\n\n")
for name in ("FixedFunction.cg", "Landscape.cg"):
    p = cg / name
    s = p.read_text(encoding="latin1")
    n = s.count("outCol = float4( saturate(")
    assert n >= 1, (name, n)
    s = s.replace("outCol = float4( saturate(", "outCol = float4( RtHdr(")
    s = HDR_FN + s
    p.write_text(s, encoding="latin1", newline="")

# ---- guard: a parameter declared twice in one function (two edits both adding it) is a compile
# error for the WHOLE file, so the game loses every program in it (18:56: all 32 FixedFunction.cg
# programs -> no objects, worms or menu scene). Fail here instead of in the game.
import re
for p in sorted(cg.glob("*.cg")):
    text = p.read_text(encoding="latin1")
    for m in re.finditer(r"\n(?:void|float[234]?|half[234]?)\s+(\w+)\s*\(([^)]*)\)", text):
        names = [x.group(1) for x in (re.search(r"(\w+)\s*(?::\s*\w+)?\s*$", a.strip())
                                       for a in m.group(2).split(",") if a.strip()) if x]
        dup = sorted({n for n in names if names.count(n) > 1})
        assert not dup, f"{p.name}: {m.group(1)}() declares {', '.join(dup)} more than once"
print("shader edits ok")
