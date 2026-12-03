"""
textures -> round 2 test copy: a per-match marker in wumrt.log and the terrain textures logged again
for every match, so one game start can list several levels' terrain textures; plus
`surfaces.py matches [NAMES]` to read them back per match. No switch needed: it only adds log lines
(one marker per match, one line per terrain texture per match). Run from the copy's ray-tracing
folder. Every anchor must match exactly once, or nothing is written.
"""
from pathlib import Path


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


out = {}
s = Path("rt_core.c").read_text(encoding="utf-8")
s = rep(s, """    if (!m->terrain_logged) {
        m->terrain_logged = 1;
        rt_log("rt: terrain texture %08x%s", m->hash, m->shell_h > 0 ? " (shell layers)" : "");
    }""", """    {   /* textures: a new match = the first terrain draw after menus or loading screens (no terrain
           for 60 frames or 3 s; the pause menu still draws it). Its textures are logged again, after a
           marker line, so one game start can list several levels (surfaces.py matches). */
        static u32 last_frame, match;
        static double last_us;
        double now = qpc_us();
        if (!match || R.frame - last_frame > 60 || now - last_us > 3e6) {
            u32 k;
            match++;
            for (k = 0; k < MAX_LAYERS; k++) mats[k].terrain_logged = 0;
            rt_log("rt: terrain: match %u starts (frame %u, after %u frames / %.1f s without terrain)",
                   match, R.frame, match > 1 ? R.frame - last_frame : 0, match > 1 ? (now - last_us) * 1e-6 : 0.0);
        }
        last_frame = R.frame; last_us = now;
    }
    if (!m->terrain_logged) {
        m->terrain_logged = 1;
        rt_log("rt: terrain texture %08x%s", m->hash, m->shell_h > 0 ? " (shell layers)" : "");
    }""")
out["rt_core.c"] = s

s = Path("surfaces.py").read_text(encoding="utf-8")
s = rep(s, """    python surfaces.py reload                    make the game read wumrt_surfaces.ini again
""", """    python surfaces.py matches [NAMES] [OUT_PREFIX]   the same, one sheet and one list per match of this
                                                 game start (the core logs "rt: terrain: match N starts");
                                                 NAMES = level names in the order they were played,
                                                 comma-separated, to label them and print ready-made
                                                 [Level] / textures blocks for wumrt_grades.ini.
                                                 Run `materials.py collect` in each match first, so the
                                                 sheets have the pictures (out/matlib).
    python surfaces.py reload                    make the game read wumrt_surfaces.ini again
""")
s = rep(s, """    elif a[0] == "reload":
        import rt""", """    elif a[0] == "matches":
        names = a[1].split(",") if len(a) > 1 and a[1] else []
        prefix = a[2] if len(a) > 2 else str(HERE / "out" / "terrain_match")
        text = LOG.read_text(errors="replace")
        parts = re.split(r"rt: terrain: match (\\d+) starts[^\\n]*", text)
        kinds = listed()
        for i in range(1, len(parts) - 1, 2):
            n = int(parts[i])
            keys = list(dict.fromkeys(re.findall(r"rt: terrain texture ([0-9a-f]{8})", parts[i + 1])))
            if not keys:
                continue
            name = names[n - 1].strip() if n - 1 < len(names) else f"match {n}"
            sheets(keys, f"{prefix}{n}")
            new = [k for k in keys if k not in kinds]
            print(f"match {n} ({name}): {len(keys)} terrain textures, {len(new)} not in wumrt_surfaces.ini")
            print(f"[{name}]\\ntextures {' '.join(keys)}\\n")
    elif a[0] == "reload":
        import rt""")
out["surfaces.py"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
