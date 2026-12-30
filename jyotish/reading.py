"""House-by-house natal reading.

Method (rules/reading_method.yaml): for each house take its sign, the sign's ruler,
the house the ruler sits in and the ruler's degree state; list the planets in the house.
Degree state is shown two ways: the teaching version (TM_DEGREE_STRENGTH) and the
classical Baladi avastha (BPHS ch. 45), which reverses the order in even signs.
The text only joins house and planet meanings; it predicts no events.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml  # noqa: F401

from . import rulefile
from .constants import SIGN_LORD, SIGNS
from .forecast import dignity

RULES = Path(__file__).resolve().parent.parent / "rules" / "reading_method.yaml"

# Our own short wording of the classical house and planet significations (BPHS ch. 3, 11).
HOUSE_MEANING = {
    1: "self, body, personality and outlook", 2: "money, speech, family and values",
    3: "effort, courage, siblings and short trips", 4: "home, mother, comfort and property",
    5: "intellect, children, studies and plans", 6: "work routine, debts, rivals and health problems",
    7: "partner, marriage, clients and agreements", 8: "sudden change, hidden matters and longevity",
    9: "luck, teachers, father and higher learning", 10: "career, status and public work",
    11: "gains, income, friends and networks", 12: "expenses, rest, foreign places and letting go",
}
PLANET_NATURE = {
    "Sun": "authority, the father, confidence", "Moon": "mind, emotions, liquids, ups and downs",
    "Mars": "energy, courage, land, quarrels", "Mercury": "speech, trade, numbers, learning",
    "Jupiter": "wisdom, teachers, children, growth", "Venus": "comfort, partner, arts, vehicles",
    "Saturn": "discipline, delay, hard work, service", "Rahu": "ambition, the unusual, foreign things",
    "Ketu": "detachment, research, the spiritual",
}
BALADI = ["Bala (infant)", "Kumara (youth)", "Yuva (adult)", "Vriddha (old)", "Mrita (dead)"]
BALADI_SHARE = [0.25, 0.5, 1.0, 0.1, 0.0]


@lru_cache
def method() -> dict:
    return rulefile.load(RULES)


def degree_state(sign: int, deg: float) -> dict:
    rule = next(r for r in method()["rules"] if r["id"] == "TM_DEGREE_STRENGTH")
    lo, hi, share, name = next(b for b in rule["bands"] if b[0] <= deg < b[1] or (deg >= 30 and b[1] == 30))
    edge = rule["edge_low"][0] <= deg < rule["edge_low"][1] or deg >= rule["edge_high"][0]
    step = min(int(deg // 6), 4)
    idx = step if sign % 2 == 0 else 4 - step      # sign 0 = Aries (odd sign)
    return {"teaching": f"{name}, {int(share * 100)}%" + (" (near sign edge: very weak)" if edge else ""),
            "teaching_share": 0.05 if edge else share,
            "classical": f"{BALADI[idx]}, {int(BALADI_SHARE[idx] * 100)}%",
            "classical_share": BALADI_SHARE[idx]}


PLANET_HOUSE_RULES = {"Jupiter": "TM_JUPITER_HOUSES", "Rahu": "TM_RAHU_HOUSES", "Ketu": "TM_KETU_HOUSES",
                      "Saturn": "TM_SATURN_HOUSES", "Sun": "TM_SUN_HOUSES",
                      "Mars": "TM_MARS_HOUSES", "Moon": "TM_MOON_HOUSES", "Venus": "TM_VENUS_HOUSES",
                      "Mercury": "TM_MERCURY_HOUSES"}
REMEDY_RULES = {"Moon": "TM_MOON_REMEDIES", "Venus": "TM_VENUS_REMEDIES", "Jupiter": "TM_JUPITER_REMEDIES", "Rahu": "TM_RAHU_REMEDIES", "Ketu": "TM_KETU_REMEDIES", "Saturn": "TM_SATURN_REMEDY"}
ASPECTS = {"Saturn": (3, 7, 10), "Jupiter": (5, 7, 9), "Mars": (4, 7, 8), "Rahu": (5, 7, 9), "Ketu": (5, 7, 9)}


def _rule(rid: str) -> dict:
    return next(r for r in method()["rules"] if r["id"] == rid)


def aspected_houses(planet: str, house: int) -> list[int]:
    """Houses a planet aspects, counting its own house as 1 (TM_DRISHTI)."""
    return [(house + n - 2) % 12 + 1 for n in ASPECTS.get(planet, (7,))]


def saturn_sign_class(sign: int) -> str:
    """Teaching sign class for Saturn (TM_SATURN_SIGN_CLASS); sign 0 = Aries."""
    r = _rule("TM_SATURN_SIGN_CLASS")
    n = sign + 1
    return "good" if n in r["good_signs"] else "hard" if n in r["bad_signs"] else "neutral"


def planet_teaching(chart, planet: str) -> dict | None:
    """Teaching reading for a planet by house, with its rule id, if a video covers it."""
    rid = PLANET_HOUSE_RULES.get(planet)
    if not rid:
        return None
    h = chart.house_of(planet)
    text = _rule(rid)["houses"].get(h, f"The videos read so far do not cover {planet} in house {h} on its own.")
    out = {"planet": planet, "house": h, "rule": rid, "text": text,
           "aspects": aspected_houses(planet, h), "classical_note": _rule(rid)["classical"]}
    if planet == "Jupiter" and chart.bodies["Jupiter"].retro:
        prev = (h - 2) % 12 + 1
        out["retro_note"] = (f"Retrograde: the teaching also reads it as if in house {prev} (TM_JUPITER_RETRO): "
                             + _rule(rid)["houses"].get(prev, "not covered."))
    if planet == "Saturn":
        out["sign_class"] = saturn_sign_class(chart.bodies["Saturn"].sign)
    if planet == "Sun":
        out["troubled_by"] = sun_troubled_by(chart)
    if planet == "Mercury" and h == 9:
        jh = chart.house_of("Jupiter")
        asp = h in aspected_houses("Jupiter", jh) or jh == h
        out["checks"] = (f"Jupiter {'does' if asp else 'does not'} aspect Mercury"
                         + ("; Jupiter is retrograde" if chart.bodies["Jupiter"].retro else "")
                         + ", which the teaching uses to judge how much the luck problem eases (combustion is not checked here).")
    if planet == "Venus" and h == 7:
        out["checks"] = venus_7th_checks(chart)
    if planet in COMBO_RULES:
        combos = _rule(COMBO_RULES[planet])["with"]
        out["with"] = {p: combos[p] for p in combos if p in chart.bodies and chart.house_of(p) == h}
    if planet in REMEDY_RULES:
        out["remedy_rule"] = REMEDY_RULES[planet]
    return out


COMBO_RULES = {"Moon": "TM_MOON_COMBOS", "Venus": "TM_VENUS_COMBOS"}
MANGLIK_HOUSES = (1, 4, 7, 8, 12)


def manglik(chart) -> dict:
    """TM_MANGLIK, from lagna only. Partner's chart is not checked."""
    mh = chart.house_of("Mars")
    is_m = mh in MANGLIK_HOUSES
    cancels = []
    jh = chart.house_of("Jupiter")
    if 7 in aspected_houses("Jupiter", jh) or jh == 7:
        cancels.append("Jupiter aspects or sits in the 7th house")
    if jh == mh:
        cancels.append("Jupiter sits with Mars")
    msign = chart.bodies["Mars"].sign
    if msign in (0, 7):
        cancels.append("Mars is in its own sign")
    if msign == 9:
        cancels.append("Mars is exalted")
    return {"rule": "TM_MANGLIK", "mars_house": mh, "manglik": is_m,
            "cancellations": cancels if is_m else [],
            "text": (f"Mars in house {mh}: " + ("manglik by the teaching" + (
                f", but weakened because {'; '.join(cancels)}." if cancels else ", with no cancellation in this chart; the partner's chart can still cancel it.")
                if is_m else "not manglik by the teaching (lagna count).")),
            "classical_note": _rule("TM_MANGLIK")["classical"]}


def venus_7th_checks(chart) -> str:
    """Conditions TM_VENUS_HOUSES names for Venus in house 7."""
    from .vargas import d9
    vd9 = (d9(chart.bodies["Venus"].lon) - d9(chart.lagna)) % 12 + 1
    jh = chart.house_of("Jupiter")
    jup = 7 in aspected_houses("Jupiter", jh) or jh == 7
    own = chart.bodies["Venus"].sign in (8, 11)
    risk = vd9 in (1, 7)
    return (f"Venus is in house {vd9} of the navamsa" + (", which the teaching reads as a quarrel or divorce risk" if risk else ", so the navamsa condition is not met")
            + f"; Jupiter {'does' if jup else 'does not'} aspect the 7th"
            + (" and Venus is in Sagittarius or Pisces" if own else "") + ".")


def sun_troubled_by(chart) -> list[str]:
    """TM_SUN_ENEMY_CHECK: Rahu or Saturn with the Sun, one house either side, or opposite."""
    sh = chart.house_of("Sun")
    near = {sh, sh % 12 + 1, (sh - 2) % 12 + 1, (sh + 5) % 12 + 1}
    return [p for p in ("Rahu", "Saturn") if chart.house_of(p) in near]


def houses(chart) -> list[dict]:
    out = []
    for h in range(1, 13):
        sign = (chart.lagna_sign + h - 1) % 12
        lord = SIGN_LORD[sign]
        lb = chart.bodies[lord]
        lh = chart.house_of(lord)
        occ = [p for p in chart.bodies if chart.house_of(p) == h]
        row = {
            "house": h, "about": HOUSE_MEANING[h], "sign": SIGNS[sign], "lord": lord,
            "lord_in_house": lh, "lord_in_house_about": HOUSE_MEANING[lh], "lord_sign": SIGNS[lb.sign],
            "lord_dignity": dignity(lord, lb.sign) or "neutral", "lord_degree": round(lb.deg, 2),
            "lord_strength": degree_state(lb.sign, lb.deg),
            "occupants": [{"planet": p, "nature": PLANET_NATURE[p], "degree": round(chart.bodies[p].deg, 2),
                           "strength": degree_state(chart.bodies[p].sign, chart.bodies[p].deg)} for p in occ],
        }
        row["text"] = _text(row)
        out.append(row)
    return out


def _text(r: dict) -> str:
    s = (f"House {r['house']} ({r['about']}) has {r['sign']}. Its ruler {r['lord']} sits in house "
         f"{r['lord_in_house']} ({r['lord_in_house_about']}), in {r['lord_sign']}"
         + (f", {r['lord_dignity']}" if r["lord_dignity"] != "neutral" else "")
         + f", at {r['lord_degree']:.0f}°: teaching view {r['lord_strength']['teaching']}, "
           f"classical view {r['lord_strength']['classical']}. ")
    s += (f"So house {r['house']} matters run through house {r['lord_in_house']} matters, in the manner of "
          f"{r['lord']} ({PLANET_NATURE[r['lord']]}).") if r["lord_in_house"] != r["house"] else \
         f"Its ruler sits in this same house."
    if r["occupants"]:
        s += " Planets here: " + "; ".join(f"{o['planet']} ({o['nature']}, {o['degree']:.0f}°, "
                                            f"{o['strength']['teaching'].split(',')[0]})" for o in r["occupants"]) + "."
    return s


LORD_HOUSE_RULES = {7: "TM_LORD7_HOUSES", 8: "TM_LORD8_HOUSES", 9: "TM_LORD9_HOUSES", 12: "TM_LORD12_HOUSES"}
NODE_CO_LORD = {10: "Rahu", 7: "Ketu"}  # Aquarius, Scorpio (TM_LORD_IN_HOUSE_METHOD)


def lord_teaching(chart) -> list[dict]:
    """House-lord readings from the videos: lord of house N, the house it sits in, the taught text."""
    out = []
    for h, rid in LORD_HOUSE_RULES.items():
        r = _rule(rid)
        sign = (chart.lagna_sign + h - 1) % 12
        lords = [SIGN_LORD[sign]] + ([NODE_CO_LORD[sign]] if sign in NODE_CO_LORD else [])
        for i, lord in enumerate(lords):
            lh = chart.house_of(lord)
            out.append({"house": h, "rule": rid, "lord": lord, "co_lord": i > 0, "lord_in_house": lh,
                        "text": r["houses"][lh], "classical_note": r["classical"],
                        "hemmed_by": hemmed_by_malefics(chart, lh, exclude=lord)})
    return out


KARTARI_MALEFICS = ("Saturn", "Mars", "Rahu", "Ketu")   # the list V17 uses for papa kartari


def hemmed_by_malefics(chart, house: int, exclude: str = "") -> dict | None:
    """Papa kartari on a house: malefics in both the house before and the house after it."""
    before, after = (house - 2) % 12 + 1, house % 12 + 1
    def at(x): return [p for p in KARTARI_MALEFICS if p != exclude and p in chart.bodies and chart.house_of(p) == x]
    b, a = at(before), at(after)
    return {"before": (before, b), "after": (after, a)} if b and a else None


HOUSE_OCCUPANT_RULES = {7: "TM_PLANETS_IN_7", 12: "TM_PLANETS_IN_12"}


def planets_in_houses(chart) -> list[dict]:
    out = []
    for h, rid in HOUSE_OCCUPANT_RULES.items():
        r = _rule(rid)
        out += [{"house": h, "rule": rid, "planet": p, "text": r["planets"][p], "classical_note": r["classical"]}
                for p in r["planets"] if p in chart.bodies and chart.house_of(p) == h]
    return out


def planets_in_12(chart) -> list[dict]:
    return [t for t in planets_in_houses(chart) if t["house"] == 12]


def _houses_aspected(planet: str, house: int) -> list[int]:
    from .aspects import aspect_houses
    return sorted((house + n - 2) % 12 + 1 for n in aspect_houses(planet))


RETRO_PLANETS = ("Mercury", "Venus", "Mars", "Jupiter", "Saturn")


def retro_teaching(chart) -> list[dict]:
    """Retrograde planets read by TM_RETROGRADE: house behind, direct supporters, retrograde clashes."""
    r = _rule("TM_RETROGRADE")
    retro = [p for p in RETRO_PLANETS if chart.bodies[p].retro]
    out = []
    for p in retro:
        h = chart.house_of(p)
        touching = [q for q in chart.bodies if q != p and q not in ("Rahu", "Ketu") and
                    (chart.house_of(q) == h or h in aspected_houses(q, chart.house_of(q)))]
        support = [q for q in touching if not chart.bodies[q].retro]
        clash = [q for q in touching if chart.bodies[q].retro and q in RETRO_PLANETS]
        prev = (h - 2) % 12 + 1
        rid = PLANET_HOUSE_RULES.get(p)
        prev_text = _rule(rid)["houses"].get(prev) if rid else None
        out.append({"rule": "TM_RETROGRADE", "planet": p, "house": h, "also_house": prev, "also_text": prev_text,
                    "supported_by": support, "clashes_with": clash, "text": r["planets"][p],
                    "classical_note": r["classical"]})
    return out


def combust_teaching(chart) -> list[dict]:
    """Natal combust planets read by TM_COMBUST: what goes unrecognised, incl. the houses each one rules."""
    from .constants import COMBUSTION_ORB, COMBUSTION_ORB_RETRO
    r = _rule("TM_COMBUST")
    sun = chart.bodies["Sun"].lon
    out = []
    for p in ("Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn"):
        b = chart.bodies[p]
        orb = COMBUSTION_ORB_RETRO.get(p, COMBUSTION_ORB[p]) if b.retro else COMBUSTION_ORB[p]
        gap = abs((b.lon - sun + 180) % 360 - 180)
        if gap > orb:
            continue
        rules = [h for h in range(1, 13) if SIGN_LORD[(chart.lagna_sign + h - 1) % 12] == p]
        out.append({"rule": "TM_COMBUST", "planet": p, "gap_deg": round(gap, 1), "orb_deg": orb,
                    "rules_houses": rules, "houses_about": [HOUSE_MEANING[h] for h in rules],
                    "text": r["planets"][p], "teacher_only": p == "Moon", "classical_note": r["classical"]})
    return out


DUSTHANA = (6, 8, 12)
VIPREET_MALEFICS = ("Saturn", "Mars", "Rahu", "Ketu", "Sun")


def _touching(chart, p: str) -> list[str]:
    """Planets conjunct with p or aspecting p's house."""
    h = chart.house_of(p)
    return [q for q in chart.bodies if q != p and
            (chart.house_of(q) == h or h in aspected_houses(q, chart.house_of(q)))]


def vipreet_teaching(chart) -> list[dict]:
    """Vipreet raj yogas read by TM_VIPREET, with intensifiers, softeners and the lagna-lord check."""
    r = _rule("TM_VIPREET")
    lagna_lord = SIGN_LORD[chart.lagna_sign]
    ll_h = chart.house_of(lagna_lord)
    ll_dig = dignity(lagna_lord, chart.bodies[lagna_lord].sign)
    ll_strong = ll_dig in ("exalted", "own sign") or ll_h in (1, 4, 5, 7, 9, 10)
    out = []
    for h in DUSTHANA:
        lord = SIGN_LORD[(chart.lagna_sign + h - 1) % 12]
        lh = chart.house_of(lord)
        if lh not in DUSTHANA or lh == h:
            continue
        if any(SIGN_LORD[(chart.lagna_sign + x - 1) % 12] == lord for x in DUSTHANA if x == lh):
            continue   # lord sits in another dusthana it also rules: teacher does not count it
        touch = _touching(chart, lord)
        jup_asp = "Jupiter" in touch and chart.house_of("Jupiter") != lh
        out.append({"rule": "TM_VIPREET", "type": r["types"][h].split(":")[0], "lord": lord, "of_house": h,
                    "in_house": lh, "text": r["types"][h],
                    "intensified_by": [q for q in touch if q in VIPREET_MALEFICS],
                    "softened_by": [q for q in touch if q == "Venus" and chart.house_of(q) == lh]
                                   + (["Jupiter"] if "Jupiter" in touch else []),
                    "debilitated": dignity(lord, chart.bodies[lord].sign) == "debilitated",
                    "lagna_lord": lagna_lord, "lagna_lord_strong": ll_strong, "jupiter_aspect": jup_asp,
                    "classical_note": r["classical"]})
    return out


MAHAPURUSH_SIGNS = {"Mars": (0, 7, 9), "Mercury": (2, 5), "Venus": (1, 6, 11), "Saturn": (6, 9, 10), "Jupiter": (3, 8, 11)}
KENDRA = (1, 4, 7, 10)


def _gap(chart, a: str, b: str) -> float:
    d = abs(chart.bodies[a].lon - chart.bodies[b].lon) % 360
    return round(float(min(d, 360 - d)), 1)


def _lord(chart, h: int) -> str:
    return SIGN_LORD[(chart.lagna_sign + h - 1) % 12]


def _raj_spoilers(chart, planets: list[str], orb: float, malefics: list[str]) -> list[str]:
    """Teaching check: a malefic within the orb of a forming planet, or aspecting its house."""
    out = []
    for m in malefics:
        if m in planets or m not in chart.bodies:
            continue
        mh = chart.house_of(m)
        for p in planets:
            h = chart.house_of(p)
            if (mh == h and _gap(chart, m, p) < orb) or h in aspected_houses(m, mh):
                out.append(m)
                break
    return out


def raj_yoga_teaching(chart, when=None) -> dict:
    """Raj yogas read by TM_RAJ_YOGA: formed or not, orb, spoilers, whether a forming planet's dasha runs now."""
    from datetime import datetime, timezone
    from .forecast import dasha_chain
    r = _rule("TM_RAJ_YOGA")
    orb, mal = r["orb_deg"], r["malefics"]
    when = when or datetime.now(timezone.utc)
    running = [per.lord for per in dasha_chain(chart, when, depth=2)]
    found, near = [], []

    def add(name, planets, text, note=""):
        planets = list(dict.fromkeys(planets))
        h = chart.house_of(planets[0])
        found.append({"name": name, "planets": planets, "house": h, "house_about": HOUSE_MEANING[h], "text": text,
                      "spoiled_by": _raj_spoilers(chart, planets, orb, mal),
                      "running_now": [p for p in planets if p in running], "note": note,
                      "hemmed": {p: hm for p in planets if (hm := _hemmed_any(chart, p))}})

    def pair(name, a, b, text):
        if a == b:
            add(name, [a], text, f"{a} rules both houses, which the teaching counts.")
            return
        if chart.house_of(a) == chart.house_of(b):
            g = _gap(chart, a, b)
            if g < orb:
                add(name, [a, b], text, f"{g} degrees apart.")
            else:
                near.append(f"{name}: {a} and {b} share house {chart.house_of(a)} but are {g} degrees apart, "
                            f"wider than {orb}, so the teaching does not count it.")

    y = r["yogas"]
    pair("Budhaditya", "Sun", "Mercury", y["Budhaditya"])
    pair("Gajakesari", "Jupiter", "Moon", y["Gajakesari"])
    jm = (chart.house_of("Moon") - chart.house_of("Jupiter")) % 12 + 1
    if chart.house_of("Moon") != chart.house_of("Jupiter") and jm in (4, 7, 10):
        near.append(f"Gajakesari, book form: the Moon is in house {jm} from Jupiter, which some books (and the classical "
                    "rule) count; the teacher's simple form needs them together, so it is shown here, not above.")
    pair("Dhana", _lord(chart, 2), _lord(chart, 11), y["Dhana"])
    pair("Karmadhipati", _lord(chart, 9), _lord(chart, 10), y["Karmadhipati"])
    seen = set()
    for a in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        b = SIGN_LORD[chart.bodies[a].sign]
        if b != a and SIGN_LORD[chart.bodies[b].sign] == a and frozenset((a, b)) not in seen:
            seen.add(frozenset((a, b)))
            add("Parivartan", [a, b], y["Parivartan"],
                f"{a} in house {chart.house_of(a)} and {b} in house {chart.house_of(b)} swap signs.")
    for p, txt in r["mahapurush"].items():
        h = chart.house_of(p)
        if h not in KENDRA:
            continue
        if chart.bodies[p].sign in MAHAPURUSH_SIGNS[p]:
            add(txt.split(":")[0], [p], txt, "")
        elif not any(q != p and chart.house_of(q) == h for q in chart.bodies):
            near.append(f"{txt.split(':')[0]}, teacher's wider view: {p} sits alone in house {h} but not in its own "
                        f"or exaltation sign. {r['loose_view']} Classical texts do not count it.")
    return {"rule": "TM_RAJ_YOGA", "text": r["text"], "found": found, "near": near, "running": running,
            "classical_note": r["classical"]}


BENEFICS = ("Moon", "Jupiter", "Venus", "Mercury")


def _hemmed_any(chart, p: str, malefics=KARTARI_MALEFICS) -> str | None:
    """Teaching papa kartari on a planet: malefics in the houses either side, or one below and one above it in its own house."""
    h = chart.house_of(p)
    prev, nxt = (h - 2) % 12 + 1, h % 12 + 1
    mal = [m for m in malefics if m in chart.bodies and m != p]
    before = [m for m in mal if chart.house_of(m) == prev]
    after = [m for m in mal if chart.house_of(m) == nxt]
    if before and after:
        return f"{', '.join(before)} in house {prev} and {', '.join(after)} in house {nxt}"
    lon = chart.bodies[p].lon % 30
    lo = [m for m in mal if chart.house_of(m) == h and chart.bodies[m].lon % 30 < lon]
    hi = [m for m in mal if chart.house_of(m) == h and chart.bodies[m].lon % 30 > lon]
    if lo and hi:
        return f"{', '.join(lo)} below it and {', '.join(hi)} above it in house {h}"
    return None


def bad_yoga_teaching(chart, when=None) -> dict:
    """Difficult yogas read by TM_BAD_YOGAS, with the cancelling checks the video gives."""
    from datetime import datetime, timezone
    from .forecast import dasha_chain
    r = _rule("TM_BAD_YOGAS")
    y = r["yogas"]
    when = when or datetime.now(timezone.utc)
    running = [per.lord for per in dasha_chain(chart, when, depth=2)]
    found = []

    def jup_aspects(p):
        jh = chart.house_of("Jupiter")
        return p != "Jupiter" and chart.house_of(p) in aspected_houses("Jupiter", jh) and chart.house_of(p) != jh

    def add(name, planets, how, text, eased=""):
        found.append({"name": name, "planets": planets, "how": how, "text": text, "eased": eased,
                      "running_now": [p for p in planets if p in running]})

    mh = chart.house_of("Moon")
    around = [q for q in chart.bodies if q != "Moon" and chart.house_of(q) in (mh, (mh - 2) % 12 + 1, mh % 12 + 1)]
    if not around:
        add("Kemadruma", ["Moon"], f"the Moon in house {mh} has no planet with it or in the houses either side",
            y["Kemadruma"], "Jupiter aspects the Moon, which largely cancels it." if jup_aspects("Moon") else "")
    for p in BENEFICS:
        how = _hemmed_any(chart, p)
        if how:
            add("Papa kartari", [p], f"{p} in house {chart.house_of(p)} is hemmed by {how}", y["Papa_kartari"])
    for lh in (11, 2):
        lord = _lord(chart, lh)
        at = chart.house_of(lord)
        hem = _hemmed_any(chart, lord)
        if at in (6, 8, 12) or hem:
            how = f"{lord}, lord of house {lh}, sits in house {at}" + (f" and is hemmed by {hem}" if hem else "")
            add("Daridra", [lord], how + ("" if lh == 11 else " (the books' house-2 form)"), y["Daridra"])
    if chart.house_of("Moon") == chart.house_of("Saturn"):
        g = _gap(chart, "Moon", "Saturn")
        if g < 12:
            side = "Saturn ahead of the Moon" if chart.bodies["Saturn"].lon % 30 > chart.bodies["Moon"].lon % 30 else "Saturn behind the Moon"
            add("Vish", ["Moon", "Saturn"], f"{g} degrees apart, {side}", y["Vish"],
                "Jupiter aspects them, which largely pacifies it." if jup_aspects("Moon") else "")
    for lum in ("Sun", "Moon"):
        for node in ("Rahu", "Ketu"):
            if chart.house_of(lum) == chart.house_of(node) and _gap(chart, lum, node) < 10:
                add("Grahan", [lum, node], f"{lum} and {node} {_gap(chart, lum, node)} degrees apart", y["Grahan"])
    sh, mh2 = chart.house_of("Sun"), chart.house_of("Moon")
    if sh == mh2:
        add("Amavasya", ["Sun", "Moon"], f"Sun and Moon together in house {sh}", y["Amavasya"])
    elif (mh2 - sh) % 12 == 6:
        add("Purnima", ["Sun", "Moon"], f"the Moon opposite the Sun (houses {sh} and {mh2})", y["Amavasya"])
    mal = list(KARTARI_MALEFICS) + ["Sun"]
    c12 = [m for m in mal if m in chart.bodies and chart.house_of(m) == 12]
    c2 = [m for m in mal if m in chart.bodies and chart.house_of(m) == 2]
    if c12 and len(c12) == len(c2):
        add("Lagna peedit", c12 + c2, f"{', '.join(c12)} in house 12 and {', '.join(c2)} in house 2", y["Lagna_peedit"])
    ll = SIGN_LORD[chart.lagna_sign]
    if chart.house_of(ll) == 8:
        add("Lagna lord in 8", [ll], f"{ll}, the lagna lord, sits in house 8", y["Lagna_peedit"])
    return {"rule": "TM_BAD_YOGAS", "text": r["text"], "found": found, "classical_note": r["classical"]}



def guru_chandal_teaching(chart, when=None) -> dict:
    """Guru-Chandal by TM_GURU_CHANDAL, plus Jupiter's relationship links from the same video."""
    from datetime import datetime, timezone
    from .constants import NAK_LORD, NAK_SPAN
    from .forecast import dasha_chain
    r = _rule("TM_GURU_CHANDAL")
    jh, rh = chart.house_of("Jupiter"), chart.house_of("Rahu")
    form = None
    if jh == rh:
        form = f"Jupiter and Rahu together in house {jh}"
    elif rh in aspected_houses("Jupiter", jh) and jh in aspected_houses("Rahu", rh):
        form = f"Jupiter in house {jh} and Rahu in house {rh} aspect each other"
    nak = lambda p: NAK_LORD[int(chart.bodies[p].lon // NAK_SPAN) % 27]
    nak_form = [f"{a} sits in a {b} nakshatra" for a, b in (("Rahu", "Jupiter"), ("Jupiter", "Rahu")) if nak(a) == b]
    when = when or datetime.now(timezone.utc)
    chain = [per.lord for per in dasha_chain(chart, when, depth=2)]
    links = []
    for p, who in r["jupiter_links"].items():
        if p not in chart.bodies:
            continue
        ph = chart.house_of(p)
        if ph == jh:
            links.append((p, who, "sits with Jupiter"))
        elif ph in aspected_houses("Jupiter", jh):
            links.append((p, who, f"receives Jupiter's aspect in house {ph}"))
    return {"rule": "TM_GURU_CHANDAL", "formed": form, "house_text": r["houses"].get(jh) if form and jh == rh else None,
            "text": r["text"], "nakshatra_form": nak_form, "running": [p for p in chain if p in ("Jupiter", "Rahu")],
            "peak": chain[:2] == ["Jupiter", "Rahu"], "links": links, "links_text": r["jupiter_links_text"],
            "classical_note": r["classical"]}



def node_combo_teaching(chart) -> dict:
    """Rahu and Ketu combinations, neighbour houses and activation ages by TM_NODE_COMBOS."""
    r = _rule("TM_NODE_COMBOS")
    combos = []
    for node in ("Rahu", "Ketu"):
        nh = chart.house_of(node)
        for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            key = f"{p}+{node}"
            if p not in chart.bodies or key not in r["combos"]:
                continue
            ph = chart.house_of(p)
            how = "together" if ph == nh else "facing" if (ph - nh) % 12 == 6 else None
            if how:
                combos.append({"planet": p, "node": node, "how": how, "house": ph, "text": r["combos"][key]})
    rh, kh = chart.house_of("Rahu"), chart.house_of("Ketu")
    birth = getattr(getattr(chart, "birth", None), "utc", None)
    yr = birth.year if birth else None
    ages = {"Rahu": [36, 48, 60], "Ketu": [34, 46, 58]}
    return {"rule": "TM_NODE_COMBOS", "text": r["text"], "combos": combos,
            "rahu_next": rh % 12 + 1, "ketu_prev": (kh - 2) % 12 + 1, "rahu_house": rh, "ketu_house": kh,
            "ages": {n: [(a, yr + a if yr else None) for a in v] for n, v in ages.items()},
            "neighbour": r["neighbour"], "ages_text": r["ages"], "classical_note": r["classical"]}



def saturn_combo_teaching(chart) -> dict:
    """Saturn with or opposite another planet (TM_SATURN_COMBOS), and crowded houses."""
    r = _rule("TM_SATURN_COMBOS")
    sh = chart.house_of("Saturn")
    out = []
    for p, txt in r["combos"].items():
        if p not in chart.bodies:
            continue
        ph = chart.house_of(p)
        if ph == sh:
            how = f"together in house {sh}"
            if p not in ("Rahu", "Ketu"):
                how += f", {_gap(chart, 'Saturn', p)} degrees apart"
        elif (ph - sh) % 12 == 6:
            how = f"opposite (Saturn in {sh}, {p} in {ph})"
        else:
            continue
        note = ""
        if p == "Sun":
            jh = chart.house_of("Jupiter")
            if chart.bodies["Sun"].sign in (8, 11) or ph in aspected_houses("Jupiter", jh) or ph == jh:
                note = " Jupiter's link softens the father results here."
        out.append({"planet": p, "how": how, "text": txt + note})
    counts = {}
    for q in chart.bodies:
        counts.setdefault(chart.house_of(q), []).append(q)
    crowded = {h: ps for h, ps in counts.items() if len(ps) >= 4}
    return {"rule": "TM_SATURN_COMBOS", "text": r["text"], "combos": out, "crowded": crowded,
            "crowded_text": r["crowded"], "classical_note": r["classical"]}


def saturn_drishti_teaching(chart) -> dict:
    """Saturn's house, sign tone and 3/7/10 aspects read by TM_SATURN_DRISHTI (houses 1-6 taught)."""
    r = _rule("TM_SATURN_DRISHTI")
    sh = chart.house_of("Saturn")
    sign = chart.bodies["Saturn"].sign
    g = r["sign_groups"]
    if sh == 6:
        tone = "harsh" if sign in (3, 4) else "calm" if sign in g["calm"] + g["venus_good"] + [0, 7] else "neutral"
    else:
        tone = "harsh" if sign in g["harsh"] else "calm" if sign in g["calm"] + g["venus_good"] else "neutral"
    aspects = []
    for h in aspected_houses("Saturn", sh):
        there = [q for q in chart.bodies if q != "Saturn" and chart.house_of(q) == h]
        aspects.append({"house": h, "planets": there})
    hr = r["houses"].get(sh)
    if hr:
        text = hr["base"] + (" " + hr[tone] if tone in hr else "")
    else:
        text = r["limits"]
    return {"rule": "TM_SATURN_DRISHTI", "house": sh, "sign": sign, "tone": tone, "aspects": aspects,
            "text": text, "general": r["text"], "remedy": r["remedy"], "limits": r["limits"],
            "classical_note": r["classical"]}


def kaal_sarp_teaching(chart) -> dict:
    """All seven planets on one side of the Rahu-Ketu axis by longitude (TM_KAAL_SARP)."""
    r = _rule("TM_KAAL_SARP")
    rahu = chart.bodies["Rahu"].lon
    seven = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn") if p in chart.bodies]
    # side A: from Rahu forward through the zodiac to Ketu; side B: the other half
    side_a = [p for p in seven if (chart.bodies[p].lon - rahu) % 360 < 180]
    side_b = [p for p in seven if p not in side_a]
    major, outside = (side_a, side_b) if len(side_a) >= len(side_b) else (side_b, side_a)
    rh = chart.house_of("Rahu")
    t = r["types"][rh]
    if len(outside) == 0:
        form = "full"
    elif len(outside) <= 2:
        form = "partial"
    else:
        form = None
    blessing = chart.bodies["Rahu"].sign in r["blessing_signs"]
    direction = "from Rahu forward to Ketu" if major is side_a else "from Ketu forward to Rahu"
    return {"rule": "TM_KAAL_SARP", "form": form, "direction": direction, "outside": outside, "type": t["name"], "rahu_house": rh,
            "type_text": t["text"], "blessing": blessing, "blessing_text": r["blessing"], "text": r["text"],
            "caution": r["caution"], "remedy": r["remedy"], "classical_note": r["classical"]}


def nakshatra_teaching(chart) -> dict:
    """Birth (Moon) nakshatra read by TM_NAKSHATRA_NATURE, with the lagna's nakshatra alongside."""
    from .constants import NAKSHATRAS, NAK_SPAN, NAK_LORD
    r = _rule("TM_NAKSHATRA_NATURE")

    def place(lon):
        i = int(lon // NAK_SPAN) % 27
        pada = int((lon % NAK_SPAN) // (NAK_SPAN / 4)) + 1
        return {"nakshatra": NAKSHATRAS[i], "pada": pada, "lord": NAK_LORD[i], "text": r["natures"][NAKSHATRAS[i]]}

    moon = place(chart.bodies["Moon"].lon)
    lagna_lon = getattr(chart, "lagna", None)
    lagna = place(lagna_lon) if isinstance(lagna_lon, (int, float)) else None
    deep = _rule("TM_NAKSHATRA_DEEP")
    moon["deep"] = deep["natures"].get(moon["nakshatra"])
    if lagna:
        lagna["deep"] = deep["natures"].get(lagna["nakshatra"])
    return {"rule": "TM_NAKSHATRA_NATURE", "moon": moon, "lagna": lagna, "general": r["text"],
            "classical_note": r["classical"], "deep_classical": deep["classical"]}


def tithi_teaching(chart) -> dict:
    """Birth tithi from the Sun-Moon gap, read by TM_TITHI_NATURE (deity, nature, caution, remedy)."""
    from .constants import TITHIS
    r = _rule("TM_TITHI_NATURE")
    gap = (chart.bodies["Moon"].lon - chart.bodies["Sun"].lon) % 360
    number = int(gap // 12) + 1
    paksha = "Shukla" if number <= 15 else "Krishna"
    name = "Purnima" if number == 15 else "Amavasya" if number == 30 else TITHIS[(number - 1) % 15]
    entry = r["tithis"][name]
    return {"rule": "TM_TITHI_NATURE", "number": number, "paksha": paksha, "name": name, **entry,
            "general": r["rule"], "classical_note": r["classical"]}


def moon_chart_teaching(chart) -> dict:
    """Moon chart read by TM_MOON_CHART: self-view, Sunapha/Anapha support, security (9th), fulfilment (11th), career ages (10th)."""
    r = _rule("TM_MOON_CHART")
    grahas = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu") if p in chart.bodies]
    ms = chart.bodies["Moon"].sign
    sign_at = lambda h: (ms + h - 1) % 12
    in_h = lambda h: [p for p in grahas if p != "Moon" and chart.bodies[p].sign == sign_at(h)]
    malefic = {"Rahu", "Ketu", "Saturn"}
    def with_malefic(p):
        return sorted(q for q in malefic - {p} if q in chart.bodies and chart.bodies[q].sign == chart.bodies[p].sign)
    lagna_houses = lambda p: [h for h in range(1, 13) if SIGN_LORD[(chart.lagna_sign + h - 1) % 12] == p]

    lord = SIGN_LORD[ms]
    self_view = {"sign": SIGNS[ms], "lord": lord, "text": r["self_view"][lord], "extra": r["sign_extra"].get(ms + 1)}
    sup = r["support"]
    count = lambda h: [p for p in in_h(h) if p not in ("Sun", "Rahu", "Ketu")]
    support = {"anapha": [(p, sup[p]) for p in count(12)], "sunapha": [(p, sup[p]) for p in count(2)],
               "note": sup["note"]}
    l9 = SIGN_LORD[sign_at(9)]
    security = {"sign": SIGNS[sign_at(9)], "lord": l9, "occupants": in_h(9), "text": r["security"][l9],
                "lord_rules_houses": lagna_houses(l9), "lord_in_house": chart.house_of(l9),
                "long_unease": with_malefic(l9), "note": r["security"]["note"]}
    f11 = in_h(11)
    ful = []
    if "Jupiter" in f11:
        ful.append(r["fulfilment"]["jupiter_mixed" if malefic & set(f11) else "jupiter_clean"])
    if "Venus" in f11 or SIGN_LORD[sign_at(11)] == "Venus":
        ful.append(r["fulfilment"]["venus"])
    l10 = SIGN_LORD[sign_at(10)]
    ages = r["career"]["ages"]
    career = []
    for p in dict.fromkeys(in_h(10) + [l10]):
        career.append({"planet": p, "role": "lord" if p == l10 and p not in in_h(10) else "sits there",
                       "age": ages.get(p), "lagna_house": chart.house_of(p), "delay": with_malefic(p)})
    return {"rule": "TM_MOON_CHART", "general": r["rule"], "self_view": self_view, "support": support,
            "security": security, "fulfilment": ful, "career_sign": SIGNS[sign_at(10)], "career": career,
            "career_note": r["career"]["note"], "classical_note": r["classical"]}


def arudha_teaching(chart) -> dict:
    """Arudha Lagna by TM_ARUDHA_LAGNA: house, how found, and the planets that sit in, rule or aspect it."""
    r = _rule("TM_ARUDHA_LAGNA")
    grahas = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu") if p in chart.bodies]
    lord = SIGN_LORD[chart.lagna_sign]
    n = chart.house_of(lord)
    raw = (2 * (n - 1)) % 12 + 1
    al = {1: 10, 7: 4}.get(raw, raw)
    al_sign = (chart.lagna_sign + al - 1) % 12
    sitting = [p for p in grahas if chart.house_of(p) == al]
    al_lord = SIGN_LORD[al_sign]
    aspecting = [p for p in grahas if p not in sitting and al in aspected_houses(p, chart.house_of(p))]
    links = {}
    for p in sitting:
        links.setdefault(p, []).append("sits in AL")
    if not sitting:
        links.setdefault(al_lord, []).append("rules AL (AL is empty)")
    for p in aspecting:
        links.setdefault(p, []).append("aspects AL")
    return {"rule": "TM_ARUDHA_LAGNA", "general": r["rule"], "lagna_lord": lord, "lord_house": n,
            "count_landed": raw, "house": al, "sign": SIGNS[al_sign],
            "planets": [{"planet": p, "how": ", ".join(h), "text": r["planets"][p]} for p, h in links.items()],
            "classical_note": r["classical"]}


def upapada_teaching(chart) -> dict:
    """Upapada Lagna by TM_UPAPADA: house, sign and the partner's nature for that sign where read."""
    r = _rule("TM_UPAPADA")
    sign12 = (chart.lagna_sign + 11) % 12
    lord = SIGN_LORD[sign12]
    lh = chart.house_of(lord)
    n = (lh - 12) % 12 + 1          # count from the 12th house to the lord
    raw = (12 + 2 * (n - 1) - 1) % 12 + 1
    ul = {12: 9, 6: 3}.get(raw, raw)
    ul_sign = (chart.lagna_sign + ul - 1) % 12
    name = SIGNS[ul_sign]
    grahas = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu") if p in chart.bodies]
    touching = [p for p in grahas if chart.house_of(p) == ul or ul in aspected_houses(p, chart.house_of(p))]
    soft = [p for p in touching if p in ("Jupiter", "Venus", "Mercury", "Moon")]
    hard = [p for p in touching if p in ("Saturn", "Mars", "Rahu", "Ketu")]
    return {"rule": "TM_UPAPADA", "general": r["rule"], "twelfth_lord": lord, "lord_house": lh,
            "count_landed": raw, "house": ul, "sign": name, "text": r["signs"].get(name),
            "house_text": r["houses"].get(ul), "benefics": soft, "malefics": hard,
            "pending": r.get("pending", ""), "pending_houses": r.get("pending_houses", ""), "classical_note": r["classical"]}


def neech_bhang_teaching(chart) -> list[dict]:
    """Debilitated planets read by TM_NEECH_BHANG: the video's three cancellations, the scholars' house note
    and the classical kendra test, side by side."""
    from .constants import EXALTATION
    r = _rule("TM_NEECH_BHANG")
    kendra = (1, 4, 7, 10)
    moon_sign = chart.bodies["Moon"].sign if "Moon" in chart.bodies else None
    out = []
    for p, ex in EXALTATION.items():
        if p not in chart.bodies or chart.bodies[p].sign != (ex + 6) % 12:
            continue
        if p not in r["debilitated"]:  # the video reads the seven planets only, not the nodes
            continue
        h = chart.house_of(p)
        disp, exl = SIGN_LORD[chart.bodies[p].sign], SIGN_LORD[ex]

        def touches(q):
            if q not in chart.bodies:
                return None
            qh = chart.house_of(q)
            if qh == h:
                return "joins it"
            if h in aspected_houses(q, qh):
                return "aspects it"
            return None

        met = []
        t1, t2 = touches(disp), touches(exl)
        if t1:
            met.append(f"1: {disp}, lord of the sign it sits in, {t1}")
        if t2:
            met.append(f"2: {exl}, lord of its exaltation sign, {t2}")
        if disp in chart.bodies and chart.house_of(disp) in kendra:
            met.append(f"3: {disp}, lord of the sign it sits in, is in house {chart.house_of(disp)}, a kendra")
        classical = []
        for q in dict.fromkeys((disp, exl)):
            if q not in chart.bodies:
                continue
            if chart.house_of(q) in kendra:
                classical.append(f"{q} in a kendra from Lagna")
            if moon_sign is not None and ((chart.bodies[q].sign - moon_sign) % 12 + 1) in kendra:
                classical.append(f"{q} in a kendra from the Moon")
        scholars = []
        if h in (3, 6, 8, 12):
            scholars.append("in a dusthana (3, 6, 8, 12): some scholars say the debility is lost")
        if h in (3, 6, 10, 11):
            scholars.append("in an upachaya (3, 6, 10, 11): some scholars say it gives good results")
        out.append({"planet": p, "house": h, "sign": SIGNS[chart.bodies[p].sign], "dispositor": disp,
                    "exalt_lord": exl, "met": met, "cancelled": bool(met),
                    "text": r["cancelled"][p] if met else r["debilitated"][p],
                    "debilitated_text": r["debilitated"][p], "classical": classical, "scholars": scholars})
    return out


def fourth_lord_teaching(chart) -> dict:
    """4th lord by TM_FOURTH_LORD: where it sits, the reading for that house, and malefics on the 4th."""
    r = _rule("TM_FOURTH_LORD")
    lord = SIGN_LORD[(chart.lagna_sign + 3) % 12]
    lh = chart.house_of(lord)
    mal = ("Sun", "Saturn", "Mars", "Rahu", "Ketu")
    on_4 = [p for p in mal if p in chart.bodies and p != lord
            and (chart.house_of(p) == 4 or 4 in aspected_houses(p, chart.house_of(p)))]
    on_lord = [p for p in mal if p in chart.bodies and p != lord and lh in aspected_houses(p, chart.house_of(p))]
    return {"rule": "TM_FOURTH_LORD", "lord": lord, "house": lh, "text": r["houses"].get(lh),
            "malefics_on_4th": on_4, "malefics_aspecting_lord": on_lord,
            "malefic_note": r["malefic_note"] if on_4 or len(on_lord) >= 2 else None,
            "pending": r["pending"], "classical_note": r["classical"]}


def eleventh_lord_teaching(chart) -> dict:
    """11th lord by TM_ELEVENTH_LORD: where it sits and the reading for that house."""
    r = _rule("TM_ELEVENTH_LORD")
    lord = SIGN_LORD[(chart.lagna_sign + 10) % 12]
    lh = chart.house_of(lord)
    return {"rule": "TM_ELEVENTH_LORD", "lord": lord, "house": lh, "text": r["houses"].get(lh),
            "pending": r["pending"], "classical_note": r["classical"]}


def second_lord_teaching(chart) -> dict:
    """2nd lord by TM_SECOND_LORD: where it sits, the reading for that house, and its dignity."""
    r = _rule("TM_SECOND_LORD")
    lord = SIGN_LORD[(chart.lagna_sign + 1) % 12]
    lh = chart.house_of(lord)
    aspects_9 = [p for p in ("Saturn", "Mars", "Rahu") if p in chart.bodies and p != lord
                 and 9 in aspected_houses(p, chart.house_of(p))] if lh == 9 else []
    return {"rule": "TM_SECOND_LORD", "lord": lord, "house": lh, "text": r["houses"].get(lh),
            "dignity": dignity(lord, chart.bodies[lord].sign) if lord in chart.bodies else None,
            "ninth_spoilers": aspects_9, "classical_note": r["classical"]}


def panchang_yoga_teaching(chart) -> dict:
    """Birth yoga (Sun + Moon longitude in 13 deg 20 min steps) read by TM_PANCHANG_YOGA."""
    from .constants import YOGAS
    r = _rule("TM_PANCHANG_YOGA")
    total = (chart.bodies["Sun"].lon + chart.bodies["Moon"].lon) % 360
    number = int(total // (360 / 27)) + 1
    name = YOGAS[number - 1]
    entry = r["yogas"].get(name, {})
    return {"rule": "TM_PANCHANG_YOGA", "number": number, "name": name, "text": entry.get("text"),
            "deity": entry.get("deity"), "muhurta_caution": name in r["inauspicious_for_muhurta"],
            "general": r["rule"], "left_out": r["left_out"], "classical_note": r["classical"]}


def _birth_day_lord(chart) -> str:
    """Day lord of the Vedic weekday (sunrise to sunrise) at birth."""
    from datetime import timedelta
    from . import core, panchang
    from .constants import VARA_LORD
    if hasattr(chart, "day_lord"):
        return chart.day_lord
    place = chart.birth.place
    local_date = chart.birth.local.date()
    rise = panchang.sunrise(local_date, place)
    if chart.jd < rise:
        rise = panchang.sunrise(local_date - timedelta(days=1), place)
    return VARA_LORD[(core.jd_to_local(rise, place.tz).weekday() + 1) % 7]


def vara_teaching(chart, when=None) -> dict:
    """Birth weekday and its day lord, read by TM_VARA_NATURE: nature, work check, strength, enemy periods."""
    from .constants import NATURAL_FRIENDS, NATURAL_NEUTRALS, SEVEN, VARA, VARA_LORD
    from .forecast import dignity
    r = _rule("TM_VARA_NATURE")
    lord = _birth_day_lord(chart)
    b = chart.bodies[lord]
    h = chart.house_of(lord)
    dig = dignity(lord, b.sign)
    with_ = [q for q in chart.bodies if q != lord and chart.bodies[q].sign == b.sign]
    hit_by = sorted({q for q in ("Saturn", "Mars", "Rahu") if q in chart.bodies and q != lord and
                     (q in with_ or h in aspected_houses(q, chart.house_of(q)))})
    weak = dig == "debilitated" or bool(hit_by)
    strong = (not weak) and (dig in ("exalted", "own sign") or
                             any(q in NATURAL_FRIENDS.get(lord, set()) for q in with_))
    notes = []
    if "Rahu" in with_:
        notes.append(r["with_rahu"])
    if "Ketu" in with_:
        notes.append(r["with_ketu"])
    if getattr(b, "retro", False) and lord not in ("Sun", "Moon"):
        notes.append(r["retro"])
    classical_enemies = sorted(set(SEVEN) - NATURAL_FRIENDS[lord] - NATURAL_NEUTRALS[lord] - {lord})
    teaching_enemies = r["teaching_enemies"].get(lord, classical_enemies)
    running = []
    try:
        from datetime import datetime, timezone
        from .forecast import dasha_chain
        for per in dasha_chain(chart, when or datetime.now(timezone.utc), depth=2):
            if per.lord in set(teaching_enemies) | set(classical_enemies):
                running.append({"level": "Mahadasha" if per.level == 1 else "Antardasha", "planet": per.lord,
                                "ends": per.end.date().isoformat()})
    except Exception:
        pass
    vara = VARA[VARA_LORD.index(lord)]
    return {"rule": "TM_VARA_NATURE", "vara": vara, "day_lord": lord, "house": h, "dignity": dig,
            "with": with_, "hit_by": hit_by, "state": "weak" if weak else "strong" if strong else "middling",
            "text": r["days"][lord], "work_check": r["work_check"].get(lord), "strength": r["strength"],
            "notes": notes, "teaching_enemies": teaching_enemies, "classical_enemies": classical_enemies,
            "enemy_periods_running": running, "enemy_dasha": r["enemy_dasha"],
            "general": r["rule"], "classical_note": r["classical"]}


def karana_teaching(chart) -> dict:
    """Birth karana (half-tithi) read by TM_KARANA_NATURE: working style and suitable work."""
    from .panchang import karana_name
    r = _rule("TM_KARANA_NATURE")
    gap = (chart.bodies["Moon"].lon - chart.bodies["Sun"].lon) % 360
    k = int(gap // 6)
    name = karana_name(k)
    entry = r["karanas"][name]
    return {"rule": "TM_KARANA_NATURE", "index": k, "name": name, "lord": entry.get("lord"),
            "text": entry["text"], "general": r["rule"], "classical_note": r["classical"]}


def d10_career_teaching(chart) -> dict:
    """Career read by TM_D10_CAREER: Saturn's trine and 2nd in D1 and D10, D10 lagna occupants, 10th-lord raj yoga."""
    from .vargas import varga_chart
    r = _rule("TM_D10_CAREER")
    grahas = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu") if p in chart.bodies]

    def saturn_links(signs: dict) -> dict:
        s = signs["Saturn"]
        at = lambda n: sorted(p for p in grahas if p != "Saturn" and signs[p] == (s + n - 1) % 12)
        trine = at(5) + at(9)
        return {"trine": trine, "second": at(2), "with": at(1),
                "tenth_aspect": at(10) if not (trine or at(2)) else []}

    d1_signs = {p: chart.bodies[p].sign for p in grahas}
    d10 = varga_chart(chart, "D10")
    d10_signs = {p: d10[p] for p in grahas}
    lag10 = d10["Lagna"]
    in_lag = [p for p in grahas if d10_signs[p] == lag10]
    lead = in_lag or [SIGN_LORD[lag10]]
    afflict = {"Saturn", "Rahu", "Ketu"}

    def touched(p: str) -> list[str]:
        h = (d10_signs[p] - lag10) % 12 + 1
        out = []
        for q in afflict | ({"Mercury"} if p == "Mars" else set()):
            if q == p or q not in d10_signs:
                continue
            hq = (d10_signs[q] - lag10) % 12 + 1
            if hq == h or h in aspected_houses(q, hq):
                out.append(q)
        return sorted(out)

    lagna_read = []
    for p in lead:
        entry = {"planet": p, "sits": p in in_lag, "text": r["d10_lagna"][p], "touched_by": touched(p)}
        if p == "Ketu":
            hk = (d10_signs["Ketu"] - lag10) % 12 + 1
            entry["steadied_by"] = sorted(q for q in ("Jupiter", "Saturn") if q in d10_signs and
                                          hk in aspected_houses(q, (d10_signs[q] - lag10) % 12 + 1))
        lagna_read.append(entry)
    l10_d10 = SIGN_LORD[(lag10 + 9) % 12]
    l10_d1 = SIGN_LORD[(chart.lagna_sign + 9) % 12]
    l1_d1, l2_d1 = SIGN_LORD[chart.lagna_sign], SIGN_LORD[(chart.lagna_sign + 1) % 12]
    ry = (chart.house_of(l10_d1) in (1, 2)) or chart.house_of(l1_d1) == 10 or chart.house_of(l2_d1) == 10
    d1 = saturn_links(d1_signs)
    d10l = saturn_links(d10_signs)
    signature = list(dict.fromkeys(d1["trine"] + d1["second"] + d10l["trine"] + d10l["second"]))
    return {"rule": "TM_D10_CAREER", "d1_saturn": {"house": chart.house_of("Saturn"), **d1},
            "d10_saturn": {"house": (d10_signs["Saturn"] - lag10) % 12 + 1, **d10l},
            "d10_lagna_sign": SIGNS[lag10], "d10_lagna": lagna_read,
            "d10_tenth_lord": {"planet": l10_d10, "house": (d10_signs[l10_d10] - lag10) % 12 + 1},
            "raj_yoga": r["raj_yoga"] if ry else None,
            "work_signature": [(p, r["planet_work"][p]) for p in signature],
            "general": r["rule"], "general_rule": r["general_rule"], "classical_note": r["classical"]}


def d9_marriage_teaching(chart) -> dict:
    """Marriage themes read by TM_D9_MARRIAGE: D9 lagna occupants, D9 lagna lord and 7th lord placement and aspects."""
    from .vargas import varga_chart
    r = _rule("TM_D9_MARRIAGE")
    grahas = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu") if p in chart.bodies]
    d9 = varga_chart(chart, "D9")
    lag = d9["Lagna"]
    h9 = lambda p: (d9[p] - lag) % 12 + 1
    occupants = [p for p in grahas if d9[p] == lag]
    sees = lambda q, h: h in aspected_houses(q, h9(q))
    l1 = SIGN_LORD[lag]
    l7 = SIGN_LORD[(lag + 6) % 12]
    lord = {"planet": l1, "house": h9(l1), "dusthana": h9(l1) in (6, 8, 12),
            "strained_by": sorted(q for q in ("Mars", "Saturn") if q != l1 and sees(q, h9(l1))),
            "protected_by_jupiter": l1 != "Jupiter" and sees("Jupiter", h9(l1))}
    seventh = {"planet": l7, "house": h9(l7), "dusthana": h9(l7) in (12, 2, 6)}  # 6th, 8th, 12th from the 7th
    lagna_read = [{"planet": p, "text": r["d9_lagna"][p]} for p in occupants]
    sat_rahu = r["saturn_rahu"] if {"Saturn", "Rahu"} <= set(occupants) else None
    l7_d1 = SIGN_LORD[(chart.lagna_sign + 6) % 12]
    d1_seventh = {"occupants": [p for p in grahas if chart.house_of(p) == 7], "lord": l7_d1, "lord_house": chart.house_of(l7_d1)}
    return {"rule": "TM_D9_MARRIAGE", "d9_lagna_sign": SIGNS[lag], "d9_lagna": lagna_read, "saturn_rahu": sat_rahu,
            "d9_lagna_lord": lord, "d9_seventh_lord": seventh, "d1_seventh": d1_seventh,
            "general": r["rule"], "care": r["care"], "classical_note": r["classical"]}


def lalkitab_class_teaching(chart) -> dict:
    """Lal Kitab class rules (TM_LALKITAB_CLASS): planning houses 1-8-12-2-9 by friendship, and lagna-versus-chalit shifts."""
    from .constants import NATURAL_FRIENDS, NATURAL_NEUTRALS, SEVEN
    r = _rule("TM_LALKITAB_CLASS")
    grahas = [p for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu") if p in chart.bodies]
    in_h = lambda h: [p for p in grahas if chart.house_of(p) == h]
    kings = in_h(1) or [SIGN_LORD[chart.lagna_sign]]
    king = kings[0]

    def enemy(p: str) -> bool:
        if king not in SEVEN:
            return False
        if p in ("Rahu", "Ketu"):
            return king in ("Sun", "Moon")
        return p != king and p in SEVEN and p not in NATURAL_FRIENDS[king] | NATURAL_NEUTRALS[king]
    planning = {h: [(p, "enemy" if enemy(p) else "friend or neutral") for p in in_h(h) if p != king] for h in (8, 12, 2, 9)}
    notes = []
    if any(t == "enemy" for _, t in planning[8]):
        notes.append("An enemy of the 1st-house planet sits in the 8th: deep plans that are hard to put into action.")
    if any(t == "enemy" for _, t in planning[2] + planning[9]):
        notes.append("An enemy sits in the 2nd or 9th: income may not be saved, or luck may let the person down.")
    shifts = []
    lagna_lon = getattr(chart, "lagna", None)
    if lagna_lon is not None:
        for p in grahas:
            chalit = int(((chart.bodies[p].lon - lagna_lon + 15) % 360) // 30) + 1
            if chalit != chart.house_of(p):
                shifts.append({"planet": p, "lagna_house": chart.house_of(p), "chalit_house": chalit})
    return {"rule": "TM_LALKITAB_CLASS", "king": king, "planning": planning, "notes": notes,
            "chalit_shifts": shifts, "chalit_rule": r["chalit"], "links": r["links"], "relations": r["relations"],
            "remedy_caution": r["remedy_caution"], "general": r["rule"], "classical_note": r["classical"]}


def dasha_teaching(chart, when=None) -> dict | None:
    """Running mahadasha and antardasha read by TM_DASHA_METHOD: keywords, houses switched on, pair note."""
    from datetime import datetime, timezone
    from .forecast import dasha_chain
    when = when or datetime.now(timezone.utc)
    chain = dasha_chain(chart, when, depth=2)
    if len(chain) < 2:
        return None
    r = _rule("TM_DASHA_METHOD")
    out = []
    for per in chain:
        p = per.lord
        h = chart.house_of(p)
        with_ = [q for q in chart.bodies if q != p and chart.house_of(q) == h]
        out.append({"level": "Mahadasha" if per.level == 1 else "Antardasha", "planet": p,
                    "ends": per.end.date().isoformat(), "keywords": r["keywords"][p], "house": h,
                    "house_about": HOUSE_MEANING[h], "with": with_, "aspects": _houses_aspected(p, h)})
    md, ad = out[0]["planet"], out[1]["planet"]
    pair = r["pairs"].get(f"{md}+{ad}") or r["pairs"].get(f"{ad}+{md}")
    switched = sorted({out[0]["house"], out[1]["house"], *out[0]["aspects"], *out[1]["aspects"]})
    text = (f"{md}-{ad} period: {out[0]['keywords']} joined with {out[1]['keywords']}. "
            f"Houses switched on: {', '.join(str(h) for h in switched)}.")
    return {"rule": "TM_DASHA_METHOD", "periods": out, "pair": pair, "text": text,
            "same_planet": md == ad, "classical_note": r["classical"]}


def transit_contacts(chart, when=None) -> list[dict]:
    """Saturn and Rahu now, read against natal planets and lagna by TM_TRANSIT_OVER_NATAL."""
    from datetime import datetime, timezone
    from . import core
    when = when or datetime.now(timezone.utc)
    now = core.planets(core.jd_ut(when), chart.settings, names=("Saturn", "Rahu"))
    r = _rule("TM_TRANSIT_OVER_NATAL")
    out = []
    for t, body in now.items():
        for natal in ("Moon", "Venus", "Saturn", "Lagna"):
            nsign = chart.lagna_sign if natal == "Lagna" else chart.bodies[natal].sign
            key = f"{t}>{natal}"
            if key in r["contacts"] and body.sign == nsign:
                out.append({"rule": "TM_TRANSIT_OVER_NATAL", "transit": t, "natal": natal, "sign": SIGNS[nsign],
                            "text": r["contacts"][key], "classical_note": r["classical"]})
        h = (body.sign - chart.lagna_sign) % 12 + 1
        if h in r.get("houses_from_lagna", {}).get(t, {}):
            out.append({"rule": "TM_TRANSIT_OVER_NATAL", "transit": t, "natal": f"house {h}", "sign": SIGNS[body.sign],
                        "text": r["houses_from_lagna"][t][h], "classical_note": r["classical"]})
    return out


def reading(chart, when=None) -> dict:
    rows = houses(chart)
    lag = rows[0]
    planets = [t for t in (planet_teaching(chart, p) for p in PLANET_HOUSE_RULES) if t]
    return {"lagna": lag["sign"], "lagna_lord": lag["lord"], "method_sources": method()["sources"],
            "note": "Degree strength shown two ways: teaching (video) and classical (BPHS ch. 45). They differ in even signs.",
            "houses": rows, "planet_teaching": planets, "manglik": manglik(chart), "lord_teaching": lord_teaching(chart),
            "planets_in_houses": planets_in_houses(chart), "dasha_teaching": dasha_teaching(chart, when),
            "transit_contacts": transit_contacts(chart, when), "retro_teaching": retro_teaching(chart),
            "combust_teaching": combust_teaching(chart), "vipreet_teaching": vipreet_teaching(chart),
            "raj_yoga_teaching": raj_yoga_teaching(chart, when), "bad_yoga_teaching": bad_yoga_teaching(chart, when),
            "guru_chandal_teaching": guru_chandal_teaching(chart, when), "node_combo_teaching": node_combo_teaching(chart),
            "saturn_combo_teaching": saturn_combo_teaching(chart),
            "saturn_drishti_teaching": saturn_drishti_teaching(chart),
            "kaal_sarp_teaching": kaal_sarp_teaching(chart),
            "nakshatra_teaching": nakshatra_teaching(chart),
            "tithi_teaching": tithi_teaching(chart),
            "moon_chart_teaching": moon_chart_teaching(chart),
            "arudha_teaching": arudha_teaching(chart),
            "upapada_teaching": upapada_teaching(chart),
            "neech_bhang_teaching": neech_bhang_teaching(chart),
            "fourth_lord_teaching": fourth_lord_teaching(chart),
            "eleventh_lord_teaching": eleventh_lord_teaching(chart),
            "second_lord_teaching": second_lord_teaching(chart),
            "panchang_yoga_teaching": panchang_yoga_teaching(chart),
            "vara_teaching": vara_teaching(chart),
            "karana_teaching": karana_teaching(chart),
            "d10_career_teaching": d10_career_teaching(chart),
            "d9_marriage_teaching": d9_marriage_teaching(chart),
            "lalkitab_class_teaching": lalkitab_class_teaching(chart)}


def render(rd: dict) -> str:
    lines = [f"Lagna: {rd['lagna']}, Lagna lord {rd['lagna_lord']}.", rd["note"]]
    lines += [r["text"] for r in rd["houses"]]
    if rd.get("planet_teaching"):
        lines.append("Planets by house (teaching, from the videos; classical view noted):")
        for t in rd["planet_teaching"]:
            extra = f" Sign class for Saturn: {t['sign_class']}, which shifts the reading." if "sign_class" in t else ""
            extra += f" {t['retro_note']}" if "retro_note" in t else ""
            if t.get("checks"):
                extra += f" Check: {t['checks']}"
            if t.get("with"):
                extra += " With: " + " ".join(f"{p}: {txt}" for p, txt in t["with"].items()) + f" ({COMBO_RULES[t['planet']]})"
            if "troubled_by" in t:
                extra += (f" Troubled by {', '.join(t['troubled_by'])} (TM_SUN_ENEMY_CHECK), so the good results weaken."
                          if t["troubled_by"] else " No Rahu or Saturn with, next to or opposite the Sun, so the reading holds.")
            lines.append(f"{t['planet']} in house {t['house']} (aspects houses {', '.join(map(str, t['aspects']))}): "
                         f"{t['text']}{extra} Classical note: {t['classical_note']}")
    if rd.get("manglik"):
        m = rd["manglik"]
        lines.append(f"Manglik check (teaching, TM_MANGLIK): {m['text']} Classical note: {m['classical_note']}")
    if rd.get("lord_teaching"):
        lines.append("House lords (teaching, TM_LORD_IN_HOUSE_METHOD):")
        for t in rd["lord_teaching"]:
            who = f"{t['lord']} (co-lord of house {t['house']})" if t["co_lord"] else f"{t['lord']}, lord of house {t['house']},"
            hem = ""
            if t.get("hemmed_by"):
                (hb, pb), (ha, pa) = t["hemmed_by"]["before"], t["hemmed_by"]["after"]
                hem = (f" Check: {t['lord']} is hemmed by malefics ({', '.join(pb)} in house {hb}, {', '.join(pa)} in house {ha}), "
                       "papa kartari, which the teaching says weakens this lord.")
            lines.append(f"{who} sits in house {t['lord_in_house']} ({t['rule']}): {t['text']}{hem} Classical note: {t['classical_note']}")
    for t in rd.get("planets_in_houses", []):
        lines.append(f"{t['planet']} in house {t['house']} (teaching, {t['rule']}): {t['text']} Classical note: {t['classical_note']}")
    if rd.get("retro_teaching"):
        lines.append("Retrograde planets (teaching, TM_RETROGRADE):")
        for t in rd["retro_teaching"]:
            sup = (f" Supported by direct {', '.join(t['supported_by'])} (sitting with or aspecting it)."
                   if t["supported_by"] else " No direct planet sits with or aspects it.")
            cl = f" Also linked with retrograde {', '.join(t['clashes_with'])}, which the teaching says adds challenge." if t["clashes_with"] else ""
            also = f" It also gives house {t['also_house']} results" + (
                f": {t['also_text']}" if t["also_text"] else
                f" (the videos read so far do not cover {t['planet']} in house {t['also_house']}).")
            lines.append(f"{t['planet']} retrograde in house {t['house']}: {t['text']}{sup}{cl}{also} Classical note: {t['classical_note']}")
    if rd.get("combust_teaching"):
        lines.append("Combust planets (teaching, TM_COMBUST): " + _rule("TM_COMBUST")["text"])
        for t in rd["combust_teaching"]:
            hs = "; ".join(f"house {h} ({a})" for h, a in zip(t["rules_houses"], t["houses_about"]))
            lines.append(f"{t['planet']} is {t['gap_deg']} degrees from the Sun (orb {t['orb_deg']}): {t['text']}"
                         + (f" The houses it rules go unrecognised too: {hs}." if hs else "")
                         + f" Classical note: {t['classical_note']}")
    lines.append("Vipreet raj yoga (teaching, TM_VIPREET): " + (
        "formed, see below." if rd.get("vipreet_teaching") else
        "not formed (no lord of 6, 8 or 12 sits in another of those houses)."))
    for t in rd.get("vipreet_teaching", []):
        notes = []
        if t["intensified_by"]:
            notes.append(f"made more extreme by {', '.join(t['intensified_by'])}")
        if t["softened_by"]:
            notes.append(f"softened by {', '.join(t['softened_by'])}")
        if t["debilitated"]:
            notes.append("the forming planet is debilitated (extreme only if the debilitation is cancelled)")
        notes.append(f"lagna lord {t['lagna_lord']} is {'strong enough' if t['lagna_lord_strong'] else 'not strong'} by the teaching's test")
        lines.append(f"{t['type']}: {t['lord']}, lord of house {t['of_house']}, sits in house {t['in_house']}. "
                     f"{t['text']} Checks: {'; '.join(notes)}. It switches on in {t['lord']}'s dasha periods. "
                     f"Classical note: {t['classical_note']}")
    ry = rd.get("raj_yoga_teaching")
    if ry:
        lines.append("Raj yogas (teaching, TM_RAJ_YOGA): " + ry["text"])
        if not ry["found"]:
            lines.append("No raj yoga from the video's list is formed by the teaching's rules.")
        for t in ry["found"]:
            sp = (f" Spoiled in part by {', '.join(t['spoiled_by'])} (sitting with or aspecting it), so expect roughly "
                  "40 to 60 percent of the result." if t["spoiled_by"] else " No Mars, Saturn, Rahu or Ketu touches it.")
            rn = (f" Switched on now: {', '.join(t['running_now'])} period is running." if t["running_now"]
                  else f" Switches on in a {' or '.join(t['planets'])} period.")
            hm = "".join(f" {p} is also hemmed by {how} (papa kartari, TM_BAD_YOGAS), which the teaching says weakens it."
                         for p, how in t.get("hemmed", {}).items())
            lines.append(f"{t['name']} ({', '.join(t['planets'])}, house {t['house']}). " + (f"{t['note']} " if t["note"] else "") + f"{t['text']}{sp}{hm}{rn} "
                         f"To use it, work through house {t['house']} matters ({t['house_about']}).")
        for n in ry["near"]:
            lines.append("Not counted: " + n)
        lines.append("Classical note: " + ry["classical_note"])
    by = rd.get("bad_yoga_teaching")
    if by:
        lines.append("Difficult yogas (teaching, TM_BAD_YOGAS): " + by["text"])
        if not by["found"]:
            lines.append("None of the seven from the video is formed by the teaching's rules.")
        for t in by["found"]:
            rn = (f" Strongest now: {', '.join(t['running_now'])} period is running." if t["running_now"] else "")
            ez = f" {t['eased']}" if t["eased"] else ""
            lines.append(f"{t['name']}: {t['how']}. {t['text']}{ez}{rn}")
        lines.append("Classical note: " + by["classical_note"])
    gc = rd.get("guru_chandal_teaching")
    if gc:
        if gc["formed"]:
            run = (" Strongest now: Jupiter mahadasha with Rahu antardasha is running." if gc["peak"] else
                   f" Active now: {', '.join(gc['running'])} period is running." if gc["running"] else
                   " It works in Jupiter or Rahu periods.")
            lines.append(f"Guru-Chandal (teaching, TM_GURU_CHANDAL): formed, {gc['formed']}. {gc['text']}"
                         + (f" In this house: {gc['house_text']}" if gc["house_text"] else "") + run)
        else:
            lines.append("Guru-Chandal (teaching, TM_GURU_CHANDAL): not formed (Jupiter and Rahu neither share a house nor aspect each other).")
        if gc["nakshatra_form"]:
            lines.append("Guru-Chandal, nakshatra form named but not taught in the video: " + "; ".join(gc["nakshatra_form"]) + ".")
        if gc["links"]:
            lines.append("Jupiter's blessing (teaching, TM_GURU_CHANDAL): " + gc["links_text"] + " In this chart: "
                         + "; ".join(f"{p} {how}, so through your {who}" for p, who, how in gc["links"]) + ".")
        lines.append("Classical note: " + gc["classical_note"])
    nc = rd.get("node_combo_teaching")
    if nc:
        lines.append("Rahu and Ketu with planets (teaching, TM_NODE_COMBOS): " + nc["text"])
        for c in nc["combos"]:
            where = f"together in house {c['house']}" if c["how"] == "together" else f"in house {c['house']}, facing {c['node']}"
            lines.append(f"{c['planet']} and {c['node']} ({where}): {c['text']}")
        if not nc["combos"]:
            lines.append("No planet sits with or faces Rahu or Ketu.")
        fmt = lambda n: ", ".join(f"age {a}" + (f" ({y})" if y else "") for a, y in nc["ages"][n])
        lines.append(f"Rahu in house {nc['rahu_house']} disturbs house {nc['rahu_next']} ({HOUSE_MEANING[nc['rahu_next']]}); "
                     f"Ketu in house {nc['ketu_house']} disturbs house {nc['ketu_prev']} ({HOUSE_MEANING[nc['ketu_prev']]}). {nc['neighbour']}")
        lines.append(f"Rahu brings house {nc['rahu_house']} results at {fmt('Rahu')}; Ketu brings house {nc['ketu_house']} results at {fmt('Ketu')}. {nc['ages_text']}")
        lines.append("Classical note: " + nc["classical_note"])
    sc = rd.get("saturn_combo_teaching")
    if sc:
        lines.append("Saturn with other planets (teaching, TM_SATURN_COMBOS): " + sc["text"])
        for c in sc["combos"]:
            lines.append(f"Saturn and {c['planet']} ({c['how']}): {c['text']}")
        if not sc["combos"]:
            lines.append("No planet sits with Saturn or opposite it.")
        for h, ps in sorted(sc["crowded"].items()):
            lines.append(f"House {h} holds {len(ps)} planets ({', '.join(ps)}). {sc['crowded_text']}")
        lines.append("Classical note: " + sc["classical_note"])
    sd = rd.get("saturn_drishti_teaching")
    if sd:
        tone = {"harsh": "a harsh sign for Saturn", "calm": "a sign where Saturn is calm",
                "neutral": "a neutral sign"}[sd["tone"]]
        lines.append(f"Saturn's house and aspects (teaching, TM_SATURN_DRISHTI): Saturn in house {sd['house']}, "
                     f"{SIGNS[sd['sign']]}, {tone}. {sd['text']}")
        asp = "; ".join(f"house {a['house']}" + (f" ({', '.join(a['planets'])})" if a["planets"] else "")
                        for a in sd["aspects"])
        lines.append(f"Saturn's 3rd, 7th and 10th aspects fall on: {asp}.")
        if sd["tone"] == "harsh":
            lines.append("Taught remedy: " + sd["remedy"])
        lines.append("Limits: " + sd["limits"] + " Classical note: " + sd["classical_note"])
    ks = rd.get("kaal_sarp_teaching")
    if ks:
        if ks["form"] is None:
            lines.append("Kaal Sarp (teaching, TM_KAAL_SARP): not formed; planets sit on both sides of the Rahu-Ketu axis.")
        else:
            out = f" Outside the axis: {', '.join(ks['outside'])}." if ks["outside"] else ""
            lines.append(f"Kaal Sarp (teaching, TM_KAAL_SARP): {ks['form']} form, {ks['type']} type (Rahu in house "
                         f"{ks['rahu_house']}); the planets run {ks['direction']} through the zodiac.{out} {ks['type_text']}")
            lines.append(("Rahu is in a sign the teacher calls a blessing for this dosh: " if ks["blessing"]
                          else "Rahu is not in the signs the teacher calls a blessing (Taurus, Gemini, Virgo, Libra). ")
                         + (ks["blessing_text"] if ks["blessing"] else ks["caution"]))
            lines.append("Taught remedy: " + ks["remedy"])
        lines.append("Classical note: " + ks["classical_note"])
    nk = rd.get("nakshatra_teaching")
    if nk:
        m = nk["moon"]
        lines.append(f"Birth nakshatra (teaching, TM_NAKSHATRA_NATURE): Moon in {m['nakshatra']} pada {m['pada']} "
                     f"(Vimshottari lord {m['lord']}). {m['text']}")
        if m.get("deep"):
            dp = m["deep"]
            lines.append(f"In depth (teaching, TM_NAKSHATRA_DEEP): {dp['general']}")
            lines.append(f"For men: {dp['male']} For women: {dp['female']}")
            lines.append("Classical note: " + nk["deep_classical"])
        if nk["lagna"]:
            lg = nk["lagna"]
            lines.append(f"Lagna nakshatra: {lg['nakshatra']} pada {lg['pada']} (lord {lg['lord']}). The teacher reads the "
                         f"Moon's nakshatra; for the lagna's this is a secondary note: {lg['text']}")
            if lg.get("deep"):
                lines.append(f"Lagna nakshatra in depth (secondary): {lg['deep']['general']} For men: {lg['deep']['male']} "
                             f"For women: {lg['deep']['female']}")
        lines.append("Classical note: " + nk["classical_note"])
    tt = rd.get("tithi_teaching")
    if tt:
        lines.append(f"Birth tithi (teaching, TM_TITHI_NATURE): {tt['paksha']} {tt['name']} (tithi {tt['number']} of 30), "
                     f"deity in the teaching: {tt['deity']}. {tt['nature']}")
        lines.append("Watch for: " + tt["caution"])
        lines.append("Taught remedy: " + tt["remedy"])
        lines.append("Classical note: " + tt["classical_note"])
    mc = rd.get("moon_chart_teaching")
    if mc:
        sv = mc["self_view"]
        lines.append(f"Moon chart (teaching, TM_MOON_CHART): {mc['general']}")
        lines.append(f"Self-view, Moon in {sv['sign']} ({sv['lord']} sign): {sv['text']}" + (f" {sv['extra']}" if sv["extra"] else ""))
        su = mc["support"]
        for key, label, house in (("anapha", "Anapha yoga (12th from Moon, who catches you)", "12th"),
                                  ("sunapha", "Sunapha yoga (2nd from Moon, who supports you)", "2nd")):
            if su[key]:
                lines.append(f"{label}: " + "; ".join(f"{p}: {t}" for p, t in su[key]) + ".")
            else:
                lines.append(f"{label}: not formed; no counted planet in the {house} from the Moon.")
        sc = mc["security"]
        occ = f" Planets there: {', '.join(sc['occupants'])}." if sc["occupants"] else " The house is empty."
        lines.append(f"Security (9th from Moon, {sc['sign']}, lord {sc['lord']}): {sc['text']}{occ} "
                     f"In the lagna chart {sc['lord']} rules house(s) {', '.join(map(str, sc['lord_rules_houses']))} "
                     f"and sits in house {sc['lord_in_house']}, so those areas are where unease comes from and what to work on."
                     + (f" It sits with {', '.join(sc['long_unease'])}, which the teacher reads as long-lasting unease that needs remedies."
                        if sc["long_unease"] else ""))
        for t in mc["fulfilment"]:
            lines.append("Fulfilment (11th from Moon): " + t)
        parts = []
        for c in mc["career"]:
            d = f", but with {', '.join(c['delay'])} in the lagna chart, so the teacher says it may slip to the planet's second cycle" if c["delay"] else ""
            parts.append(f"{c['planet']} ({c['role']}, age {c['age']}, lagna house {c['lagna_house']}{d})")
        lines.append(f"Career change ages (10th from Moon, {mc['career_sign']}): " + "; ".join(parts) + ".")
        lines.append("Classical note: " + mc["classical_note"])
    al = rd.get("arudha_teaching")
    if al:
        how = (f"the count landed on house {al['count_landed']}, which the rule moves to house {al['house']}"
               if al["count_landed"] != al["house"] else f"the count lands on house {al['house']}")
        lines.append(f"Arudha Lagna, your public image (teaching, TM_ARUDHA_LAGNA): lagna lord {al['lagna_lord']} is in house "
                     f"{al['lord_house']}; counting the same again, {how} ({al['sign']}).")
        for pl in al["planets"]:
            lines.append(f"{pl['planet']} ({pl['how']}): {pl['text']}")
        lines.append("Classical note: " + al["classical_note"])
    ul = rd.get("upapada_teaching")
    if ul:
        how = (f"the count landed on house {ul['count_landed']}, which the rule moves to house {ul['house']}"
               if ul["count_landed"] != ul["house"] else f"the count lands on house {ul['house']}")
        lines.append(f"Upapada Lagna, the partner's nature (teaching, TM_UPAPADA): 12th lord {ul['twelfth_lord']} is in house "
                     f"{ul['lord_house']}; {how} ({ul['sign']}).")
        lines.append(ul["text"] if ul["text"] else f"The {ul['sign']} reading is not read yet. {ul['pending']}")
        if ul["house_text"]:
            lines.append(f"Upapada in house {ul['house']}: {ul['house_text']}")
        else:
            lines.append(f"The house {ul['house']} reading is not read yet. {ul['pending_houses']}")
        inf = []
        if ul["benefics"]:
            inf.append(f"softened by {', '.join(ul['benefics'])}")
        if ul["malefics"]:
            inf.append(f"touched by {', '.join(ul['malefics'])}, so the teacher would stress the care points")
        lines.append("Planets on the Upapada house: " + ("; ".join(inf) if inf else "none sit in or aspect it") + ".")
        lines.append("Classical note: " + ul["classical_note"])
    nb = rd.get("neech_bhang_teaching")
    if nb is not None:
        if not nb:
            lines.append("Neech Bhang (teaching, TM_NEECH_BHANG): no planet is debilitated in this chart.")
        for x in nb:
            head = (f"Neech Bhang (teaching, TM_NEECH_BHANG): {x['planet']} is debilitated in {x['sign']} (house {x['house']}). ")
            if x["met"]:
                head += "The debility is cancelled by condition " + "; condition ".join(x["met"]) + ". "
                head += f"Before the cancellation: {x['debilitated_text']} With it: {x['text']}"
            else:
                head += f"None of the three cancellations holds, so the teaching reads it as: {x['text']}"
            lines.append(head)
            cl = ("Classical check (Phaladeepika ch. 7): cancelled, " + ", ".join(x["classical"]) + "."
                  if x["classical"] else "Classical check (Phaladeepika ch. 7): no lord in a kendra from Lagna or Moon, so not cancelled classically.")
            lines.append(cl)
            if x["scholars"]:
                lines.append("Scholars' note: " + "; ".join(x["scholars"]) + ".")
    fl = rd.get("fourth_lord_teaching")
    if fl:
        lines.append(f"4th lord, where happiness lies (teaching, TM_FOURTH_LORD): {fl['lord']} rules the 4th and sits in house {fl['house']}.")
        lines.append(fl["text"] if fl["text"] else f"The house {fl['house']} reading is not read yet. {fl['pending']}")
        if fl["malefic_note"]:
            who = sorted(set(fl["malefics_on_4th"] + fl["malefics_aspecting_lord"]))
            lines.append(f"Malefics involved: {', '.join(who)}. {fl['malefic_note']}")
        else:
            lines.append("No malefic sits in or aspects the 4th, so the teaching reads this placement without the delay it describes.")
    el = rd.get("eleventh_lord_teaching")
    if el:
        lines.append(f"11th lord, gains and wishes (teaching, TM_ELEVENTH_LORD): {el['lord']} rules the 11th and sits in house {el['house']}.")
        lines.append(el["text"] if el["text"] else f"The house {el['house']} reading is not read yet. {el['pending']}")
    sl = rd.get("second_lord_teaching")
    if sl:
        lines.append(f"2nd lord, where money comes from (teaching, TM_SECOND_LORD): {sl['lord']} rules the 2nd and sits in house {sl['house']}"
                     + (f" ({sl['dignity']})." if sl["dignity"] else "."))
        lines.append(sl["text"])
        if sl["ninth_spoilers"]:
            lines.append(f"{', '.join(sl['ninth_spoilers'])} aspect the 9th, so the teaching's raj yoga here is weakened.")
    py = rd.get("panchang_yoga_teaching")
    if py:
        lines.append(f"Birth yoga of the panchang (teaching, TM_PANCHANG_YOGA): {py['name']} (yoga {py['number']} of 27)"
                     + (f", deity {py['deity']}." if py["deity"] else "."))
        if py["text"]:
            lines.append(py["text"])
        lines.append("Classical note: " + py["classical_note"])
    vt = rd.get("vara_teaching")
    if vt:
        lines.append(f"Birth weekday (teaching, TM_VARA_NATURE): {vt['vara']}, day lord {vt['day_lord']} in house {vt['house']}"
                     + (f" ({vt['dignity']})" if vt["dignity"] else "") + f"; state {vt['state']}" + (f", touched by {', '.join(vt['hit_by'])}." if vt["hit_by"] else "."))
        lines.append(vt["text"])
        if vt["work_check"]:
            lines.append("Work that suits this day lord: " + vt["work_check"] + ".")
        lines.append(vt["strength"])
        lines.extend(vt["notes"])
        en = ", ".join(vt["teaching_enemies"])
        lines.append(f"Day lord's enemies (teaching): {en}; classical natural enemies: {', '.join(vt['classical_enemies']) or 'none'}. " + vt["enemy_dasha"])
        for e in vt["enemy_periods_running"]:
            lines.append(f"Running now: {e['planet']} {e['level'].lower()} (an enemy of the day lord) until {e['ends']}; a period to pace yourself.")
        lines.append("Classical note: " + vt["classical_note"])
    kt = rd.get("karana_teaching")
    if kt:
        lines.append(f"Birth karana (teaching, TM_KARANA_NATURE): {kt['name']}" + (f", lord {kt['lord']}." if kt["lord"] else "."))
        lines.append(kt["text"])
        lines.append("Classical note: " + kt["classical_note"])
    dc = rd.get("d10_career_teaching")
    if dc:
        lines.append(f"Career, D1 with D10 (teaching, TM_D10_CAREER): D1 Saturn in house {dc['d1_saturn']['house']}, D10 Saturn in house {dc['d10_saturn']['house']}, D10 lagna {dc['d10_lagna_sign']}.")
        for nm, key in (("D1", "d1_saturn"), ("D10", "d10_saturn")):
            sat = dc[key]
            bits = []
            if sat["trine"]:
                bits.append("Saturn's trine holds " + ", ".join(sat["trine"]))
            if sat["second"]:
                bits.append("final verdict (2nd from Saturn): " + ", ".join(sat["second"]))
            if sat["tenth_aspect"]:
                bits.append("Saturn's 10th aspect falls on " + ", ".join(sat["tenth_aspect"]))
            lines.append(f"{nm}: " + ("; ".join(bits) if bits else "no planet in Saturn's trine or the house after it") + ".")
        for e in dc["d10_lagna"]:
            lines.append(f"D10 lagna {'holds' if e['sits'] else 'is ruled by'} {e['planet']}: {e['text']}"
                         + (f" Touched here by {', '.join(e['touched_by'])}." if e["touched_by"] else "")
                         + (f" Steadied by {', '.join(e['steadied_by'])}'s aspect." if e.get("steadied_by") else ""))
        lines.append(f"D10 10th lord {dc['d10_tenth_lord']['planet']} sits in D10 house {dc['d10_tenth_lord']['house']}.")
        if dc["raj_yoga"]:
            lines.append(dc["raj_yoga"])
        for p, w in dc["work_signature"]:
            lines.append(f"Work line from {p}: {w}.")
        lines.append(dc["general_rule"])
        lines.append("Classical note: " + dc["classical_note"])
    dm = rd.get("d9_marriage_teaching")
    if dm:
        lines.append(f"Marriage themes, D1 with D9 (teaching, TM_D9_MARRIAGE): D1 7th lord {dm['d1_seventh']['lord']} in house {dm['d1_seventh']['lord_house']}"
                     + (f", 7th house holds {', '.join(dm['d1_seventh']['occupants'])}" if dm["d1_seventh"]["occupants"] else "") + f"; D9 lagna {dm['d9_lagna_sign']}.")
        for e in dm["d9_lagna"]:
            lines.append(f"D9 lagna holds {e['planet']}: {e['text']}")
        if not dm["d9_lagna"]:
            lines.append("D9 lagna is empty, so its lord carries the theme.")
        if dm["saturn_rahu"]:
            lines.append(dm["saturn_rahu"])
        lo = dm["d9_lagna_lord"]
        lines.append(f"D9 lagna lord {lo['planet']} is in D9 house {lo['house']}"
                     + (" (6th, 8th or 12th from the lagna, so the teaching expects some challenges)" if lo["dusthana"] else "")
                     + (f"; aspected by {', '.join(lo['strained_by'])}, which adds strain" if lo["strained_by"] else "")
                     + ("; Jupiter's aspect protects the marriage" if lo["protected_by_jupiter"] else "") + ".")
        sv = dm["d9_seventh_lord"]
        lines.append(f"D9 7th lord {sv['planet']} is in D9 house {sv['house']}" + (", the 6th, 8th or 12th from the 7th, which the teaching reads as friction to work through." if sv["dusthana"] else "."))
        lines.append(dm["care"])
        lines.append("Classical note: " + dm["classical_note"])
    lk = rd.get("lalkitab_class_teaching")
    if lk:
        lines.append(f"Lal Kitab class rules (teaching, TM_LALKITAB_CLASS): the throne planet is {lk['king']}.")
        for h, occ in lk["planning"].items():
            if occ:
                lines.append(f"House {h}: " + ", ".join(f"{p} ({t})" for p, t in occ) + ".")
        lines.extend(lk["notes"])
        for c in lk["chalit_shifts"]:
            lines.append(f"{c['planet']} is in house {c['lagna_house']} of the lagna chart but house {c['chalit_house']} of the chalit, so it can give results of both; symptoms show which one is acting.")
        lines.append(lk["links"])
        lines.append(lk["relations"])
        lines.append(lk["remedy_caution"])
        lines.append("Classical note: " + lk["classical_note"])
    d = rd.get("dasha_teaching")
    if d:
        lines.append("Running dasha (teaching, TM_DASHA_METHOD):")
        for pr in d["periods"]:
            w = f", with {', '.join(pr['with'])}" if pr["with"] else ""
            lines.append(f"{pr['level']} {pr['planet']} (until {pr['ends']}): {pr['keywords']}; sits in house {pr['house']} "
                         f"({pr['house_about']}){w}; aspects houses {', '.join(map(str, pr['aspects']))}.")
        lines.append(d["text"] + (f" Taught pair reading: {d['pair']}" if d["pair"] else "")
                     + f" Classical note: {d['classical_note']}")
    for t in rd.get("transit_contacts", []):
        where = (f"in {t['natal']} from lagna ({t['sign']})" if t["natal"].startswith("house")
                 else f"over natal {t['natal']} in {t['sign']}")
        lines.append(f"Transit now (teaching, {t['rule']}): {t['transit']} {where}: {t['text']} "
                     f"Classical note: {t['classical_note']}")
    return "\n\n".join(lines)
