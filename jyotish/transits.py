"""Transit events and transit periods.

Events: sign changes (ingress) of every planet, retrograde/direct stations,
combustion start/end, and optionally Moon ingress and nakshatra changes.
A transit period runs from one non-Moon ingress to the next.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import core, ephem_table
from .constants import COMBUSTION_ORB, COMBUSTION_ORB_RETRO, NAKSHATRAS, PLANETS, SIGNS

SLOW_FIRST = ["Saturn", "Rahu", "Ketu", "Jupiter", "Mars", "Sun", "Venus", "Mercury"]
STEP = {"Moon": 0.1, "Sun": 0.5, "Mercury": 0.25, "Venus": 0.5, "Mars": 0.5,
        "Jupiter": 1.0, "Saturn": 2.0, "Rahu": 2.0, "Ketu": 2.0}


@dataclass
class Event:
    jd: float
    planet: str
    kind: str          # ingress | station_retro | station_direct | combust_start | combust_end | nak_ingress
    detail: dict = field(default_factory=dict)

    def as_dict(self, tz: str) -> dict:
        return {"when": core.jd_to_local(self.jd, tz).strftime("%Y-%m-%d %H:%M"),
                "planet": self.planet, "event": self.kind, **self.detail}


def _bisect(f, lo: float, hi: float, it: int = 40) -> float:
    flo = f(lo)
    for _ in range(it):
        mid = (lo + hi) / 2
        if f(mid) == flo:
            lo = mid
        else:
            hi = mid
    return hi


def _combust(jd: float, planet: str, s: core.Settings) -> bool:
    if planet not in COMBUSTION_ORB or planet == "Moon":
        return False
    b = core.planet(jd, planet, s)
    sun = core.planet(jd, "Sun", s).lon
    orb = COMBUSTION_ORB_RETRO.get(planet, COMBUSTION_ORB[planet]) if b.retro else COMBUSTION_ORB[planet]
    return abs((b.lon - sun + 180) % 360 - 180) <= orb


def scan(jd0: float, jd1: float, s: core.Settings = core.DEFAULT, planets=None,
         include_moon: bool = False, nakshatras: bool = False) -> list[Event]:
    planets = list(planets or [p for p in PLANETS if p != "Moon"])
    if include_moon and "Moon" not in planets:
        planets.append("Moon")
    if not nakshatras and "Moon" not in planets and ephem_table.covers(jd0, jd1, s):
        return ephem_table.events(jd0, jd1, planets)  # worked out once at build time
    events: list[Event] = []
    for p in planets:
        step = STEP[p]
        sign = lambda t, p=p: core.planet(t, p, s).sign
        nak = lambda t, p=p: core.planet(t, p, s).nakshatra
        retro = lambda t, p=p: core.planet(t, p, s).speed < 0
        comb = lambda t, p=p: _combust(t, p, s)
        t = jd0
        prev = (sign(t), nak(t), retro(t), comb(t))
        while t < jd1:
            t2 = min(t + step, jd1)
            cur = (sign(t2), nak(t2), retro(t2), comb(t2))
            if cur[0] != prev[0]:
                when = _bisect(sign, t, t2)
                b = core.planet(when + 1e-4, p, s)
                events.append(Event(when, p, "ingress", {"to": SIGNS[b.sign], "from": SIGNS[prev[0]],
                                                         "retro": b.retro}))
            if nakshatras and cur[1] != prev[1]:
                when = _bisect(nak, t, t2)
                events.append(Event(when, p, "nak_ingress", {"to": NAKSHATRAS[cur[1]]}))
            if p not in ("Sun", "Moon", "Rahu", "Ketu") and cur[2] != prev[2]:
                when = _bisect(retro, t, t2)
                b = core.planet(when, p, s)
                events.append(Event(when, p, "station_retro" if cur[2] else "station_direct",
                                    {"at": f"{SIGNS[b.sign]} {core.fmt_deg(b.deg)}"}))
            if cur[3] != prev[3]:
                when = _bisect(comb, t, t2)
                events.append(Event(when, p, "combust_start" if cur[3] else "combust_end", {}))
            prev, t = cur, t2
    events.sort(key=lambda e: e.jd)
    return events


def ingress_list(jd0: float, jd1: float, planet: str, s: core.Settings = core.DEFAULT) -> list[Event]:
    return [e for e in scan(jd0, jd1, s, planets=[planet]) if e.kind == "ingress"]


def stay_window(jd: float, planet: str, s: core.Settings = core.DEFAULT, max_days: float = 7000) -> tuple[float, float]:
    """When the planet entered its current sign and when it leaves (handles retro re-entry as a new stay)."""
    if planet != "Moon" and ephem_table.covers(jd - max_days, jd + max_days, s):
        a, b = ephem_table.stay(planet, jd)
        if a is not None and b is not None:
            return a, b
    step = STEP[planet] * 4
    sign = lambda t: core.planet(t, planet, s).sign
    here = sign(jd)
    lo = jd
    while sign(lo - step) == here and jd - lo < max_days:
        lo -= step
    start = _bisect(sign, lo - step, lo) if jd - lo < max_days else lo
    hi = jd
    while sign(hi + step) == here and hi - jd < max_days:
        hi += step
    end = _bisect(sign, hi, hi + step) if hi - jd < max_days else hi
    return start, end


@dataclass
class TransitPeriod:
    start: float
    end: float
    trigger: Event | None
    snapshot: dict
    events: list[Event]


def periods(jd0: float, jd1: float, s: core.Settings = core.DEFAULT) -> list[TransitPeriod]:
    evs = scan(jd0, jd1, s)
    bounds = [jd0] + [e.jd for e in evs if e.kind == "ingress"] + [jd1]
    triggers = [None] + [e for e in evs if e.kind == "ingress"]
    out = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        if b - a < 1e-3:
            continue
        mid = (a + b) / 2
        snap = core.planets(mid, s)
        inside = [e for e in evs if a <= e.jd < b and e.kind != "ingress"]
        out.append(TransitPeriod(a, b, triggers[i], snap, inside))
    return out


def sade_sati(chart, years: int = 100, s: core.Settings = core.DEFAULT) -> list[dict]:
    """Sade Sati phases (Saturn in 12th, 1st, 2nd from natal Moon) and Dhaiya (4th, 8th)."""
    jd0 = chart.jd
    jd1 = jd0 + years * 365.25
    moon = chart.moon_sign
    labels = {(moon - 1) % 12: "Sade Sati phase 1 (rising, 12th from Moon)",
              moon: "Sade Sati phase 2 (peak, over Moon)",
              (moon + 1) % 12: "Sade Sati phase 3 (setting, 2nd from Moon)",
              (moon + 3) % 12: "Dhaiya / Kantaka Shani (4th from Moon)",
              (moon + 7) % 12: "Ashtama Shani (8th from Moon)"}
    evs = ingress_list(jd0, jd1, "Saturn", s)
    cuts = [jd0] + [e.jd for e in evs] + [jd1]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        sg = core.planet((a + b) / 2, "Saturn", s).sign
        if sg in labels:
            out.append({"phase": labels[sg], "sign": SIGNS[sg], "start_jd": a, "end_jd": b,
                        "start": core.jd_to_local(a, chart.birth.place.tz).strftime("%Y-%m-%d"),
                        "end": core.jd_to_local(b, chart.birth.place.tz).strftime("%Y-%m-%d"),
                        "years": round((b - a) / 365.25, 2)})
    return out
