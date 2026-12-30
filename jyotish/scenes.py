"""Transit -> everyday scene timeline (rules in rules/scenes.yaml).

Houses are counted from the natal Moon sign. Each window runs from one sign
ingress (or retrograde station) to the next, so the dates come straight from the
ephemeris. Output is a dated list of likely situations with a one-line reason;
no chart drawing and no sign listing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from . import rulefile
from . import core, ephem_table

RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "scenes.yaml"
MOVERS = ["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Rahu", "Ketu"]
SLOW = {"Mars", "Jupiter", "Saturn", "Rahu", "Ketu"}
ORD = {1: "1st", 2: "2nd", 3: "3rd"}
HOUSE_THEME = {
    1: "self, body and image", 2: "family money, speech, food and teeth", 3: "courage, siblings, gadgets and short trips",
    4: "home, vehicle and comfort", 5: "romance, risk-taking and studies", 6: "rivals, debts and daily work",
    7: "spouse and partners", 8: "sudden events, secrets and paperwork", 9: "luck, elders and long travel",
    10: "career and status", 11: "gains and friends", 12: "expenses, sleep and far places",
}


def ordinal(n: int) -> str:
    return ORD.get(n, f"{n}th")


def rules() -> dict:
    global _RULES
    try:
        return _RULES
    except NameError:
        _RULES = rulefile.load(RULES_PATH)
        return _RULES


@dataclass
class Segment:
    planet: str
    sign: int
    start: datetime
    end: datetime
    retro_spans: list = field(default_factory=list)


def _state(jd: float, s: core.Settings):
    out = {}
    for p in MOVERS:
        b = core.planet(jd, p, s)
        out[p] = (core.sign_of(b.lon), bool(b.retro))
    return out


def _refine(t0: datetime, t1: datetime, test, s: core.Settings) -> datetime:
    """Bisect to the hour where test(state) flips between t0 and t1."""
    for _ in range(12):
        mid = t0 + (t1 - t0) / 2
        if test(_state(core.jd_ut(mid), s)):
            t1 = mid
        else:
            t0 = mid
    return t1


def scan(start: datetime, end: datetime, s: core.Settings = core.DEFAULT):
    """Return (segments, stations). Segments merge retro re-entries into one stay per sign visit."""
    lo, hi = start - timedelta(days=400), end + timedelta(days=400)
    if ephem_table.covers(core.jd_ut(lo), core.jd_ut(hi), s):
        return _scan_table(start, end, lo, hi)
    step = timedelta(hours=12)
    t = start - timedelta(days=400)  # look back so the first segment has its true start
    prev = _state(core.jd_ut(t), s)
    open_seg: dict[str, Segment] = {p: Segment(p, prev[p][0], t, t) for p in MOVERS}
    segs: list[Segment] = []
    stations: list[tuple[str, str, int, datetime]] = []
    retro_start: dict[str, datetime | None] = {p: (t if prev[p][1] else None) for p in MOVERS}
    while t < end + timedelta(days=400):
        t2 = t + step
        cur = _state(core.jd_ut(t2), s)
        for p in MOVERS:
            if cur[p][0] != prev[p][0]:
                when = _refine(t, t2, lambda st, p=p, sg=prev[p][0]: st[p][0] != sg, s)
                seg = open_seg[p]
                seg.end = when
                segs.append(seg)
                open_seg[p] = Segment(p, cur[p][0], when, when)
            if p not in ("Sun", "Rahu", "Ketu") and cur[p][1] != prev[p][1]:
                when = _refine(t, t2, lambda st, p=p, r=prev[p][1]: st[p][1] != r, s)
                kind = "retro" if cur[p][1] else "direct"
                stations.append((p, kind, cur[p][0], when))
                if kind == "retro":
                    retro_start[p] = when
                elif retro_start[p] is not None:
                    open_seg[p].retro_spans.append((retro_start[p], when))
                    retro_start[p] = None
        prev, t = cur, t2
    for p in MOVERS:
        seg = open_seg[p]
        seg.end = t
        segs.append(seg)
    segs = [g for g in segs if g.end > start and g.start < end]
    return segs, stations


def _scan_table(start: datetime, end: datetime, lo: datetime, hi: datetime):
    """scan() read from the shipped sky events, same shape and meaning."""
    jlo, jhi = core.jd_ut(lo), core.jd_ut(hi)
    segs: list[Segment] = []
    stations: list[tuple[str, str, int, datetime]] = []
    for p in MOVERS:
        seg = Segment(p, ephem_table.sign_at(p, jlo), lo, lo)
        retro_start = lo if (p not in ("Sun", "Rahu", "Ketu") and ephem_table.retro_at(p, jlo)) else None
        evs = [(jd, "ingress", d) for jd, d in ephem_table.ingresses(p, jlo, jhi)]
        if p not in ("Sun", "Rahu", "Ketu"):
            evs += [(jd, k, None) for jd, k in ephem_table.stations(p, jlo, jhi)]
        for jd, kind, d in sorted(evs, key=lambda e: e[0]):
            when = core.jd_to_utc(jd)
            if kind == "ingress":
                seg.end = when
                segs.append(seg)
                seg = Segment(p, ephem_table.SIGN_INDEX[d["to"]], when, when)
            else:
                retro = kind == "station_retro"
                stations.append((p, "retro" if retro else "direct", ephem_table.sign_at(p, jd + 1e-6), when))
                if retro:
                    retro_start = when
                elif retro_start is not None:
                    seg.retro_spans.append((retro_start, when))
                    retro_start = None
        seg.end = hi
        segs.append(seg)
    stations.sort(key=lambda x: x[3])
    return [g for g in segs if g.end > start and g.start < end], stations


def _house(sign: int, moon_sign: int) -> int:
    return (sign - moon_sign) % 12 + 1


def _jup_touches(jup_house: int, target: int) -> bool:
    return any((jup_house + k - 1 - 1) % 12 + 1 == target for k in (1, 5, 7, 9))


def _fmt(d: datetime, tz: str | None = None) -> str:
    if tz:
        from zoneinfo import ZoneInfo
        d = d.astimezone(ZoneInfo(tz))
    return f"{d.day} {d.strftime('%b')}"


def timeline(chart, year: int, s: core.Settings = core.DEFAULT) -> dict:
    R = rules()
    moon = chart.bodies["Moon"].sign
    y0 = datetime(year, 1, 1, tzinfo=timezone.utc)
    y1 = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
    segs, stations = scan(y0, y1, s)
    items, all_year = [], []

    for g in segs:
        h = _house(g.sign, moon)
        entry = R["planets"].get(g.planet, {}).get(h)
        if not entry:
            continue
        if g.planet not in SLOW and not entry.get("notable"):
            continue
        a, b = max(g.start, y0), min(g.end, y1)
        reason = f"{g.planet} moves through the {ordinal(h)} house from your Moon ({HOUSE_THEME[h]})"
        row = {"start": a, "end": b, "planet": g.planet, "house": h, "scenes": entry["scenes"],
               "care": entry.get("care"), "note": entry.get("note"), "good": entry.get("good"),
               "src": entry.get("src"), "reason": reason}
        if (b - a).days > 240 and g.planet in ("Saturn", "Rahu", "Ketu"):
            all_year.append(row)
        else:
            items.append(row)

    # Mercury retrograde windows
    mr = R["retro"]["Mercury"]
    st_m = [x for x in stations if x[0] == "Mercury"]
    for i, (p, kind, sign, when) in enumerate(st_m):
        if kind != "retro":
            continue
        nxt = next((x for x in st_m[i + 1:] if x[1] == "direct"), None)
        if not nxt or nxt[3] < y0 or when > y1:
            continue
        houses = {_house(sign, moon), _house(nxt[2], moon)}
        sc = list(mr["any"])
        for hh in sorted(houses):
            for line in mr["houses"].get(hh, []):
                if line not in sc:
                    sc.append(line)
        items.append({"start": max(when, y0), "end": min(nxt[3], y1), "planet": "Mercury", "house": min(houses),
                      "scenes": sc, "src": mr["src"],
                      "reason": "Mercury runs backwards through the " + " and ".join(ordinal(x) for x in sorted(houses))
                                + " house from your Moon"})
    # Jupiter turning direct
    for p, kind, sign, when in stations:
        if p == "Jupiter" and kind == "direct" and y0 <= when < y1:
            jd = R["retro"]["Jupiter_direct"]
            items.append({"start": when, "end": when + timedelta(days=21), "planet": "Jupiter",
                          "house": _house(sign, moon), "scenes": jd["scenes"], "src": jd["src"],
                          "reason": "Jupiter turns direct after its backward phase"})

    # combos
    sat = [g for g in segs if g.planet == "Saturn"]
    jup = [g for g in segs if g.planet == "Jupiter"]
    combos = {c["id"]: c for c in R["combos"]}
    for sg in sat:
        if _house(sg.sign, moon) != 11:
            continue
        for jg in jup:
            if not _jup_touches(_house(jg.sign, moon), 11):
                continue
            a, b = max(sg.start, jg.start, y0), min(sg.end, jg.end, y1)
            if b > a:
                c = combos["GOLDEN_WINDOW"]
                items.append({"start": a, "end": b, "planet": "Jupiter+Saturn", "house": 11, "scenes": c["scenes"],
                              "src": c["src"], "golden": True,
                              "reason": "Saturn sits in the 11th house of gains from your Moon while Jupiter supports it"})
    for i in range(1, len(sat)):
        if (sat[i].sign - sat[i - 1].sign) % 12 == 11 and y0 <= sat[i].start < y1:
            c = combos["SATURN_RETURNS_BACK"]
            items.append({"start": sat[i].start, "end": sat[i].start + timedelta(days=30), "planet": "Saturn",
                          "house": _house(sat[i].sign, moon), "scenes": c["scenes"], "src": c["src"],
                          "reason": "Saturn steps back into the previous sign"})

    items = [r for r in items if (r["end"] - r["start"]).total_seconds() >= 3 * 86400 or r["planet"] == "Jupiter"]
    items.sort(key=lambda r: (r["start"], r["end"]))
    tz = getattr(getattr(getattr(chart, "birth", None), "place", None), "tz", None)
    return {"year": year, "basis": "Moon sign", "all_year": all_year, "items": items, "tz": tz,
            "y0": y0, "y1": y1}


def _span(r: dict, t: dict) -> str:
    tz = t.get("tz")
    a = "1 Jan" if r["start"] <= t["y0"] else _fmt(r["start"], tz)
    b = "31 Dec" if r["end"] >= t["y1"] else _fmt(r["end"], tz)
    if a == "1 Jan" and b == "31 Dec":
        return "All year"
    return a if a == b else f"{a} to {b}"


def render_text(t: dict, dasha_line: str | None = None) -> str:
    out = [f"{t['year']}: what is likely, window by window", ""]
    if dasha_line:
        out += [dasha_line, ""]
    if t["all_year"]:
        out.append("Running most of the year")
        for r in t["all_year"]:
            out.append(f"- {_span(r, t)}: " + "; ".join(r["scenes"]) + ".")
            out.append(f"  Why: {r['reason']}.")
        out.append("")
    out.append("Window by window")
    for r in t["items"]:
        span = _span(r, t)
        tag = " (best window)" if r.get("golden") else ""
        out.append(f"- {span}{tag}: " + "; ".join(r["scenes"]) + ".")
        extra = r.get("care") or r.get("note")
        if extra:
            out.append(f"  Care: {extra}.")
        out.append(f"  Why: {r['reason']}.")
    out += ["", "These are likely situations drawn from transit rules, not certainties."]
    return "\n".join(out)
