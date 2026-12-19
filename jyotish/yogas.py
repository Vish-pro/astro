"""Yoga table. Each yoga lists its condition in plain words, the planets that
form it in this chart, and its source. Results are reported as present or not;
what a yoga promises still depends on the strength of the planets involved
(see shadbala), and the text says so.
"""
from __future__ import annotations

from . import aspects
from .constants import EXALTATION, OWN_SIGNS, SEVEN, SIGN_LORD

KENDRA, TRIKONA, DUSTHANA = (1, 4, 7, 10), (1, 5, 9), (6, 8, 12)


def _lord_of_house(chart, h: int) -> str:
    return SIGN_LORD[(chart.lagna_sign + h - 1) % 12]


def _associated(chart, a: str, b: str, node_aspects: bool) -> str | None:
    sa, sb = chart.bodies[a].sign, chart.bodies[b].sign
    if a == b:
        return None
    if sa == sb:
        return "conjunct"
    if SIGN_LORD[sa] == b and SIGN_LORD[sb] == a:
        return "sign exchange"
    ab = (sb - sa) % 12 + 1 in aspects.aspect_houses(a, node_aspects)
    ba = (sa - sb) % 12 + 1 in aspects.aspect_houses(b, node_aspects)
    if ab and ba:
        return "mutual aspect"
    return None


def find(chart) -> list[dict]:
    b = chart.bodies
    h = {p: chart.house_of(p) for p in b}
    moon = chart.moon_sign
    from_moon = {p: (b[p].sign - moon) % 12 + 1 for p in b}
    sun = b["Sun"].sign
    from_sun = {p: (b[p].sign - sun) % 12 + 1 for p in b}
    na = chart.settings.node_aspects
    out: list[dict] = []

    def add(name, involved, why, source, kind="classical", verified=False):
        out.append({"yoga": name, "planets": involved, "why": why, "source": source,
                    "kind": kind, "source_verified": verified})

    # Pancha Mahapurusha (BPHS ch. 75)
    for p, name in [("Mars", "Ruchaka"), ("Mercury", "Bhadra"), ("Jupiter", "Hamsa"),
                    ("Venus", "Malavya"), ("Saturn", "Sasa")]:
        sg = b[p].sign
        if h[p] in KENDRA and (sg in OWN_SIGNS[p] or sg == EXALTATION[p]):
            add(f"{name} (Pancha Mahapurusha)", [p], f"{p} in own or exaltation sign in house {h[p]}, a kendra",
                "BPHS ch. 75")

    if from_moon["Jupiter"] in KENDRA:
        add("Gajakesari", ["Jupiter", "Moon"], f"Jupiter in house {from_moon['Jupiter']} from the Moon",
            "BPHS ch. 36; Phaladeepika ch. 6")
    if b["Sun"].sign == b["Mercury"].sign:
        add("Budha-Aditya", ["Sun", "Mercury"], "Sun and Mercury in the same sign", "popular texts; verify",
            kind="popular")
    if b["Moon"].sign == b["Mars"].sign:
        add("Chandra-Mangala", ["Moon", "Mars"], "Moon and Mars in the same sign", "Phaladeepika ch. 6")

    # Lunar yogas (Brihat Jataka ch. 13; BPHS ch. 37)
    others = [p for p in SEVEN if p not in ("Sun", "Moon")]
    second = [p for p in others if from_moon[p] == 2]
    twelfth = [p for p in others if from_moon[p] == 12]
    if second and twelfth:
        add("Durudhara", second + twelfth, "planets in both the 2nd and 12th from the Moon", "Brihat Jataka ch. 13")
    elif second:
        add("Sunapha", second, "planets in the 2nd from the Moon", "Brihat Jataka ch. 13")
    elif twelfth:
        add("Anapha", twelfth, "planets in the 12th from the Moon", "Brihat Jataka ch. 13")
    else:
        cancel = [p for p in others if h[p] in KENDRA or from_moon[p] in KENDRA]
        add("Kemadruma" + (" (cancelled)" if cancel else ""), ["Moon"] + cancel,
            "no planet in the 2nd or 12th from the Moon" +
            (f"; cancelled by {', '.join(cancel)} in a kendra" if cancel else ""),
            "Brihat Jataka ch. 13; cancellation per Phaladeepika ch. 6")

    # Solar yogas (BPHS ch. 38)
    s_others = [p for p in SEVEN if p not in ("Sun", "Moon")]
    s2 = [p for p in s_others if from_sun[p] == 2]
    s12 = [p for p in s_others if from_sun[p] == 12]
    if s2 and s12:
        add("Ubhayachari", s2 + s12, "planets in both the 2nd and 12th from the Sun", "BPHS ch. 38")
    elif s2:
        add("Vesi", s2, "planets in the 2nd from the Sun", "BPHS ch. 38")
    elif s12:
        add("Vasi", s12, "planets in the 12th from the Sun", "BPHS ch. 38")

    adhi = [p for p in ("Mercury", "Jupiter", "Venus") if from_moon[p] in (6, 7, 8)]
    if adhi:
        add("Adhi" + (" (full)" if len(adhi) == 3 else " (partial)"), adhi,
            "benefics in the 6th, 7th or 8th from the Moon", "Brihat Jataka ch. 13; Phaladeepika ch. 6")
    amala = [p for p in ("Mercury", "Jupiter", "Venus") if h[p] == 10 or from_moon[p] == 10]
    if amala:
        add("Amala", amala, "a benefic in the 10th from Lagna or Moon", "Phaladeepika ch. 6")
    if (b["Moon"].sign - b["Jupiter"].sign) % 12 + 1 in (6, 8, 12):
        add("Shakata", ["Moon", "Jupiter"], "Moon in the 6th, 8th or 12th from Jupiter",
            "Phaladeepika ch. 6", )

    # Raja, Dhana, Viparita (BPHS ch. 39-43)
    kendra_l = {_lord_of_house(chart, x) for x in (4, 7, 10)}
    trikona_l = {_lord_of_house(chart, x) for x in (1, 5, 9)}
    for p in kendra_l & {_lord_of_house(chart, x) for x in (5, 9)}:
        if p in SEVEN:
            add("Yogakaraka planet", [p], f"{p} rules both a kendra and a trikona", "BPHS ch. 34")
    seen = set()
    for k in kendra_l:
        for t in trikona_l:
            if k == t or (t, k) in seen or k not in SEVEN or t not in SEVEN:
                continue
            how = _associated(chart, k, t, na)
            if how:
                seen.add((k, t))
                add("Raja yoga (Parashari)", [k, t], f"kendra lord {k} and trikona lord {t}: {how}", "BPHS ch. 39")
    wealth = {_lord_of_house(chart, x) for x in (2, 11)}
    for a in wealth:
        for t in trikona_l | {_lord_of_house(chart, 1)}:
            if a != t and a in SEVEN and t in SEVEN:
                how = _associated(chart, a, t, na)
                if how:
                    add("Dhana yoga", [a, t], f"wealth lord {a} and {t}: {how}", "BPHS ch. 41")
    for x, name in [(6, "Harsha"), (8, "Sarala"), (12, "Vimala")]:
        lord = _lord_of_house(chart, x)
        if h[lord] in DUSTHANA:
            add(f"Viparita Raja ({name})", [lord], f"lord of house {x} sits in house {h[lord]}", "BPHS ch. 42; Phaladeepika ch. 6")

    for i, p in enumerate(SEVEN):
        for q in SEVEN[i + 1:]:
            if SIGN_LORD[b[p].sign] == q and SIGN_LORD[b[q].sign] == p:
                add("Parivartana (sign exchange)", [p, q], f"{p} and {q} in each other's signs", "Phaladeepika ch. 6")

    for p in SEVEN:
        if b[p].sign == (EXALTATION[p] + 6) % 12:
            deb_lord = SIGN_LORD[b[p].sign]
            ex_lord = SIGN_LORD[EXALTATION[p]]
            cancel = [x for x in {deb_lord, ex_lord} if h[x] in KENDRA or from_moon[x] in KENDRA]
            if cancel:
                add("Neecha Bhanga", [p] + cancel,
                    f"{p} is debilitated, but {', '.join(cancel)} (lord of its debilitation or exaltation sign) is in a kendra from Lagna or Moon",
                    "Phaladeepika ch. 7")

    if b["Jupiter"].sign in (b["Rahu"].sign, b["Ketu"].sign):
        add("Guru-Chandala", ["Jupiter", "Rahu" if b["Jupiter"].sign == b["Rahu"].sign else "Ketu"],
            "Jupiter with a node", "later texts; verify", kind="popular")
    for lum in ("Sun", "Moon"):
        for node in ("Rahu", "Ketu"):
            if b[lum].sign == b[node].sign:
                add("Grahana", [lum, node], f"{lum} with {node}", "later texts; verify", kind="popular")
    r = b["Rahu"].lon
    side = [((b[p].lon - r) % 360) < 180 for p in SEVEN]
    if all(side) or not any(side):
        add("Kala Sarpa", ["Rahu", "Ketu"], "all seven planets on one side of the Rahu-Ketu axis",
            "modern; not in BPHS", kind="modern")

    sar = [p for p in ("Jupiter", "Venus", "Mercury") if h[p] in KENDRA + TRIKONA + (2,)]
    if len(sar) == 3:
        add("Saraswati", sar, "Jupiter, Venus and Mercury in kendras, trikonas or the 2nd", "Phaladeepika ch. 6")
    return out
