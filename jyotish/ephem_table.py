"""Sky events worked out once, shipped with the app.

Planet sign changes, retrograde and direct stations and combustion for every planet but the Moon,
1900 to 2100, with the default settings (Lahiri, mean node). They do not depend on anyone's birth,
so tools/build_ephemeris.py works them out once with the same search the engine uses
(transits.scan) and stores them in data/sky_events.json.gz. Searches that fall inside that range
then read the table instead of asking the ephemeris tens of thousands of times, which is what made
year pages slow on a phone. Anything outside the range, or with other settings, is computed as before.
"""
from __future__ import annotations

import gzip
import json
from bisect import bisect_left, bisect_right
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "sky_events.json.gz"
KINDS = ["ingress", "station_retro", "station_direct", "combust_start", "combust_end"]


@lru_cache(maxsize=1)
def _table() -> dict | None:
    if not DATA.exists():
        return None
    doc = json.loads(gzip.decompress(DATA.read_bytes()).decode("utf-8"))
    per: dict[str, dict] = {}
    for p, rows in doc["events"].items():
        evs = [(r[0], KINDS[r[1]], r[2]) for r in rows]
        per[p] = {"all": evs, "jds": [e[0] for e in evs],
                  "ing": [e for e in evs if e[1] == "ingress"],
                  "ing_jds": [e[0] for e in evs if e[1] == "ingress"],
                  "st": [e for e in evs if e[1].startswith("station")],
                  "st_jds": [e[0] for e in evs if e[1].startswith("station")],
                  "start": doc["start"][p]}
    return {"jd0": doc["jd0"], "jd1": doc["jd1"], "settings": doc["settings"], "per": per}


def covers(jd0: float, jd1: float, s) -> bool:
    from . import core
    t = _table()
    return bool(t) and s == core.DEFAULT and t["jd0"] <= jd0 and jd1 <= t["jd1"]


def events(jd0: float, jd1: float, planets) -> list:
    """transits.Event objects for these planets with jd0 <= jd < jd1, in time order."""
    from .transits import Event
    per = _table()["per"]
    out = []
    for p in planets:
        d = per[p]
        i, j = bisect_left(d["jds"], jd0), bisect_left(d["jds"], jd1)
        out += [Event(jd, p, kind, dict(detail)) for jd, kind, detail in d["all"][i:j]]
    out.sort(key=lambda e: e.jd)
    return out


def sign_at(planet: str, jd: float) -> int:
    d = _table()["per"][planet]
    i = bisect_right(d["ing_jds"], jd)
    return d["start"]["sign"] if i == 0 else SIGN_INDEX[d["ing"][i - 1][2]["to"]]


def retro_at(planet: str, jd: float) -> bool:
    d = _table()["per"][planet]
    i = bisect_right(d["st_jds"], jd)
    return d["start"]["retro"] if i == 0 else d["st"][i - 1][1] == "station_retro"


def stay(planet: str, jd: float) -> tuple[float | None, float | None]:
    """Last sign change at or before jd and the next one after it (None past the table's ends)."""
    d = _table()["per"][planet]
    i = bisect_right(d["ing_jds"], jd)
    return (d["ing_jds"][i - 1] if i else None), (d["ing_jds"][i] if i < len(d["ing_jds"]) else None)


def ingresses(planet: str, jd0: float, jd1: float) -> list[tuple[float, dict]]:
    d = _table()["per"][planet]
    i, j = bisect_left(d["ing_jds"], jd0), bisect_left(d["ing_jds"], jd1)
    return [(e[0], e[2]) for e in d["ing"][i:j]]


def stations(planet: str, jd0: float, jd1: float) -> list[tuple[float, str]]:
    d = _table()["per"][planet]
    i, j = bisect_left(d["st_jds"], jd0), bisect_left(d["st_jds"], jd1)
    return [(e[0], e[1]) for e in d["st"][i:j]]


from .constants import SIGNS  # noqa: E402

SIGN_INDEX = {n: i for i, n in enumerate(SIGNS)}
