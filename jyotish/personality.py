"""Personality from three inputs combined: Mulank (day number), Moon sign and lagna (rising sign).

Rule based only (rules/personality.yaml). No mix of the 9 x 12 x 12 = 1,296 is written by hand:
each is built from base atoms per factor, pair rules between their rulers, numbers, elements and
houses, and a combiner that ranks lines per angle, merges agreements and turns opposite traits
into one blend line that says which part of the person shows which side.

Lines the app already shows elsewhere (lagna report, numerology page, Moon chart) are pulled in by
reference, so this reading cannot contradict them.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from itertools import product
from pathlib import Path

import yaml
from . import rulefile

from .constants import NATURAL_FRIENDS, NATURAL_NEUTRALS, SIGN_LORD, SIGNS

ROOT = Path(__file__).resolve().parent.parent / "rules"
FACTORS = ("lagna", "moon", "mulank")
MULANK_PLANET = {1: "Sun", 2: "Moon", 3: "Jupiter", 4: "Rahu", 5: "Mercury", 6: "Venus", 7: "Ketu",
                 8: "Saturn", 9: "Mars"}


@lru_cache(maxsize=None)
def _yaml(name: str) -> dict:
    return rulefile.load(ROOT / name)


def rules() -> dict:
    return _yaml("personality.yaml")


@lru_cache(maxsize=1)
def _moon_chart_rule() -> dict:
    return next(r for r in _yaml("reading_method.yaml")["rules"] if r["id"] == "TM_MOON_CHART")


def resolve(ref: str) -> str:
    """'report:lagna.Aries.personality' -> the text in rules/report.yaml at that path."""
    book, path = ref.split(":", 1)
    node = _yaml({"report": "report.yaml", "numerology": "numerology.yaml"}[book])
    for part in path.split("."):
        node = node[int(part)] if isinstance(node, list) else node[int(part) if part.isdigit() and int(part) in node else part]
    if not isinstance(node, str):
        raise ValueError(f"{ref} does not point to a line of text")
    return node


def mulank_of(born: date) -> int:
    n = born.day
    while n > 9:
        n = sum(int(c) for c in str(n))
    return n


# ------------------------------------------------------------------------- relations

def planet_relation(a: str, b: str) -> str:
    """How a sees b: friend / neutral / enemy (BPHS ch. 3). Sign lords only, so no nodes."""
    if b in NATURAL_FRIENDS[a]:
        return "friend"
    return "neutral" if b in NATURAL_NEUTRALS[a] else "enemy"


def number_relation(a: int, b: int) -> str:
    row = _yaml("numerology.yaml")["relations"][a]
    return "friend" if b in row["friend"] else "enemy" if b in row["enemy"] else "neutral"


def _element(sign: str) -> str:
    return next(e for e, ss in rules()["elements"]["signs"].items() if sign in ss)


# ------------------------------------------------------------------------- building blocks

def _atoms(factor: str, key, R: dict) -> list[dict]:
    label = {"lagna": f"{key} rising", "moon": f"Moon in {key}", "mulank": f"Mulank {key}"}[factor]
    out = []
    for i, a in enumerate(R[factor][key]):
        text = resolve(a["ref"]) if "ref" in a else a["t"]
        text = text if text.endswith((".", "!", "?")) else text + "."
        axes = [tuple(x.split(".")) for x in a.get("x", [])]
        out.append({"id": f"{factor}:{key}:{i}", "factor": factor, "angle": a["a"], "text": text,
                    "axes": axes, "from": [label], "source": [R["sources"][a["src"]]], "kind": "base",
                    "own": "ref" in a})
    if factor == "moon":
        mc = _moon_chart_rule()
        lord = SIGN_LORD[SIGNS.index(key)]
        sv = mc["self_view"].get(lord)
        if sv:
            extra = mc["sign_extra"].get(SIGNS.index(key) + 1)
            out.append({"id": f"moon:{key}:v33", "factor": "moon", "angle": "mind",
                        "text": f"How you see yourself ({lord} rules your Moon sign): {sv}" + (f" {extra}" if extra else ""),
                        "axes": [], "from": [label], "source": [R["sources"]["V33"]], "kind": "base",
                        "own": True})
    return out


def _pair_lines(mulank: int, moon: str, lagna: str | None, R: dict) -> list[dict]:
    """Pair rules. Without a rising sign only the number-against-Moon's-lord rule applies."""
    lines = []
    ml, mp = SIGN_LORD[SIGNS.index(moon)], MULANK_PLANET[mulank]
    ll = SIGN_LORD[SIGNS.index(lagna)] if lagna else None
    kw = R["planet_kw"]

    def add(angle, text, who, src, score):
        lines.append({"id": f"pair:{len(lines)}", "factor": "pair", "angle": angle, "text": text, "axes": [],
                      "from": who, "source": [R["sources"][s] for s in src], "kind": "pair", "score": score})

    if lagna is None:
        _number_with(mulank, mp, "moon", ml, R, add)
        return lines

    # all three rulers the same planet
    if mp == ml == ll:
        add("core", R["triple"]["all_same"].format(p=mp, kw=kw[mp]), ["number", "Moon", "rising sign"],
            ["BPHS3", "NUMREL"], 9)

    # Moon's lord x lagna lord
    L = R["lords"]
    if ml == ll:
        t, s = L["same"].format(a=ml, kwa=kw[ml]), 5
    else:
        ab, ba = planet_relation(ml, ll), planet_relation(ll, ml)
        if ab == ba == "friend":
            t, s = L["friends"], 4
        elif ab == ba == "enemy":
            t, s = L["enemies"], 4
        elif ab == ba == "neutral":
            t, s = L["neutral"], 2
        else:
            t, s = L["one_way"], 3
        t = t.format(a=ml, b=ll, kwa=kw[ml], kwb=kw[ll])
    add("core", t, ["Moon", "rising sign"], ["BPHS3"], s)

    # number against each lord
    for side, lord in (("moon", ml), ("lagna", ll)):
        _number_with(mulank, mp, side, lord, R, add)

    # Moon's house from lagna
    h = (SIGNS.index(moon) - SIGNS.index(lagna)) % 12 + 1
    add("mind", R["moon_house"][h], ["Moon", "rising sign"], ["HOUSES"], 3.5 if h in (1, 6, 8, 5, 9) else 2.5)

    # elements
    E = R["elements"]
    e1, e2 = _element(moon), _element(lagna)
    if e1 == e2:
        t = E["same"].format(e=e1)
    elif {e1, e2} == {"fire", "air"}:
        t = E["fire_air"]
    elif {e1, e2} == {"earth", "water"}:
        t = E["earth_water"]
    else:
        t = E["clash"].format(e1=e1, e2=e2)
    add("core", t, ["Moon", "rising sign"], ["ELEM"], 2)
    return lines


def _number_with(mulank: int, mp: str, side: str, lord: str, R: dict, add) -> None:
    N, kw = R["number_with"], R["planet_kw"]
    n = R["planet_number"][lord]
    if n == mulank:
        t, s = N["same"].format(m=mulank, p=lord, what=N["what"][side], kw=kw[lord]), 4
    else:
        rel = number_relation(mulank, n)
        t = N[rel].format(m=mulank, mp=mp, n=n, p=lord, what=N["what"][side], side=N["side"][side])
        s = {"friend": 2.5, "neutral": 1, "enemy": 3}[rel]
    add("work" if side == "lagna" else "mind", t, ["number", "Moon" if side == "moon" else "rising sign"],
        ["NUMREL"], s)


# ------------------------------------------------------------------------- combiner

def build(mulank: int, moon: str, lagna: str | None, per_angle: int | None = None,
          moon_nak: str | None = None, lagna_nak: str | None = None) -> dict:
    """The personality for one mix. Signs are names as in constants.SIGNS.
    lagna=None reads Mulank and Moon sign alone (the quick page, when the rising sign isn't known)."""
    if mulank not in range(1, 10) or moon not in SIGNS or (lagna is not None and lagna not in SIGNS):
        raise ValueError(f"bad inputs: mulank {mulank}, Moon {moon}, lagna {lagna}")
    from . import body
    if moon_nak is not None and moon_nak not in body.nakshatras_in_sign(moon):
        raise ValueError(f"{moon_nak} does not fall in {moon}")
    if lagna_nak is not None and (lagna is None or lagna_nak not in body.nakshatras_in_sign(lagna)):
        raise ValueError(f"{lagna_nak} does not fall in the rising sign {lagna}")
    R = rules()
    keep = per_angle or R["per_angle"]
    keys = {"lagna": lagna, "moon": moon, "mulank": mulank}
    factors = FACTORS if lagna else FACTORS[1:]
    atoms = [a for f in factors for a in _atoms(f, keys[f], R)]

    # which pole each factor holds on each axis
    poles: dict[str, dict[str, set[str]]] = {}
    for a in atoms:
        for ax, pole in a["axes"]:
            poles.setdefault(ax, {}).setdefault(pole, set()).add(a["factor"])

    # agreements (same pole from 2 or 3 factors) and clashes (opposite poles)
    labels = R["layers"]
    agreements, blends, clash_axes = [], [], set()
    for ax, by_pole in poles.items():
        if len(by_pole) > 1:
            clash_axes.add(ax)
            blends.append(_blend(ax, by_pole, keys, R))
            continue
        pole, who = next(iter(by_pole.items()))
        if len(who) >= 2:
            names = [labels[f]["label"] for f in FACTORS if f in who]
            tmpl = R["triple"]["agree_all" if len(who) == 3 else "agree_two"]
            how = _clauses(ax, {pole: who}, keys, R, lower=True)
            how = ", ".join(how[:-1]) + (" and " if len(how) > 1 else "") + how[-1]
            agreements.append({"id": f"agree:{ax}", "factor": "agree",
                               "angle": "watch_outs" if R["axes"][ax][pole].get("watch") else "core",
                               "text": tmpl.format(label=R["axes"][ax][pole]["label"].capitalize(), how=how),
                               "axes": [(ax, pole)], "from": names, "source": [], "kind": "agreement",
                               "score": 3 + 1.5 * len(who)})

    # score base atoms
    W, bonus = R["weights"], R["agree_bonus"]
    for a in atoms:
        s = W[a["angle"]][a["factor"]]
        for ax, pole in a["axes"]:
            if ax in clash_axes:
                continue
            s += bonus * (len(poles[ax][pole]) - 1)
        a["score"] = s

    # An atom on a clashing axis is never a plain line: the blend tells which side shows where.
    # Lines pulled from the lagna report, numerology page and Moon chart (own=True) are the app's
    # own words elsewhere, so they stay as they are and the blend spells out the other side.
    # A factor's line in its home angle stays too (the angle says which part of the person it is).
    home = {f: R["layers"][f]["home"] for f in factors}
    shown = [a for a in atoms if a["own"] or a["angle"] in home[a["factor"]]
             or not ({ax for ax, _ in a["axes"]} & clash_axes)]

    items = shown + _pair_lines(mulank, moon, lagna, R) + agreements + blends
    angles: dict[str, list[dict]] = {k: [] for k in R["angles"]}
    seen = set()
    for it in sorted(items, key=lambda x: -x["score"]):
        if it["text"] in seen:
            continue
        seen.add(it["text"])
        angles[it["angle"]].append(it)
    # the lagna report's own personality line always leads the core angle
    if lagna:
        lead = resolve(f"report:lagna.{lagna}.personality")
        angles["core"].sort(key=lambda x: (x["text"] != lead, -x["score"]))
    out = {k: [_public(x) for x in v[:keep if k != "core" else keep + 1]] for k, v in angles.items()}
    mp, ml = MULANK_PLANET[mulank], SIGN_LORD[SIGNS.index(moon)]
    ll = SIGN_LORD[SIGNS.index(lagna)] if lagna else None
    return {"inputs": {"mulank": mulank, "mulank_planet": mp, "moon_sign": moon, "moon_lord": ml,
                       "lagna": lagna, "lagna_lord": ll},
            "angles": out, "agreements": [_public(x) for x in agreements], "blends": [_public(x) for x in blends],
            "text": _text(out, R, mulank, moon, lagna),
            "body": body.read(moon_nak, lagna_nak, lagna) if moon_nak else None,
            "note": ("Built from rules: the lagna report, the numerology lines from his mulank videos, "
                     "Moon-sign natures and the Moon chart teaching. Guidance for reflection, not certainty.")}


def _clauses(ax: str, by_pole: dict[str, set[str]], keys: dict, R: dict, lower: bool = False) -> list[str]:
    """One clause per factor, in the order outside -> inside -> work."""
    A, L = R["axes"][ax], R["layers"]
    src = {"lagna": f"{keys['lagna']} rising", "moon": f"Moon in {keys['moon']}", "mulank": f"number {keys['mulank']}"}
    parts = []
    for f in FACTORS:
        pole = next((p for p, who in by_pole.items() if f in who), None)
        if pole:
            intro = L[f]["intro"]
            parts.append(f"{intro[0].lower() + intro[1:] if lower else intro} {A[pole][f]} ({src[f]})")
    return parts


def _blend(ax: str, by_pole: dict[str, set[str]], keys: dict, R: dict) -> dict:
    A, L = R["axes"][ax], R["layers"]
    parts = _clauses(ax, by_pole, keys, R)
    first, rest = parts[0], parts[1:]
    text = first[0].upper() + first[1:] + ", while " + "; and ".join(rest) + ". " + A["use"]
    who = sorted({f for s in by_pole.values() for f in s}, key=FACTORS.index)
    angle = "mind" if "moon" in who and "lagna" not in who else "work" if "lagna" not in who else "core"
    return {"id": f"blend:{ax}", "factor": "blend", "angle": angle, "text": text,
            "axes": [(ax, p) for p in by_pole], "from": [L[f]["label"] for f in who],
            "source": [], "kind": "blend", "score": 6 + len(who)}


def _public(x: dict) -> dict:
    return {"text": x["text"], "kind": x["kind"], "factor": x["factor"], "from": x["from"], "source": x["source"],
            "axes": [f"{ax}.{p}" for ax, p in x["axes"]], "score": round(x["score"], 2)}


def _text(angles: dict, R: dict, mulank: int, moon: str, lagna: str) -> str:
    lines = [f"Mulank {mulank}, Moon in {moon}" + (f", {lagna} rising." if lagna else ".")]
    for k, title in R["angles"].items():
        if angles[k]:
            lines.append(f"\n{title}")
            lines += [f"- {x['text']}" for x in angles[k]]
    return "\n".join(lines)


# ------------------------------------------------------------------------- entry points

def quick(born: date, moon: str, lagna: str | None = None, per_angle: int | None = None,
          moon_nak: str | None = None) -> dict:
    """The quick page: date of birth (for the Mulank) and Moon sign, rising sign and Moon's nakshatra if known."""
    return build(mulank_of(born), moon, lagna, per_angle, moon_nak=moon_nak)


def for_chart(chart, born: date, per_angle: int | None = None) -> dict:
    """Same lagna and Moon sign as the lagna report uses; mulank from the local birth date."""
    from .body import nakshatra_of
    return build(mulank_of(born), SIGNS[chart.moon_sign], SIGNS[chart.lagna_sign], per_angle,
                 moon_nak=nakshatra_of(chart.bodies["Moon"].lon), lagna_nak=nakshatra_of(chart.lagna))


def matrix():
    """Every mix, in order mulank, Moon sign, lagna."""
    for m, mo, la in product(range(1, 10), SIGNS, SIGNS):
        yield (m, mo, la), build(m, mo, la)


def write_matrix(path) -> int:
    """All 1,296 mixes as a CSV for review: one row per mix, one column per angle (lines joined by ' | ')."""
    import csv
    R = rules()
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["mulank", "moon_sign", "lagna", "agreements", "blends"] + list(R["angles"].values()))
        n = 0
        for (m, mo, la), r in matrix():
            w.writerow([m, mo, la, len(r["agreements"]), len(r["blends"])]
                       + [" | ".join(x["text"] for x in r["angles"][k]) for k in R["angles"]])
            n += 1
    return n
