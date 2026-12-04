"""
textures -> r14 (round 15, 2026-12-04, after the parent's verdict on r15_review_scorch.png: "a few glowing
ember dots on the grass but no burnt ground or crater"). Run from the target ray-tracing folder; every
anchor must match exactly once. scorch stays OFF (scorch = 0) until the user's verdict.

Why the ground did not show: the review blast (-424 157 -197, r 27) hit a wall; the grass ledge lies
above the mark's centre, and the mark reached only 0.5-0.9 R upwards (embers, 3x HDR, still showed
there at a few percent strength; the tint did not). And the tint kept the surface's own brightness
(grass -> straw), so even where it reached it read as a hue shift, not a burn.

- reach: up to 1.6 R above the centre (fading from 1.0 R), still 2.6 R below it (ground under a
  fireball); embers follow the same reach
- look: burnt, not dirt - a soot-grey middle (colour taken out, about half as bright, a hint of warmth,
  never black), ringed by a scorched golden-brown edge that fades into the surface's own colour; a fresh
  mark still glows warm for its first seconds
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:90], s.count(old))
    return s.replace(old, new)


s = Path("wumrt_life.comp").read_text(encoding="utf-8")
s = rep(s, """        if (dot(q.xz, q.xz) > R * R * 1.2 || q.y > R || -q.y > 2.7 * R) continue;""",
        """        if (dot(q.xz, q.xz) > R * R * 1.2 || q.y > 1.7 * R || -q.y > 2.7 * R) continue;""")
s = rep(s, """        // projected DOWN: a blast's light sits in its fireball, often well above the ground, so
        // the mark reaches surfaces up to 2.6 R below its centre but only 0.9 R above it
        float vert = q.y >= 0.0 ? 1.0 - smoothstep(0.5, 0.9, q.y / R) : 1.0 - smoothstep(2.0, 2.6, -q.y / R);""",
        """        // projected DOWN: a blast's light sits in its fireball, often well above the ground, so
        // the mark reaches surfaces up to 2.6 R below its centre; and up to 1.6 R above it (textures
        // r15: a blast against a wall marks the ledge over it - at 0.9 R the ledge got embers only)
        float vert = q.y >= 0.0 ? 1.0 - smoothstep(1.0, 1.6, q.y / R) : 1.0 - smoothstep(2.0, 2.6, -q.y / R);""")
s = rep(s, """    // Heat, not soil: the surface keeps its own lighting (luminance) and is toasted towards a
    // light golden brown that fades smoothly back into its own colour (grass -> straw-gold ->
    // toasted), never darker than a mid brown and never black; a fresh mark glows warm briefly.
    float lum = dot(c, vec3(0.2126, 0.7152, 0.0722));
    vec3 toast = lum * vec3(1.35, 0.88, 0.48) * 0.8;
    c = mix(c, toast, clamp(dark, 0.0, 1.0) * 0.85);""",
        """    // Burnt, not soil (textures r15 v3; the straw-gold tint alone read as nothing): a soot-grey
    // middle - the surface's colour taken out, about half as bright, a hint of warmth, never
    // black - ringed by a scorched golden-brown edge that fades back into the surface's own colour;
    // a fresh mark glows warm briefly.
    float lum = dot(c, vec3(0.2126, 0.7152, 0.0722));
    float t = clamp(dark, 0.0, 1.0);
    vec3 toast = lum * vec3(1.35, 0.88, 0.48) * 0.8;
    vec3 soot = lum * vec3(0.52, 0.48, 0.45);
    c = mix(c, toast, smoothstep(0.0, 0.35, t) * 0.85);
    c = mix(c, soot, smoothstep(0.3, 0.75, t));""")
Path("wumrt_life.comp").write_text(s, encoding="utf-8", newline="\n")
print("delivered: wumrt_life.comp (scorch v3)")
