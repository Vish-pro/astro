"""KP (Krishnamurti Paddhati) layer.

Settings KP uses by default: Krishnamurti ayanamsa, Placidus house cusps, true node.
- Star lord: Vimshottari lord of the nakshatra.
- Sub lord: each nakshatra (13°20') is split into 9 parts in Vimshottari order
  starting from the star lord, each part proportional to that lord's years / 120.
  Sub-sub lord: the same split applied inside the sub.
- Significators of a house (four levels, strongest first):
  A planets in the star of an occupant of the house, B occupants,
  C planets in the star of the cusp's sign lord, D the cusp's sign lord.
- Ruling planets at a moment: day lord, Moon's sign/star/sub lords, Lagna's sign/star/sub lords.
Source: K.S. Krishnamurti, KP Readers (method summary in our words). Not built: 1-249 horary numbers.
"""
from __future__ import annotations

from datetime import datetime

from . import core
from .constants import NAK_SPAN, NAKSHATRAS, PLANETS, SIGN_LORD, SIGNS, VIMSHOTTARI_ORDER, VIMSHOTTARI_YEARS

KP_SETTINGS = core.Settings(ayanamsa="kp", node="true")
DAY_LORD = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"]  # Sunday first


def _seq(lord: str) -> list[str]:
    i = VIMSHOTTARI_ORDER.index(lord)
    return VIMSHOTTARI_ORDER[i:] + VIMSHOTTARI_ORDER[:i]


def _split(start_lord: str, frac: float) -> tuple[str, float]:
    """Which Vimshottari part a fraction (0..1) falls in, and the fraction inside that part."""
    acc = 0.0
    for l in _seq(start_lord):
        w = VIMSHOTTARI_YEARS[l] / 120
        if frac < acc + w:
            return l, (frac - acc) / w
        acc += w
    l = _seq(start_lord)[-1]
    return l, 1.0


def lords(lon: float) -> dict:
    lon %= 360
    nak = int(lon // NAK_SPAN)
    star = VIMSHOTTARI_ORDER[nak % 9]
    sub, f = _split(star, (lon % NAK_SPAN) / NAK_SPAN)
    subsub, _ = _split(sub, f)
    return {"sign": SIGNS[int(lon // 30)], "sign_lord": SIGN_LORD[int(lon // 30)],
            "nakshatra": NAKSHATRAS[nak], "star_lord": star, "sub_lord": sub, "sub_sub_lord": subsub,
            "deg": core.fmt_deg(lon % 30)}


def kp_chart(birth: core.Birth) -> dict:
    jd = core.jd_ut(birth.utc)
    s = KP_SETTINGS
    bodies = core.planets(jd, s)
    cusps = core.bhava_cusps(jd, birth.place.lat, birth.place.lon, b"P", s)

    def house_of(lon):
        for i in range(12):
            a, b = cusps[i], cusps[(i + 1) % 12]
            if (lon - a) % 360 < (b - a) % 360:
                return i + 1
        return 12

    planets = {p: {**lords(b.lon), "house": house_of(b.lon), "retro": b.retro} for p, b in bodies.items()}
    cusp_rows = {i + 1: lords(c) for i, c in enumerate(cusps)}
    sig = {}
    for h in range(1, 13):
        occ = [p for p, r in planets.items() if r["house"] == h]
        owner = cusp_rows[h]["sign_lord"]
        a = [p for p, r in planets.items() if r["star_lord"] in occ]
        c = [p for p, r in planets.items() if r["star_lord"] == owner]
        sig[h] = {"A_in_star_of_occupants": a, "B_occupants": occ, "C_in_star_of_owner": c, "D_owner": [owner]}
    return {"settings": {"ayanamsa": "Krishnamurti", "ayanamsa_deg": round(core.ayanamsa(jd, s), 4),
                         "houses": "Placidus", "node": "true"},
            "planets": planets, "cusps": cusp_rows, "significators": sig}


def ruling_planets(when_local: datetime, place: core.Place) -> dict:
    b = core.Birth("now", when_local.replace(tzinfo=None), place)
    jd = core.jd_ut(b.utc)
    moon = core.planet(jd, "Moon", KP_SETTINGS)
    asc = core.ascendant(jd, place.lat, place.lon, KP_SETTINGS)
    m, l = lords(moon.lon), lords(asc)
    wd = (when_local.weekday() + 1) % 7  # Python Monday=0 -> Sunday=0 index
    rp = {"day_lord": DAY_LORD[wd], "moon_sign_lord": m["sign_lord"], "moon_star_lord": m["star_lord"],
          "moon_sub_lord": m["sub_lord"], "lagna_sign_lord": l["sign_lord"], "lagna_star_lord": l["star_lord"],
          "lagna_sub_lord": l["sub_lord"]}
    rp["set"] = sorted(set(rp.values()), key=PLANETS.index)
    rp["note"] = "Day lord changes at sunrise in KP; this uses the clock date."
    return rp
