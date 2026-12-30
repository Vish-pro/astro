"""Work out the shipped sky events (see jyotish/ephem_table.py). Takes a few minutes; run once.

    python tools/build_ephemeris.py
"""
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from jyotish import core, ephem_table, transits  # noqa: E402
from jyotish.constants import PLANETS  # noqa: E402

FIRST, LAST = 1900, 2101
jd0 = core.jd_ut(datetime(FIRST, 1, 1, tzinfo=timezone.utc))
jd1 = core.jd_ut(datetime(LAST, 1, 1, tzinfo=timezone.utc))
movers = [p for p in PLANETS if p != "Moon"]
out = {p: [] for p in movers}
start = {}
for p in movers:
    b = core.planet(jd0, p)
    start[p] = {"sign": b.sign, "retro": b.retro}
CHUNK = 3652.5  # scan ten years at a time, with the planet's state carried across the seam
t = jd0
while t < jd1:
    t2 = min(t + CHUNK, jd1)
    for e in transits.scan(t, t2):
        out[e.planet].append([round(e.jd, 7), ephem_table.KINDS.index(e.kind), e.detail])
    print(datetime(FIRST, 1, 1).year + round((t2 - jd0) / 365.25), flush=True)
    t = t2
doc = {"settings": "lahiri/mean (core.DEFAULT)", "jd0": jd0, "jd1": jd1, "start": start, "events": out,
       "made_by": "tools/build_ephemeris.py with transits.scan"}
ephem_table.DATA.write_bytes(gzip.compress(json.dumps(doc, separators=(",", ":")).encode(), 9))
print(ephem_table.DATA, ephem_table.DATA.stat().st_size, sum(len(v) for v in out.values()))
