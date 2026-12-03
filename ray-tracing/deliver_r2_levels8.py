"""
textures -> r2: the 8 levels dumped in run 3 (2026-12-03, last game session of r2's wumrt.log:
matches 1-3 Apple / Grave / Dragon, then 4-11 in the plan's order, checked by their textures'
themes). Adds careful sand/rock tags to wumrt_surfaces.ini, the levels' terrain texture lists to
wumrt_grades.ini COMMENTED (enabling them would switch on level grades nobody has judged), and fixes
`surfaces.py matches`: the match count restarts at every core reload, so it now reads only the last
session (from the last "match 1 starts") and maps NAMES in order within it.
Run from r2's ray-tracing folder.
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = Path("../../rt-sandbox/wumrt.log")
NAMES = ["Riverboat Harbour", "D-Day", "Ragnarok and Roll", "Movie Mayhem", "Alien Juice Suckers",
         "Tree Village Trouble", "Shiver Me Timbers", "Helter Skelter"]
SURF = """
# Run 3 (2026-12-03, textures): the 8 levels that had no terrain list, dumped per match in r2.
# None has a green ground texture that is clearly grass (D-Day's olive greens 9bc1930c, 62bec896,
# 350655eb, a8722c60 may be field or army paint: left out until seen in game). Sand/rock only where
# plain and bright.
f0c6744e sand       # Riverboat Harbour: sand with pebbles and small plants
5c3c3521 sand       # Riverboat Harbour: pale sand with tracks
e8cd4945 rock       # Riverboat Harbour: orange cracked rock
0131b665 rock       # Riverboat Harbour: orange cracked rock, flatter
1d9d0d23 sand       # D-Day: beach sand with footprints
ae0ffaca sand       # D-Day: pale beach sand
8b9fcd30 rock       # D-Day: pink-brown rubble stones
"""


def rep(s, old, new, n=1):
    assert s.count(old) == n, (old[:80], s.count(old))
    return s.replace(old, new)


def last_session():
    lines = LOG.read_text(errors="replace").splitlines()
    starts = [i for i, l in enumerate(lines) if re.search(r"terrain: match 1 starts", l)]
    cur, m = None, {}
    for l in lines[starts[-1]:]:
        g = re.search(r"terrain: match (\d+) starts", l)
        if g:
            cur = int(g.group(1)); m[cur] = []; continue
        g = re.search(r"rt: terrain texture ([0-9a-f]{8})", l)
        if g and cur and g.group(1) not in m[cur]:
            m[cur].append(g.group(1))
    return m


out = {}
s = Path("wumrt_surfaces.ini").read_text(encoding="utf-8")
if "f0c6744e" not in s:
    s = s.rstrip("\n") + "\n" + SURF
out["wumrt_surfaces.ini"] = s

# the lists were saved from r2's run-3 log (it has been overwritten since): out/r2matchK.txt
m = {k: (HERE / "out" / f"r2match{k}.txt").read_text().split() for k in range(4, 12)}
assert all(len(v) >= 10 for v in m.values()), {k: len(v) for k, v in m.items()}
s = Path("wumrt_grades.ini").read_text(encoding="utf-8")
for k, name in zip(range(4, 12), NAMES):
    hs = " ".join(m[k])
    pat = re.compile(r"(\[" + re.escape(name) + r"\][^\n]*\n)textures\s*\n")
    assert len(pat.findall(s)) == 1, name
    s = pat.sub(lambda g: g.group(1) + "# textures " + hs + "     # run 3 dump (textures, 2026-12-03): uncomment to use\n", s, count=1)
out["wumrt_grades.ini"] = s

s = Path("surfaces.py").read_text(encoding="utf-8")
s = rep(s, """        text = LOG.read_text(errors="replace")
        parts = re.split(r"rt: terrain: match (\\d+) starts[^\\n]*", text)""", """        text = LOG.read_text(errors="replace")
        # the count restarts at every core reload: only the last session (from its "match 1")
        cut = [g.start() for g in re.finditer(r"rt: terrain: match 1 starts", text)]
        if cut:
            print(f"last of {len(cut)} sessions in the log")
            text = text[cut[-1] - 30 if cut[-1] >= 30 else 0:]
        parts = re.split(r"rt: terrain: match (\\d+) starts[^\\n]*", text)""")
out["surfaces.py"] = s

for name, text in out.items():
    Path(name).write_text(text, encoding="utf-8", newline="\n")
print("delivered:", ", ".join(out))
