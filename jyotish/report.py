"""One shared reading of the birth chart, its periods, charts, doshas and yogas.

Every page that talks about a planet's period or a life area reads from here, so the dasha page,
the question answers and the reports cannot disagree:

- life-area verdicts for a period use the same link test and weights as the question answers'
  "running periods" check (questions._link and questions.dasha_check);
- the birth-chart verdict for an area uses the same promise test as the question answers
  (questions.promise).

Text comes from rules/report.yaml and the cited teaching notes in rules/reading_method.yaml.
No AI: each line is a rule applied to this chart.
"""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from . import aspects, dasha, questions, reading, transits, yogas
from .constants import COMBUSTION_ORB, EXALTATION, SIGN_LORD, SIGNS
from .forecast import dignity

RULES = Path(__file__).resolve().parent.parent / "rules" / "report.yaml"
NATURAL_MALEFICS = ("Saturn", "Mars", "Rahu", "Ketu")
GOOD_HOUSES = (1, 4, 5, 7, 9, 10, 11)
HARD_HOUSES = (6, 8, 12)
ORD = {1: "1st", 2: "2nd", 3: "3rd"}

# Life areas, each tied to one guided-question topic so verdicts match the question answers.
AREAS = [("career", "Career", "briefcase-outline", "career", "growth_and_pay"),
         ("money_job", "Money from job", "cash", "money", "income"),
         ("business", "Business", "chart-timeline", "business", "growth"),
         ("health", "Health", "heart-outline", "wellbeing", "care"),
         ("family", "Family", "home", "family", "harmony"),
         ("relationship", "Relationships", "message-text-outline", "marriage", "married_life"),
         ("property", "Property", "pin", "property", "buying")]


def _d(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d %b %Y")


def _o(n: int) -> str:
    return ORD.get(n if n < 20 else n % 10, f"{n}th") if n not in (11, 12, 13) else f"{n}th"


@lru_cache(maxsize=1)
def rules() -> dict:
    return yaml.safe_load(RULES.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def area_topics() -> dict:
    """One topic per life area, built exactly as the question answers build theirs."""
    L = questions.leaves()
    out = {}
    for key, _title, _icon, cat, sub in AREAS:
        leaf = next(v for v in L.values() if v["cat"] == cat and v["sub"] == sub)
        out[key] = questions.topic_of(leaf)
    return out


def lord_of(chart, house: int) -> str:
    return SIGN_LORD[(chart.lagna_sign + house - 1) % 12]


def owned(chart, planet: str) -> list[int]:
    return [h for h in range(1, 13) if lord_of(chart, h) == planet]


def aspected(chart, planet: str) -> list[int]:
    h = chart.house_of(planet)
    return sorted({(h + k - 2) % 12 + 1 for k in aspects.aspect_houses(planet, chart.settings.node_aspects)})


def combust(chart, planet: str) -> bool:
    if planet not in COMBUSTION_ORB:
        return False
    d = abs((chart.bodies[planet].lon - chart.bodies["Sun"].lon + 180) % 360 - 180)
    return d < COMBUSTION_ORB[planet]


def facts(chart, planet: str) -> dict:
    """Where a planet is and how strong, stated once and reused by every page."""
    b = chart.bodies[planet]
    h = chart.house_of(planet)
    dg = dignity(planet, b.sign) if planet not in ("Rahu", "Ketu") else ""
    with_ = [p for p in chart.bodies if p != planet and chart.bodies[p].sign == b.sign]
    hit_by = [p for p in chart.bodies if p != planet and p in NATURAL_MALEFICS
              and h in aspected(chart, p)]
    retro = b.speed < 0 and planet not in ("Rahu", "Ketu")
    cmb = combust(chart, planet)
    score = 0
    score += 2 if dg == "exalted" else 1 if dg == "own sign" else -2 if dg == "debilitated" else 0
    score += 1 if h in GOOD_HOUSES else -1 if h in HARD_HOUSES else 0
    score -= 1 if cmb else 0
    score -= 1 if (set(with_) | set(hit_by)) & set(NATURAL_MALEFICS) - {planet} else 0
    band = "strong" if score >= 2 else "weak" if score <= -1 else "middling"
    why = []
    if dg:
        why.append(dg)
    why.append(f"in the {_o(h)} house" + (" (a strong house)" if h in GOOD_HOUSES else
                                          " (a hard house)" if h in HARD_HOUSES else ""))
    if cmb:
        why.append("close to the Sun, so its results are muted")
    if retro:
        why.append("retrograde, so it works on old matters and repeats")
    mal = [p for p in set(with_) | set(hit_by) if p in NATURAL_MALEFICS and p != planet]
    if mal:
        why.append("touched by " + ", ".join(sorted(mal)))
    return {"planet": planet, "house": h, "sign": SIGNS[b.sign], "deg": round(b.lon % 30, 2), "dignity": dg,
            "owns": owned(chart, planet), "aspects": aspected(chart, planet), "with": with_, "retro": retro,
            "combust": cmb, "band": band, "score": score, "why": why}


def facts_line(f: dict) -> str:
    own = f" and rules your {', '.join(_o(h) for h in f['owns'])}" if f["owns"] else ""
    asp = ", ".join(_o(h) for h in f["aspects"])
    return (f"{f['planet']} sits in your {_o(f['house'])} house in {f['sign']}{own}. "
            f"It looks at your {asp}. Strength: {f['band']} ({'; '.join(f['why'])}).")


# ------------------------------------------------------------------------- periods

WEIGHTS = {1: (1.0,), 2: (0.5, 1.0), 3: (0.5, 1.0, 0.5)}  # the same weights as questions.dasha_check


def verdict(score: float) -> tuple[str, str]:
    if score >= 0.5:
        return "good", "Supportive"
    if score <= -0.25:
        return "hard", "Needs care"
    if score > 0:
        return "mixed", "Mildly helpful"
    return "mixed", "Steady"


def _area_reason(chart, planet: str, tp: dict) -> str:
    H = tp["main"]
    h = chart.house_of(planet)
    own = owned(chart, planet)
    if H in own:
        return f"{planet} rules your {_o(H)} house, the main house for this"
    if h == H:
        return f"{planet} sits in your {_o(H)} house, the main house for this"
    yes = sorted((set(own) | {h}) & set(tp["yes_houses"]))
    if yes:
        return f"{planet} is tied to your {', '.join(_o(x) for x in yes)}, which help this"
    if planet in tp["karaka"]:
        return f"{planet} is a natural signifier of this"
    no = sorted((set(own) | {h}) & set(tp["no_houses"]))
    if no:
        return f"{planet} is tied to your {', '.join(_o(x) for x in no)}, which pull against this"
    return f"{planet} has no direct tie to this"


def period_reading(chart, lords: list[str]) -> dict:
    """Life-area verdicts for a running chain (major, then sub, then sub-sub).

    Scores use questions._link with the question answers' weights, so a question asked about the
    same area in the same period cannot get the opposite dasha verdict."""
    w = WEIGHTS[len(lords)]
    out = []
    for key, title, icon, _cat, _sub in AREAS:
        tp = area_topics()[key]
        score = sum(wi * questions._link(chart, p, tp) for wi, p in zip(w, lords))
        tone, band = verdict(score)
        reasons = [_area_reason(chart, p, tp) for p in lords]
        out.append({"key": key, "title": title, "icon": icon, "score": round(score, 2), "tone": tone,
                    "band": band, "reasons": reasons})
    f = [facts(chart, p) for p in dict.fromkeys(lords)]  # a planet that runs two levels is described once
    nature = reading.PLANET_NATURE
    last = facts(chart, lords[-1])
    theme = (f"{lords[-1]} ({nature[lords[-1]]}) works through your {_o(last['house'])} house: "
             f"{reading.HOUSE_MEANING[last['house']]}.")
    if len(lords) > 1 and lords[-1] == lords[-2]:
        theme = f"{lords[-1]} runs both levels here, so its own matters come through strongly. " + theme
    elif len(lords) > 1:
        theme = f"The {lords[0]} period sets the theme and {lords[-1]} colours it. " + theme
    teach = None
    pt = {t["planet"]: t for t in reading.reading(chart)["planet_teaching"]}
    t = pt.get(lords[-1])
    if t and "do not cover" not in t["text"]:
        teach = t["text"]
    return {"lords": lords, "facts": f, "theme": theme, "areas": out, "teaching": teach}


def chain_for(chart, lords: list[str]) -> list:
    """The dasha periods (with dates) for a major lord, then a sub lord, then a sub-sub lord."""
    tz = chart.birth.place.tz
    mahas = dasha.mahadashas(chart.bodies["Moon"].lon, chart.birth.utc, chart.settings.year_days)
    p = next(m for m in mahas if m.lord == lords[0])
    chain = [p]
    for lord in lords[1:]:
        p = next(s for s in dasha.subperiods(p) if s.lord == lord)
        chain.append(p)
    del tz
    return chain


# ------------------------------------------------------------------------- lagna report

def lagna_report(chart) -> dict:
    R = rules()
    lag = SIGNS[chart.lagna_sign]
    base = R["lagna"][lag]
    ll = lord_of(chart, 1)
    llf = facts(chart, ll)
    in1 = [p for p in chart.bodies if chart.house_of(p) == 1]
    asp1 = [p for p in chart.bodies if chart.house_of(p) != 1 and 1 in aspected(chart, p)]
    rd = reading.reading(chart)
    nak = rd["nakshatra_teaching"]
    moon = facts(chart, "Moon")
    lag_deg = chart.lagna % 30 if hasattr(chart, "lagna") else None

    personality = [base["personality"], R["lord_in"][llf["house"]]]
    personality += [f"{p} in your 1st: {R['in_first'][p]}" for p in in1]
    personality += [f"{p} looks at your 1st and {R['aspect_on_first'][p]}" for p in asp1]
    if nak.get("lagna") and nak["lagna"].get("text"):
        personality.append(f"Rising degree in {nak['lagna']['nakshatra']}: {nak['lagna']['text']}")
    mind = []
    if nak.get("moon") and nak["moon"].get("text"):
        mind.append(f"Moon in {SIGNS[chart.moon_sign]}, {nak['moon']['nakshatra']}: {nak['moon']['text']}")

    physical = [base["physical"]] + [f"{p} in your 1st colours the look: {R['in_first'][p]}" for p in in1
                                     if p in ("Sun", "Moon", "Mars", "Venus", "Saturn", "Jupiter")]
    health = [base["health"]]
    if llf["band"] == "strong":
        health.append(f"Your lagna lord {ll} is strong, which supports stamina and recovery.")
    elif llf["band"] == "weak":
        health.append(f"Your lagna lord {ll} is weak ({'; '.join(llf['why'])}), so routine and rest matter "
                      f"more for you than for most.")
    health.append("These are general care points from the chart, not a medical reading.")

    def promise_line(key, title):
        s, text = questions.promise(chart, area_topics()[key])
        tone, band = verdict(s)
        return {"title": title, "tone": tone, "band": band, "text": text}

    tenth = lord_of(chart, 10)
    tf = facts(chart, tenth)
    career = [base["career"],
              f"Your 10th house is {SIGNS[(chart.lagna_sign + 9) % 12]}; its lord {tenth} sits in your "
              f"{_o(tf['house'])} ({reading.HOUSE_MEANING[tf['house']]}), so work ties in with that."]
    in10 = [p for p in chart.bodies if chart.house_of(p) == 10]
    if in10:
        career.append("Planets in your 10th: " + ", ".join(in10) + ".")
    d10 = rd.get("d10_career_teaching") or {}
    for item in (d10.get("d10_lagna") or [])[:2]:
        career.append(f"Career chart (D10): {item['text']}")

    seventh = lord_of(chart, 7)
    sf = facts(chart, seventh)
    rel = [base["relationship"],
           f"Your 7th house is {SIGNS[(chart.lagna_sign + 6) % 12]}; its lord {seventh} sits in your "
           f"{_o(sf['house'])}."]
    in7 = [p for p in chart.bodies if chart.house_of(p) == 7]
    for t in rd["planets_in_houses"]:
        if t["house"] == 7 and t["planet"] in in7:
            rel.append(f"{t['planet']} in your 7th (as taught): {t['text']}")

    return {"lagna": lag, "deg": round(lag_deg, 2) if lag_deg is not None else None, "lord": ll,
            "lord_facts": llf,
            "description": (f"Your rising sign (lagna) is {lag}: the sign coming up on the eastern horizon at "
                            f"the moment of birth. It describes your body, nature and the way you meet life, "
                            f"and every house in the chart is counted from it. {base['about']} Its lord {ll} "
                            f"sits in your {_o(llf['house'])} house."),
            "personality": personality, "mind": mind, "physical": physical, "health": health,
            "career": career, "relationship": rel,
            "verdicts": [promise_line("career", "Career"), promise_line("money_job", "Money"),
                         promise_line("relationship", "Marriage and partner"),
                         promise_line("property", "Property"), promise_line("health", "Health")],
            "sources": [R["lagna_src"], R["lord_src"], R["first_src"], R["aspect_src"],
                        "Nakshatra natures and 7th-house notes: teaching videos (rules/reading_method.yaml)",
                        "Verdict lines: the same birth-chart test the question answers use"]}


# ------------------------------------------------------------------------- doshas

def doshas(chart, when: datetime | None = None) -> list[dict]:
    tz = ZoneInfo(chart.birth.place.tz)
    when = when or datetime.now(tz)
    rd = reading.reading(chart, when)
    out = []

    # Manglik, from lagna, Moon and Venus (lagna is the teaching; Moon and Venus are later practice)
    houses = (1, 2, 4, 7, 8, 12)
    mh = chart.house_of("Mars")
    from_moon = (chart.bodies["Mars"].sign - chart.moon_sign) % 12 + 1
    from_venus = (chart.bodies["Mars"].sign - chart.bodies["Venus"].sign) % 12 + 1
    hits = [n for n, x in (("lagna", mh), ("Moon", from_moon), ("Venus", from_venus)) if x in houses]
    m = rd["manglik"]
    cancel = list(m.get("cancellations") or [])
    dg = dignity("Mars", chart.bodies["Mars"].sign)
    if dg in ("own sign", "exalted") and not any("exalted" in c or "own" in c for c in cancel):
        cancel.append(f"Mars is in its {dg}")
    if "Jupiter" in [p for p in chart.bodies if chart.bodies[p].sign == chart.bodies["Mars"].sign] or \
            mh in aspected(chart, "Jupiter"):
        cancel.append("Jupiter is with or looks at Mars")
    present = bool(hits)
    out.append({"name": "Manglik (Kuja dosha)", "present": present,
                "status": ("Manglik, softened" if present and cancel else "Manglik" if present else "Not manglik"),
                "why": (f"Mars is in your {_o(mh)} house from lagna, {_o(from_moon)} from the Moon and "
                        f"{_o(from_venus)} from Venus. Counted houses are 1, 2, 4, 7, 8 and 12."
                        + (f" It falls in one of them from {', '.join(hits)}." if hits else " None of these fall in them.")),
                "cancel": cancel if present else [],
                "note": m.get("classical_note", ""), "source": "Teaching (lagna) and later texts (Moon, Venus)"})

    ks = rd["kaal_sarp_teaching"]
    form = ks.get("form")
    out.append({"name": "Kaal Sarp", "present": bool(form and form != "none"),
                "status": ("Full" if form == "full" else "Partial" if form == "partial" else "Not present"),
                "why": (f"Rahu in your {_o(ks.get('rahu_house', 0) or 0)} house; planets outside the Rahu-Ketu axis: "
                        f"{', '.join(ks.get('outside') or []) or 'none'}." if form and form != "none"
                        else "The seven planets are not all on one side of Rahu and Ketu."),
                "cancel": ([ks["blessing_text"]] if ks.get("blessing") else []),
                "note": (rules()["yogas"]["Kaal-Sarp"]["effect"] if form and form != "none" else ""),
                "source": "Teaching video (rules/reading_method.yaml)"})

    gc = rd["guru_chandal_teaching"]
    out.append({"name": "Guru Chandal", "present": bool(gc.get("formed")),
                "status": "Present" if gc.get("formed") else "Not present",
                "why": gc.get("formed") or "Jupiter and Rahu are not together and do not look at each other.",
                "cancel": [], "note": "", "source": "Teaching video (rules/reading_method.yaml)"})

    sun_nodes = [p for p in ("Rahu", "Ketu") if chart.bodies[p].sign == chart.bodies["Sun"].sign]
    ninth_nodes = [p for p in ("Rahu", "Ketu") if chart.house_of(p) == 9]
    pitra = sun_nodes + [p for p in ninth_nodes if p not in sun_nodes]
    out.append({"name": "Pitra dosha", "present": bool(pitra),
                "status": "Present" if pitra else "Not present",
                "why": ((f"{', '.join(sun_nodes)} with the Sun. " if sun_nodes else "")
                        + (f"{', '.join(ninth_nodes)} in your 9th house." if ninth_nodes else "")
                        if pitra else "Neither Rahu nor Ketu is with the Sun or in the 9th house."),
                "cancel": (["Jupiter looks at the 9th house"] if pitra and 9 in aspected(chart, "Jupiter") else []),
                "note": "A later-texts rule (Sun or the 9th house joined by Rahu or Ketu), not a BPHS verse.",
                "source": "Later texts and common practice"})

    ss = [p for p in transits.sade_sati(chart, int((when.year - chart.birth.utc.year) + 35))
          if "Sade Sati" in p["phase"]]
    today = when.date().isoformat()
    now_ss = next((p for p in ss if p["start"] <= today <= p["end"]), None)
    nxt = next((p for p in ss if p["start"] > today), None)
    runs = [p for p in ss if p["end"] >= today]
    span = (f"{_d(runs[0]['start'])} to {_d(max(x['end'] for x in runs[:3]))}" if runs else "")
    out.append({"name": "Sade Sati", "present": bool(now_ss),
                "status": (now_ss["phase"].replace("Sade Sati ", "Running: ") if now_ss else "Not running now"),
                "why": (f"Saturn is in {now_ss['sign']}, within one sign of your Moon sign "
                        f"{SIGNS[chart.moon_sign]}." if now_ss else
                        f"Next starts {_d(nxt['start'])} ({nxt['phase'].replace('Sade Sati ', '')})." if nxt else ""),
                "cancel": [], "note": (f"This round runs {span}." if now_ss and span else ""),
                "source": "Saturn's 12th, 1st and 2nd from the natal Moon (classical gochara)"})
    return out


# ------------------------------------------------------------------------- divisional charts

def varga_reading(chart, code: str) -> dict:
    from . import vargas
    R = rules()
    meta = R["vargas"].get(code, {"use": "", "house": 1})
    v = vargas.varga_chart(chart, code)
    lag = v["Lagna"]
    house_of = {p: (s - lag) % 12 + 1 for p, s in v.items() if p != "Lagna"}
    lines = []
    ll = SIGN_LORD[lag]
    lines.append(f"This chart rises in {SIGNS[lag]}; its lord {ll} sits in its {_o(house_of[ll])} house "
                 f"({reading.HOUSE_MEANING[house_of[ll]]}).")
    H = meta["house"]
    hl = SIGN_LORD[(lag + H - 1) % 12]
    occ = [p for p, h in house_of.items() if h == H]
    lines.append(f"Its {_o(H)} house, the main one for this chart, is {SIGNS[(lag + H - 1) % 12]}; "
                 f"lord {hl} sits in its {_o(house_of[hl])}"
                 + (f" ({'a hard house' if house_of[hl] in HARD_HOUSES else 'a strong house'})"
                    if house_of[hl] in HARD_HOUSES + GOOD_HOUSES else "")
                 + (f", with {', '.join(occ)} in it." if occ else ", with no planet in it."))
    strong = [p for p, s in v.items() if p not in ("Lagna", "Rahu", "Ketu") and dignity(p, s) in ("exalted", "own sign")]
    weak = [p for p, s in v.items() if p not in ("Lagna", "Rahu", "Ketu") and dignity(p, s) == "debilitated"]
    if strong:
        lines.append("Strong here (own or exalted sign): " + ", ".join(strong) + ". Their matters gain weight.")
    if weak:
        lines.append("Weak here (debilitated): " + ", ".join(weak) + ". Their matters need more effort.")
    if code == "D9":
        vo = [p for p in chart.bodies if p in v and chart.bodies[p].sign == v[p]]
        if vo:
            lines.append("Same sign in D1 and D9 (vargottama, extra steady): " + ", ".join(vo) + ".")
        t = reading.reading(chart).get("d9_marriage_teaching") or {}
        if t.get("general"):
            lines.append("As taught: " + t["general"])
    if code == "D10":
        t = reading.reading(chart).get("d10_career_teaching") or {}
        for item in (t.get("d10_lagna") or [])[:2]:
            lines.append("As taught: " + item["text"])
    if code == "D2":
        sun_half = [p for p, s in v.items() if p not in ("Lagna",) and s == 4]
        moon_half = [p for p, s in v.items() if p not in ("Lagna",) and s == 3]
        lines.append(f"In the Sun's half: {', '.join(sun_half) or 'none'}. In the Moon's half: "
                     f"{', '.join(moon_half) or 'none'}.")
    return {"code": code, "use": meta["use"], "lines": lines, "source": R["vargas_src"]}


def moon_chart_reading(chart) -> dict:
    t = reading.reading(chart).get("moon_chart_teaching") or {}
    lines = []
    if t.get("self_view"):
        lines.append(f"Moon sign {t['self_view']['sign']}: {t['self_view']['text']}")
    return {"use": t.get("general", ""), "lines": lines}


# ------------------------------------------------------------------------- yogas

def _key_for(name: str) -> str:
    n = name.split(" (")[0].replace(" yoga", "").replace("Yogakaraka planet", "Yogakaraka")
    n = n.replace("Raja", "Raja").replace("Parivartana", "Parivartana").strip()
    return {"Raja yoga": "Raja", "Dhana yoga": "Dhana"}.get(n, n)


def _activation(chart, planets: list[str], when: datetime) -> list[str]:
    tz = ZoneInfo(chart.birth.place.tz)
    mahas = dasha.mahadashas(chart.bodies["Moon"].lon, chart.birth.utc, chart.settings.year_days)
    out = []
    horizon = when.replace(year=when.year + 25)
    for m in mahas:
        if m.end < when or m.start > horizon:
            continue
        if m.lord in planets:
            out.append(f"{m.lord} major period: {m.start.astimezone(tz):%b %Y} to {m.end.astimezone(tz):%b %Y}")
        for s in dasha.subperiods(m):
            if s.end < when or s.start > horizon or m.lord in planets:
                continue
            if s.lord in planets:
                out.append(f"{s.lord} sub-period in {m.lord}: {s.start.astimezone(tz):%b %Y} to "
                           f"{s.end.astimezone(tz):%b %Y}")
    age_now = (when.date() - chart.birth.utc.date()).days / 365.25
    mat = rules()["maturity"]
    ages = [f"{p} matures at about {mat[p]}" + (" (already passed)" if mat[p] < age_now else "")
            for p in planets if p in mat]
    return out[:6] + ([("; ".join(ages)) + "."] if ages else [])


TEACH_NAME = {"Budha-Aditya": "Budhaditya", "Gajakesari": "Gajakesari", "Ruchaka": "Ruchaka", "Bhadra": "Bhadra",
              "Hamsa": "Hamsa", "Malavya": "Malavya", "Sasa": "Shasha", "Parivartana": "Parivartan",
              "Dhana": "Dhana"}
WORK_FIELD = {6: "a job or service work", 7: "once the spouse or a business partner arrives",
              10: "after you have learnt your profession", 12: "work abroad or with foreign links"}


def _teaching_for(raj: dict, key: str, planets: list[str]) -> tuple[dict | None, str | None]:
    """The teaching's own reading of a classical yoga: its entry if it counts it, or its reason if not."""
    name = TEACH_NAME.get(key)
    if not name:
        return None, None
    for f in raj.get("found", []):
        if f["name"] == name and set(f["planets"]) & set(planets):
            return f, None
    for n in raj.get("near", []):
        if n.startswith(name):
            return None, n
    return None, None


def _work_line(planets: list[str], house: int) -> str:
    extra = f", which for the {_o(house)} house means {WORK_FIELD[house]}" if house in WORK_FIELD else ""
    return (f"As taught, it gives most when you work in the field of {' and '.join(planets)} and of your "
            f"{_o(house)} house ({reading.HOUSE_MEANING[house]}){extra}.")


def yoga_report(chart, when: datetime | None = None) -> list[dict]:
    tz = ZoneInfo(chart.birth.place.tz)
    when = when or datetime.now(tz)
    R = rules()["yogas"]
    rd = reading.reading(chart, when)
    raj = rd.get("raj_yoga_teaching") or {}
    out = []
    seen_teach = set()
    for y in yogas.find(chart):
        key = _key_for(y["yoga"])
        meta = R.get(key, {"areas": [], "good": True, "effect": ""})
        teach, not_counted = _teaching_for(raj, key, y["planets"])
        if teach:
            seen_teach.add((teach["name"], tuple(teach["planets"])))
        fs = [facts(chart, p) for p in y["planets"]]
        weak = [f["planet"] for f in fs if f["band"] == "weak"]
        strong = [f["planet"] for f in fs if f["band"] == "strong"]
        cancelled = "(cancelled)" in y["yoga"]
        spoil = sorted({p for f in fs for p in NATURAL_MALEFICS
                        if p not in y["planets"] and (p in f["with"] or f["house"] in aspected(chart, p))})
        if cancelled:
            strength = "Cancelled"
        elif weak and not strong:
            strength = "Weak"
        elif strong and not weak and not spoil:
            strength = "Strong"
        else:
            strength = "Medium"
        if teach and teach.get("spoiled_by"):
            spoil = sorted(set(teach["spoiled_by"]))
            if strength == "Strong":
                strength = "Medium"
        if not_counted and strength in ("Strong", "Medium"):
            strength = "Weak"
        notes = [f"{f['planet']}: {f['band']} ({'; '.join(f['why'])})" for f in fs]
        if spoil and not cancelled:
            notes.append("Weakened by " + ", ".join(spoil) + " touching the planets that form it "
                         "(as taught, this leaves roughly 40 to 60 percent of the result).")
        if not_counted:
            notes.append("As taught: " + not_counted)
        effect = meta["effect"]
        if teach:
            effect = (effect + " As taught: " + teach["text"]).strip()
        strengthen = _remedy(rd, key)
        if teach or key in ("Raja", "Dhana", "Yogakaraka"):
            strengthen = [_work_line(y["planets"], chart.house_of(y["planets"][0]))] + \
                (["As taught, it switches on in the major, sub or sub-sub period of a planet that forms it."]
                 if teach else strengthen)
        out.append({"name": y["yoga"], "good": meta["good"] and not cancelled, "formed_by": y["why"],
                    "planets": y["planets"], "strength": strength, "notes": notes, "effect": effect,
                    "areas": meta["areas"], "activation": _activation(chart, y["planets"], when),
                    "strengthen": strengthen,
                    "source": y["source"] + ("; teaching video V22" if teach or not_counted else "")})

    # yogas only the teaching names (Karmadhipati, Gajakesari in its "together" form)
    for t in raj.get("found", []):
        if (t["name"], tuple(t["planets"])) in seen_teach or t["name"] in ("Parivartan",):
            continue
        if any(o["name"].startswith(t["name"]) or TEACH_NAME.get(o["name"].split(" (")[0]) == t["name"]
               for o in out):
            continue
        fs = [facts(chart, p) for p in t["planets"]]
        out.append({"name": f"{t['name']} (as taught)", "good": True,
                    "formed_by": t.get("note") or ", ".join(t["planets"]), "planets": t["planets"],
                    "strength": "Medium" if t.get("spoiled_by") else "Strong",
                    "notes": [f"{f['planet']}: {f['band']} ({'; '.join(f['why'])})" for f in fs]
                    + (["Weakened by " + ", ".join(t["spoiled_by"])] if t.get("spoiled_by") else []),
                    "effect": t["text"], "areas": ["career", "money_job"],
                    "activation": _activation(chart, t["planets"], when),
                    "strengthen": [_work_line(t["planets"], t["house"])], "source": "Teaching video V22"})

    for b in (rd.get("bad_yoga_teaching") or {}).get("found", []):
        out.append({"name": f"{b['name']} (difficult)", "good": False, "formed_by": b["how"],
                    "planets": b["planets"], "strength": "Present", "notes": [],
                    "effect": R.get(b["name"], {}).get("effect", "") or b["text"].split(". Remedy")[0],
                    "areas": R.get(b["name"], {}).get("areas", []),
                    "activation": _activation(chart, b["planets"], when),
                    "strengthen": ["Remedy as taught: " + b["text"].split("Remedy", 1)[1].lstrip(" :")]
                    if "Remedy" in b["text"] else ["No remedy is cited for this one."],
                    "source": "Teaching video (rules/reading_method.yaml)"})
    def _drop_classical(prefix: str, planets: list[str] | None = None) -> str:
        """Remove the classical entry the teaching entry replaces; return its source so it stays cited."""
        for i, o in enumerate(out):
            if o["name"].startswith(prefix) and (planets is None or o["planets"][:1] == planets[:1]):
                return "; " + out.pop(i)["source"]
        return ""

    gc = rd.get("guru_chandal_teaching") or {}
    if gc.get("formed"):
        txt = gc.get("text", "")
        remedies = txt.split("Remedies:", 1)[1].strip(" .") if "Remedies:" in txt else ""
        notes = [f"In this house, as taught: {gc['house_text']}"] if gc.get("house_text") else []
        notes += [f"As taught, Jupiter's help reaches you through your {rel}: {pl} {why}."
                  for pl, rel, why in gc.get("links", [])][:2]
        out.append({"name": "Guru Chandal (difficult)", "good": False, "formed_by": gc["formed"],
                    "planets": ["Jupiter", "Rahu"], "strength": "Present", "notes": notes,
                    "effect": R["Guru-Chandal"]["effect"], "areas": R["Guru-Chandal"]["areas"],
                    "activation": ["As taught, it is strongest in Jupiter or Rahu periods, most of all a Rahu "
                                   "sub-period inside the Jupiter major period."]
                    + _activation(chart, ["Jupiter", "Rahu"], when),
                    "strengthen": [f"Remedies as taught: {remedies}."] if remedies
                    else ["No separate remedy is cited in the notes read so far."],
                    "source": "Teaching video V24" + _drop_classical("Guru-Chandala")})
    for v in rd.get("vipreet_teaching") or []:
        lord = v.get("lord")
        if not lord:
            continue
        strong_ll = v.get("lagna_lord_strong")
        notes = [f"{lord} rules your {_o(v['of_house'])} house and sits in your {_o(v['in_house'])}."]
        if strong_ll:
            notes.append(f"Your lagna lord {v['lagna_lord']} is strong, which, as taught, it needs in order to deliver.")
        else:
            notes.append(f"Your lagna lord {v['lagna_lord']} is not strong, and as taught the yoga delivers "
                         "only when it is, so expect the hard part more than the rise.")
        if v.get("intensified_by"):
            notes.append("Made more extreme, both the trouble and the rise, by " + ", ".join(v["intensified_by"]) + ".")
        if v.get("softened_by") or v.get("jupiter_aspect"):
            notes.append("Softened by " + ", ".join(v.get("softened_by") or ["Jupiter's aspect"]) + ".")
        out.append({"name": f"Vipareeta Raja ({v.get('type', '')})".replace(" ()", ""), "good": True,
                    "formed_by": f"lord of the {_o(v['of_house'])} house in the {_o(v['in_house'])} house",
                    "planets": [lord], "strength": "Medium" if strong_ll else "Weak", "notes": notes,
                    "effect": v.get("text") or R["Vipareeta"]["effect"], "areas": R["Vipareeta"]["areas"],
                    "activation": ["As taught, it switches on in a hard stretch in the major, sub or sub-sub period "
                                   f"of {lord}: the trouble comes first, then a sudden rise."]
                    + _activation(chart, [lord], when),
                    "strengthen": ["As taught, Jupiter or Venus joining it, or Jupiter's aspect, softens both the "
                                   "trouble and the rise; a strong lagna lord is what lets it deliver."],
                    "source": "Teaching video V21" + _drop_classical("Viparita Raja", [lord])})
    for n in rd.get("neech_bhang_teaching") or []:
        if n.get("cancelled"):
            out.append({"name": f"Neecha-bhanga ({n['planet']})", "good": True,
                        "formed_by": f"{n['planet']} is debilitated in {n['sign']}, but " + "; ".join(n["met"]),
                        "planets": [n["planet"]], "strength": "Medium",
                        "notes": [x for x in [n.get("debilitated_text")] if x],
                        "effect": n.get("text") or R["Neecha-bhanga"]["effect"],
                        "areas": R["Neecha-bhanga"]["areas"],
                        "activation": [f"As taught, {n['planet']} then acts like an exalted planet; it shows in "
                                       f"{n['planet']}'s own periods."] + _activation(chart, [n["planet"]], when),
                        "strengthen": ["No remedy is taught for this one; the cancellation itself does the work."],
                        "source": "Teaching video V37" + _drop_classical("Neecha Bhanga", [n["planet"]])})
        else:
            for o in out:
                if o["name"] == "Neecha Bhanga" and o["planets"][:1] == [n["planet"]]:
                    o["notes"].append("The teaching's three checks do not cancel it, so read it as partly working.")
    out.sort(key=lambda r: (not r["good"], r["strength"] == "Cancelled", r["name"]))
    return out


def _remedy(rd: dict, key: str) -> list[str]:
    if key in ("Raja", "Dhana", "Yogakaraka") and (rd.get("raj_yoga_teaching") or {}).get("text"):
        return ["As taught for raj yogas: it switches on in the periods of the planets that form it, and gives "
                "most when you work in the field of those planets. Mars, Saturn, Rahu or Ketu touching it "
                "leaves about half."]
    return ["No method to strengthen it is cited in the notes; its own periods are when it shows."]
