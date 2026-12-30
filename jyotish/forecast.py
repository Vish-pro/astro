"""Prediction layer: turns sky facts into scored, cited reasons.

Every point added to a life area comes from a named rule (see rules/*.yaml).
The forecast text is built only from those reasons.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, time
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import rulefile
from . import aspects, ashtakavarga, core, dasha, panchang, transits
from .constants import (AREAS, EXALTATION, NAKSHATRAS, OWN_SIGNS, PLANETS, SIGN_LORD, SIGNS,
                        TARA_NAMES)

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


@lru_cache
def rules() -> dict:
    return {p.stem: rulefile.load(p) for p in RULES_DIR.glob("*.yaml")}


SLOW = {"Jupiter", "Saturn", "Rahu", "Ketu"}


@dataclass
class Reason:
    rule: str
    text: str
    points: float
    areas: dict[str, float]
    source: str
    layer: str = "day"   # "day" = changes day to day; "season" = slow planets, months long

    def as_dict(self):
        return {"rule": self.rule, "layer": self.layer, "text": self.text, "points": round(self.points, 2),
                "areas": self.areas, "source": self.source}


@dataclass
class Score:
    reasons: list[Reason] = field(default_factory=list)

    def add(self, r: Reason):
        self.reasons.append(r)

    def areas(self, layer: str | None = None) -> dict[str, float]:
        """0-10 per area, 5 = neutral.

        Net points are divided by the total weight that reached the area plus a
        prior of 2, so areas fed by many rules are not pushed to the extremes and
        thin evidence stays near 5.
        """
        net = {a: 0.0 for a in AREAS}
        gross = {a: 0.0 for a in AREAS}
        for r in self.reasons:
            if layer and r.layer != layer:
                continue
            for a, share in r.areas.items():
                net[a] += r.points * share
                gross[a] += abs(r.points) * share
        return {a: round(5 + 5 * net[a] / (gross[a] + 2), 1) for a in AREAS}

    def top(self, area: str, n: int = 3, sign: int = 0, layer: str | None = None) -> list[Reason]:
        rel = [r for r in self.reasons if area in r.areas and r.points != 0 and r.points * sign >= 0
               and (layer is None or r.layer == layer)]
        return sorted(rel, key=lambda r: -abs(r.points * r.areas[area]))[:n]


# ---------------------------------------------------------------- natal facts

def dignity(planet: str, sign: int) -> str:
    if planet in EXALTATION:
        if EXALTATION[planet] == sign:
            return "exalted"
        if (EXALTATION[planet] + 6) % 12 == sign:
            return "debilitated"
    if sign in OWN_SIGNS.get(planet, []):
        return "own sign"
    return ""


def houses_owned(chart, planet: str) -> list[int]:
    return sorted(((s - chart.lagna_sign) % 12) + 1 for s in OWN_SIGNS.get(planet, []))


def natal_summary(chart) -> dict:
    out = {"lagna": {"sign": SIGNS[chart.lagna_sign], "deg": core.fmt_deg(chart.lagna % 30),
                     "lord": SIGN_LORD[chart.lagna_sign]},
           "moon_sign": SIGNS[chart.moon_sign],
           "birth_nakshatra": NAKSHATRAS[chart.bodies["Moon"].nakshatra],
           "ayanamsa": core.fmt_deg(chart.ayanamsa), "planets": []}
    for name, b in chart.bodies.items():
        d = b.describe()
        d.update(house=chart.house_of(name), owns=houses_owned(chart, name), dignity=dignity(name, b.sign))
        out["planets"].append(d)
    signs = {n: b.sign for n, b in chart.bodies.items()}
    out["aspects"] = [{"from": p, "to": q, "house": h} for p, q, h in
                      aspects.aspects_between(signs, signs, chart.settings.node_aspects, same_set=True)]
    return out


# ------------------------------------------------------------- transit state

def transit_state(chart, jd: float) -> dict:
    s = chart.settings
    g = rules()["gochar"]
    bav = ashtakavarga.bav(chart)
    now = core.planets(jd, s)
    moon_sign = chart.moon_sign
    from_moon = {p: (b.sign - moon_sign) % 12 + 1 for p, b in now.items()}
    state = {}
    for p, b in now.items():
        tab = g["planets"][p]
        h = from_moon[p]
        good = h in tab["good"]
        blocked_by = None
        if good:
            vh = tab["vedha"][tab["good"].index(h)]
            for q, qh in from_moon.items():
                if q == p or qh != vh:
                    continue
                if [p, q] in g["vedha_exempt"] or [q, p] in g["vedha_exempt"]:
                    continue
                if {p, q} == {"Rahu", "Ketu"}:
                    continue
                blocked_by = q
                break
        bindus = bav[p][b.sign] if p in bav else None
        state[p] = {"sign": b.sign, "lon": b.lon, "retro": b.retro, "house_from_moon": h,
                    "house_from_lagna": (b.sign - chart.lagna_sign) % 12 + 1,
                    "good": good, "vedha_by": blocked_by, "bindus": bindus,
                    "combust": transits._combust(jd, p, s), "nakshatra": b.nakshatra}
    return state


def _areas_for(p: str, house_from_lagna: int) -> dict[str, float]:
    w = rules()["weights"]
    out: dict[str, float] = {}
    for a, v in w["house_areas"][house_from_lagna].items():
        out[a] = out.get(a, 0) + 0.6 * v
    for a, v in w["karaka_areas"][p].items():
        out[a] = out.get(a, 0) + 0.4 * v
    return {a: round(v, 2) for a, v in out.items()}


def score_transits(chart, state: dict, dasha_lords: dict[str, str], include_moon: bool, score: Score):
    g, w = rules()["gochar"], rules()["weights"]
    bav_rule = w["rules"]["BAV_STRENGTH"]
    start = len(score.reasons)
    _score_transits(chart, state, dasha_lords, include_moon, score, g, w, bav_rule)
    for r in score.reasons[start:]:
        if r.text.split(" ")[0] in SLOW:
            r.layer = "season"


def _score_transits(chart, state, dasha_lords, include_moon, score, g, w, bav_rule):
    for p, st in state.items():
        if p == "Moon" and not include_moon:
            continue
        base = g["planets"][p]["weight"]
        mult = 1.0
        levels = [lvl for lvl, lord in dasha_lords.items() if lord == p]
        for lvl in levels:
            mult = max(mult, w["rules"]["DASHA_LORD_TRANSIT"]["multiplier"][lvl])
        h = st["house_from_moon"]
        area = _areas_for(p, st["house_from_lagna"])
        topic = g["house_good" if st["good"] else "house_hard"][h]
        hl = st["house_from_lagna"]
        tag = f" ({', '.join(levels)} lord)" if levels else ""
        retro = " retrograde" if st["retro"] else ""
        if st["good"] and st["vedha_by"]:
            score.add(Reason("VEDHA", f"{p}{retro}{tag} in {h} from Moon would help {topic}, but {st['vedha_by']} blocks it (Vedha)",
                             0.0, area, w["rules"]["VEDHA"]["source"]))
        else:
            pts = base * mult * (1 if st["good"] else -1)
            verb = "supports" if st["good"] else "brings"
            score.add(Reason("GOCHAR", f"{p}{retro}{tag} in {SIGNS[st['sign']]} ({h} from Moon, {hl} from Lagna) {verb} {topic}",
                             pts, area, g["source"]))
        if st["bindus"] is not None:
            if st["bindus"] >= bav_rule["high"]:
                score.add(Reason("BAV_STRENGTH", f"{p} transits a sign with {st['bindus']} bindus in its Ashtakavarga: results lift",
                                 bav_rule["bonus"] * base, area, bav_rule["source"]))
            elif st["bindus"] <= bav_rule["low"]:
                score.add(Reason("BAV_STRENGTH", f"{p} transits a sign with only {st['bindus']} bindus in its Ashtakavarga: results weaken",
                                 -bav_rule["bonus"] * base, area, bav_rule["source"]))
        if st["combust"]:
            score.add(Reason("COMBUST", f"{p} is combust (close to the Sun): its results are muted",
                             -0.25 * base, area, "Surya Siddhanta orbs; verify"))


def tara(chart, nak_index: int) -> tuple[int, str]:
    count = (nak_index - chart.bodies["Moon"].nakshatra) % 27 + 1
    t = (count - 1) % 9
    return t + 1, TARA_NAMES[t]


def score_moon_layer(chart, moon_nak: int, moon_sign: int, score: Score):
    w = rules()["weights"]["rules"]
    _, name = tara(chart, moon_nak)
    pts = w["TARA"]["points"][name]
    score.add(Reason("TARA", f"Moon in {NAKSHATRAS[moon_nak]} is {name} tara from your birth star",
                     pts, {a: 1 / len(w["TARA"]["areas"]) for a in w["TARA"]["areas"]}, w["TARA"]["source"]))
    if (moon_sign - chart.moon_sign) % 12 + 1 == 8:
        c = w["CHANDRASHTAMA"]
        score.add(Reason("CHANDRASHTAMA", "Chandrashtama: Moon in the 8th sign from your natal Moon, a day for caution",
                         c["points"], {a: 1 / len(c["areas"]) for a in c["areas"]}, c["source"]))


def score_sade_sati(chart, state: dict, score: Score):
    h = state["Saturn"]["house_from_moon"]
    if h in (12, 1, 2):
        r = rules()["weights"]["rules"]["SADE_SATI"]
        phase = {12: "rising (phase 1)", 1: "peak (phase 2)", 2: "setting (phase 3)"}[h]
        score.add(Reason("SADE_SATI", f"Sade Sati is running, {phase}", r["points"],
                         {a: 1 / len(r["areas"]) for a in r["areas"]}, r["source"], layer="season"))


def dasha_chain(chart, when: datetime, depth: int = 5) -> list[dasha.Period]:
    return dasha.running(chart.bodies["Moon"].lon, chart.birth.utc, when, depth, chart.settings.year_days)


def _lords(chain) -> dict[str, str]:
    return {dasha.LEVEL_NAMES[i]: p.lord for i, p in enumerate(chain)}


# ---------------------------------------------------------------- forecasts

def day(chart, d: date, place: core.Place | None = None) -> dict:
    place = place or chart.birth.place
    s = chart.settings
    pc = panchang.panchang(d, place, s)
    rise = pc["_jd"]["sunrise"]
    noon_jd = (pc["_jd"]["sunrise"] + pc["_jd"]["sunset"]) / 2
    noon = core.jd_to_utc(noon_jd)
    chain = dasha_chain(chart, noon)
    lords = _lords(chain)
    state = transit_state(chart, noon_jd)
    score = Score()
    score_moon_layer(chart, core.planet(noon_jd, "Moon", s).nakshatra, state["Moon"]["sign"], score)
    score_transits(chart, state, lords, include_moon=True, score=score)
    score_sade_sati(chart, state, score)
    areas = score.areas("day")
    background = score.areas("season")

    good_planets = {p for p, st in state.items() if st["good"] and not st["vedha_by"]}
    rk = pc["rahu_kaal"]
    best, avoid = [], []
    for h in pc["horas"]:
        if h["start"] >= pc["sunset"]:
            break
        clash = h["start"] < rk[1] and h["end"] > rk[0]
        if h["lord"] in good_planets and h["lord"] in ("Jupiter", "Venus", "Mercury", "Moon") and not clash:
            best.append(h)
        elif h["lord"] in ("Saturn", "Mars") and h["lord"] not in good_planets:
            avoid.append(h)
    out = {
        "date": d.isoformat(), "place": place.name,
        "panchang": {k: v for k, v in pc.items() if k not in ("horas", "_jd")},
        "tara": tara(chart, core.planet(noon_jd, "Moon", s).nakshatra)[1],
        "dasha": [p.as_dict() for p in chain],
        "scores": areas,
        "background": background,
        "best_hours": [f"{h['start'][11:]}-{h['end'][11:]} ({h['lord']} hora)" for h in best],
        "caution_hours": [f"{rk[0][11:]}-{rk[1][11:]} (Rahu kaal)"] +
                         [f"{h['start'][11:]}-{h['end'][11:]} ({h['lord']} hora)" for h in avoid],
        "reasons": [r.as_dict() for r in score.reasons],
        "top_reasons": {a: [r.text for r in score.top(a)] for a in AREAS},
        "helping": {a: [r.text for r in score.top(a, 2, +1, "day")] for a in AREAS},
        "hindering": {a: [r.text for r in score.top(a, 2, -1, "day")] for a in AREAS},
        "background_reasons": {a: [r.text for r in score.top(a, 2, 0, "season")] for a in AREAS},
        "transits": {p: {"sign": SIGNS[st["sign"]], "from_moon": st["house_from_moon"],
                         "from_lagna": st["house_from_lagna"], "retro": st["retro"],
                         "combust": st["combust"], "bindus": st["bindus"]} for p, st in state.items()},
    }
    out["text"] = render_day_text(out)
    return out


def _yoga_line(pc: dict) -> str:
    """Day's panchang yoga, with the classical muhurta caution (TM_PANCHANG_YOGA classical note)."""
    from .reading import _rule
    y = pc["yoga"]
    bad = y["name"] in _rule("TM_PANCHANG_YOGA")["inauspicious_for_muhurta"]
    return (f"Yoga: {y['name']} until {y['ends'][11:]}" +
            ("; classical muhurta texts avoid starting new work in it." if bad else "."))


def _karana_line(pc: dict) -> str:
    """Karana at sunrise, with the classical Vishti (Bhadra) caution."""
    k = pc.get("karana")
    if not k:
        return ""
    return (f"Karana at sunrise: {k['name']} until {k['ends'][11:]}" +
            ("; this is Vishti (Bhadra), which classical muhurta texts avoid for starting auspicious work." if k["name"] == "Vishti" else "."))


def render_day_text(f: dict) -> str:
    pc = f["panchang"]
    sc = f["scores"]
    ordered = sorted(sc.items(), key=lambda kv: -kv[1])
    lines = [f"Forecast for {f['date']} ({pc['vara']}, {pc['tithi']['paksha']} {pc['tithi']['name']}, "
             f"Moon in {pc['nakshatra']['name']} until {pc['nakshatra']['ends'][11:]})",
             "",
             _yoga_line(pc),
             _karana_line(pc),
             "Running dasha: " + " / ".join(p["lords"].split("/")[-1] for p in f["dasha"]),
             f"Tara: {f['tara']}",
             "",
             "Tomorrow's scores (0-10, 5 = neutral; Moon, tara and fast planets): " + ", ".join(f"{a} {v}" for a, v in ordered),
             "Background this season (Jupiter, Saturn, Rahu, Ketu): " +
             ", ".join(f"{a} {v}" for a, v in sorted(f["background"].items(), key=lambda kv: -kv[1])), ""]
    for a, v in ordered[:2]:
        if f["helping"][a]:
            lines.append(f"{a.title()} {v}, helped by: " + "; ".join(f["helping"][a]) + ".")
    for a, v in ordered[-2:]:
        if f["hindering"][a]:
            lines.append(f"{a.title()} {v}, held back by: " + "; ".join(f["hindering"][a]) + ".")
    bg = f["background"]
    low = min(bg, key=bg.get)
    if f["background_reasons"][low]:
        lines.append(f"Background, {low}: " + "; ".join(f["background_reasons"][low]) + ".")
    lines += ["", "Better hours: " + (", ".join(f["best_hours"][:4]) or "none stand out"),
              "Careful hours: " + ", ".join(f["caution_hours"][:4]),
              "", "Guidance for reflection, not certainty."]
    return "\n".join(lines)


def days(chart, start: date, n: int, place: core.Place | None = None) -> list[dict]:
    return [day(chart, start + timedelta(days=i), place) for i in range(n)]


def period_report(chart, start: datetime, end: datetime) -> list[dict]:
    """Transit periods (one ingress to the next) with full detail."""
    s = chart.settings
    tz = chart.birth.place.tz
    jd0, jd1 = core.jd_ut(start), core.jd_ut(end)
    out = []
    natal_signs = {n: b.sign for n, b in chart.bodies.items()}
    natal_signs["Lagna"] = chart.lagna_sign
    for per in transits.periods(jd0, jd1, s):
        mid = (per.start + per.end) / 2
        chain = dasha_chain(chart, core.jd_to_utc(mid), depth=3)
        state = transit_state(chart, mid)
        score = Score()
        score_transits(chart, state, _lords(chain), include_moon=False, score=score)
        score_sade_sati(chart, state, score)
        tsigns = {p: st["sign"] for p, st in state.items()}
        placements = []
        for p, st in state.items():
            if p == "Moon":
                continue
            a, b = transits.stay_window(mid, p, s)
            placements.append({
                "planet": p, "sign": SIGNS[st["sign"]], "nakshatra": NAKSHATRAS[st["nakshatra"]],
                "from_lagna": st["house_from_lagna"], "from_moon": st["house_from_moon"],
                "retro": st["retro"], "combust": st["combust"], "bindus": st["bindus"],
                "gochar": "good" if st["good"] and not st["vedha_by"] else ("blocked" if st["vedha_by"] else "hard"),
                "in_sign_from": core.jd_to_local(a, tz).strftime("%Y-%m-%d"),
                "in_sign_until": core.jd_to_local(b, tz).strftime("%Y-%m-%d"),
            })
        trig = per.trigger
        out.append({
            "start": core.jd_to_local(per.start, tz).strftime("%Y-%m-%d %H:%M"),
            "end": core.jd_to_local(per.end, tz).strftime("%Y-%m-%d %H:%M"),
            "days": round(per.end - per.start, 1),
            "opened_by": (f"{trig.planet} enters {trig.detail['to']}" + (" (retrograde)" if trig.detail.get("retro") else ""))
                         if trig else "start of range",
            "dasha": " / ".join(p.lord for p in chain),
            "placements": placements,
            "events_inside": [e.as_dict(tz) for e in per.events],
            "aspects_to_natal": [f"{p} aspects natal {q} ({h}th)" for p, q, h in
                                 aspects.aspects_between({k: v for k, v in tsigns.items() if k != "Moon"},
                                                         natal_signs, s.node_aspects)],
            "transit_conjunctions": [f"{p} with {q}" for p, q in
                                     aspects.conjunctions({k: v for k, v in tsigns.items() if k != "Moon"},
                                                          {k: v for k, v in tsigns.items() if k != "Moon"}, same_set=True)],
            "scores": score.areas(),
            "helping": {a: [r.text for r in score.top(a, 2, +1)] for a in AREAS},
            "hindering": {a: [r.text for r in score.top(a, 2, -1)] for a in AREAS},
        })
    return out


def long_outlook(chart, start: datetime, years: int) -> dict:
    """5- and 10-year view: antardashas, slow-planet sign changes, Sade Sati."""
    s = chart.settings
    tz = chart.birth.place.tz
    end = start + timedelta(days=365.25 * years)
    moon_lon = chart.bodies["Moon"].lon
    antars = dasha.periods_between(moon_lon, chart.birth.utc, start, end, depth=2, year_days=s.year_days)
    rows = []
    for p in antars:
        maha, antar = p.lords
        rows.append({"period": f"{maha}/{antar}", "start": p.start.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d"),
                     "end": p.end.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d"),
                     "antar_lord_natal": {"house": chart.house_of(antar), "owns": houses_owned(chart, antar),
                                          "sign": SIGNS[chart.bodies[antar].sign],
                                          "dignity": dignity(antar, chart.bodies[antar].sign)}})
    jd0, jd1 = core.jd_ut(start), core.jd_ut(end)
    slow = [e.as_dict(tz) for e in transits.scan(jd0, jd1, s, planets=["Jupiter", "Saturn", "Rahu"])
            if e.kind == "ingress"]
    ss = [x for x in transits.sade_sati(chart, years=200, s=s) if x["end_jd"] > jd0 and x["start_jd"] < jd1]
    for x in ss:
        x.pop("start_jd"); x.pop("end_jd")
    return {"from": start.date().isoformat(), "to": end.date().isoformat(),
            "antardashas": rows, "slow_planet_changes": slow, "saturn_phases": ss}


def render_periods_md(rows: list[dict]) -> str:
    """Readable Markdown for transit periods."""
    out = []
    for r in rows:
        out.append(f"## {r['start']} to {r['end']} ({r['days']} days)")
        out.append(f"Opened by: {r['opened_by']}. Running dasha: {r['dasha']}.")
        out.append("")
        out.append("| Planet | Sign | Nakshatra | From Lagna | From Moon | Gochar | Bindus | In sign | Notes |")
        out.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for p in r["placements"]:
            notes = ", ".join(x for x in ["retrograde" if p["retro"] else "", "combust" if p["combust"] else ""] if x)
            out.append(f"| {p['planet']} | {p['sign']} | {p['nakshatra']} | {p['from_lagna']} | {p['from_moon']} | "
                       f"{p['gochar']} | {p['bindus'] if p['bindus'] is not None else '-'} | "
                       f"{p['in_sign_from']} to {p['in_sign_until']} | {notes} |")
        if r["events_inside"]:
            out.append("")
            out.append("Events: " + "; ".join(f"{e['when']} {e['planet']} {e['event'].replace('_', ' ')}"
                                              for e in r["events_inside"]))
        if r["transit_conjunctions"]:
            out.append("Conjunctions: " + "; ".join(r["transit_conjunctions"]))
        out.append("Aspects on natal chart: " + "; ".join(r["aspects_to_natal"]))
        sc = r["scores"]
        out.append("")
        out.append("Scores: " + ", ".join(f"{a} {v}" for a, v in sorted(sc.items(), key=lambda kv: -kv[1])))
        best = max(sc, key=sc.get)
        worst = min(sc, key=sc.get)
        out.append(f"Strongest, {best}: " + ("; ".join(r["helping"][best]) or "no single driver"))
        out.append(f"Weakest, {worst}: " + ("; ".join(r["hindering"][worst]) or "no single driver"))
        out.append("")
    return "\n".join(out)


def aggregate(rows: list[dict], by: str = "month") -> list[dict]:
    """Duration-weighted average of transit-period scores per calendar month or year."""
    from collections import defaultdict
    from datetime import datetime as _dt
    acc: dict[str, dict] = defaultdict(lambda: {"days": 0.0, **{a: 0.0 for a in AREAS}, "changes": []})
    for r in rows:
        a = _dt.strptime(r["start"], "%Y-%m-%d %H:%M")
        b = _dt.strptime(r["end"], "%Y-%m-%d %H:%M")
        t = a
        while t < b:
            if by == "month":
                key = t.strftime("%Y-%m")
                nxt = _dt(t.year + (t.month == 12), t.month % 12 + 1, 1)
            else:
                key = t.strftime("%Y")
                nxt = _dt(t.year + 1, 1, 1)
            end = min(nxt, b)
            d = (end - t).total_seconds() / 86400
            acc[key]["days"] += d
            for ar in AREAS:
                acc[key][ar] += r["scores"][ar] * d
            if t == a and r["opened_by"] != "start of range":
                acc[key]["changes"].append(f"{r['start'][:10]} {r['opened_by']}")
            t = end
    out = []
    for key, v in sorted(acc.items()):
        row = {"period": key, **{ar: round(v[ar] / v["days"], 1) for ar in AREAS}}
        if by == "month":
            row["changes"] = v["changes"]
        else:
            row["slow_changes"] = [c for c in v["changes"] if c.split(" ")[1] in ("Jupiter", "Saturn", "Rahu", "Ketu")]
        out.append(row)
    return out


def hora_detail(chart) -> dict:
    """D2 Hora chart reading aids: which planets fall in the Sun's and the Moon's hora."""
    from . import vargas
    sun_h = [p for p, b in chart.bodies.items() if vargas.d2(b.lon) == 4]
    moon_h = [p for p, b in chart.bodies.items() if vargas.d2(b.lon) == 3]
    return {"sun_hora_leo": sun_h, "moon_hora_cancer": moon_h,
            "lagna_hora": "Sun (Leo)" if vargas.d2(chart.lagna) == 4 else "Moon (Cancer)",
            "source": "BPHS ch. 6-7 (Hora division); reading of planets per hora left to the rule base"}
