"""Shadbala, the six-fold strength of the seven planets (BPHS ch. 27).

Values in virupas (60 virupas = 1 rupa). Components that use a simplified
method are marked in METHOD_NOTES and in the output, so nothing is presented
as more exact than it is. Check against Jagannatha Hora before relying on it.
"""
from __future__ import annotations

import swisseph as swe

from . import core, vargas
from .constants import (EXALT_DEGREE, EXALTATION, MOOLATRIKONA, NATURAL_FRIENDS, NATURAL_NEUTRALS,
                        OWN_SIGNS, SEVEN, SIGN_LORD, VARA_LORD)

REQUIRED = {"Sun": 390, "Moon": 360, "Mars": 300, "Mercury": 420, "Jupiter": 390, "Venus": 330, "Saturn": 300}
NAISARGIKA = {"Sun": 60.0, "Moon": 51.43, "Venus": 42.85, "Jupiter": 34.28, "Mercury": 25.70,
              "Mars": 17.14, "Saturn": 8.57}
DIG_POINT = {"Jupiter": "asc", "Mercury": "asc", "Sun": "mc", "Mars": "mc",
             "Saturn": "desc", "Moon": "ic", "Venus": "ic"}
MEAN_SPEED = {"Mars": 0.524, "Mercury": 1.383, "Jupiter": 0.083, "Venus": 1.2, "Saturn": 0.034}
BENEFICS = {"Jupiter", "Venus", "Mercury", "Moon"}

METHOD_NOTES = {
    "chesta": "Mars to Saturn use the BPHS motion types (retrograde, stationary, slow, mean, fast), not the seeghrochcha formula",
    "abda_masa": "Year and month lords use the weekday of the Sun's entry into Aries and into its current sign (modern approximation of the ahargana method)",
    "yuddha": "Planetary war (yuddha bala) not yet computed; counted as 0",
    "paksha": "Mercury counted as a benefic regardless of association",
}


def _ang(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


# --------------------------------------------------------------- sthana bala

def uchcha(p: str, lon: float) -> float:
    debil = (EXALTATION[p] * 30 + EXALT_DEGREE[p] + 180) % 360
    return _ang(lon, debil) / 3


def compound_relation(p: str, lord: str, chart) -> str:
    if p == lord:
        return "own"
    nat = "friend" if lord in NATURAL_FRIENDS[p] else "neutral" if lord in NATURAL_NEUTRALS[p] else "enemy"
    h = (chart.bodies[lord].sign - chart.bodies[p].sign) % 12 + 1
    temp_friend = h in (2, 3, 4, 10, 11, 12)
    table = {("friend", True): "great friend", ("friend", False): "neutral",
             ("neutral", True): "friend", ("neutral", False): "enemy",
             ("enemy", True): "neutral", ("enemy", False): "great enemy"}
    return table[(nat, temp_friend)]


REL_POINTS = {"own": 30, "great friend": 22.5, "friend": 15, "neutral": 7.5, "enemy": 3.75, "great enemy": 1.875}


def saptavargaja(p: str, chart) -> float:
    lon = chart.bodies[p].lon
    total = 0.0
    for code in ("D1", "D2", "D3", "D7", "D9", "D12", "D30"):
        sign = vargas.VARGAS[code][0](lon)
        if code == "D1" and p in MOOLATRIKONA:
            s, a, b = MOOLATRIKONA[p]
            if sign == s and a <= lon % 30 < b:
                total += 45
                continue
        total += REL_POINTS[compound_relation(p, SIGN_LORD[sign], chart)]
    return total


def ojhayugma(p: str, lon: float) -> float:
    pts = 0.0
    for sign in (vargas.d1(lon), vargas.d9(lon)):
        odd = sign % 2 == 0
        if (p in ("Moon", "Venus") and not odd) or (p not in ("Moon", "Venus") and odd):
            pts += 15
    return pts


def kendradi(house: int) -> float:
    return 60 if house in (1, 4, 7, 10) else 30 if house in (2, 5, 8, 11) else 15


def drekkana(p: str, lon: float) -> float:
    dk = int((lon % 30) // 10)
    want = {"Sun": 0, "Mars": 0, "Jupiter": 0, "Mercury": 1, "Saturn": 1, "Moon": 2, "Venus": 2}[p]
    return 15 if dk == want else 0


# ----------------------------------------------------------------- dig bala

def dig(p: str, lon: float, asc: float, mc: float) -> float:
    point = {"asc": asc, "desc": asc + 180, "mc": mc, "ic": mc + 180}[DIG_POINT[p]]
    weakest = (point + 180) % 360
    return _ang(lon, weakest) / 3


# ----------------------------------------------------------------- kala bala

def _sun_ingress_before(jd: float, sign: int, s: core.Settings) -> float:
    """JD of the most recent entry of the Sun into `sign`."""
    t = jd
    while core.planet(t, "Sun", s).sign != sign or core.planet(t - 1, "Sun", s).sign == sign:
        t -= 1
        if jd - t > 400:
            break
    lo, hi = t - 1, t
    for _ in range(40):
        mid = (lo + hi) / 2
        if core.planet(mid, "Sun", s).sign == sign:
            hi = mid
        else:
            lo = mid
    return hi


def _weekday_lord(jd: float, lon: float) -> str:
    local = core.jd_to_utc(jd + lon / 360.0)  # local mean time date
    return VARA_LORD[(local.weekday() + 1) % 7]


def kala(chart, s: core.Settings) -> tuple[dict[str, dict[str, float]], dict]:
    from . import panchang
    jd = chart.jd
    place = chart.birth.place
    local_date = chart.birth.local.date()
    rise = panchang.sunrise(local_date, place, s)
    if jd < rise:  # born before sunrise: the Vedic day began the previous morning
        from datetime import timedelta
        rise = panchang.sunrise(local_date - timedelta(days=1), place, s)
    sset = panchang.sunset_after(rise, place, s)
    is_day = rise <= jd < sset
    weekday_sun0 = (core.jd_to_local(rise, place.tz).weekday() + 1) % 7
    vara_lord = VARA_LORD[weekday_sun0]
    hora_list = panchang.horas(rise, sset, rise + 1.0, weekday_sun0)
    hora_lord = next((l for l, a, b in hora_list if a <= jd < b), hora_list[-1][0])

    # Nathonnatha: hours from local midnight (local mean time)
    lmt_hours = ((jd + 0.5 + place.lon / 360.0) % 1.0) * 24
    from_midnight = min(lmt_hours, 24 - lmt_hours)  # 0 at midnight, 12 at noon
    # Tribhaga
    if is_day:
        third = int((jd - rise) / ((sset - rise) / 3))
        tri_lord = ["Mercury", "Sun", "Saturn"][min(third, 2)]
    else:
        nxt = rise + 1.0
        third = int((jd - sset) / ((nxt - sset) / 3))
        tri_lord = ["Moon", "Venus", "Mars"][min(max(third, 0), 2)]
    sun = chart.bodies["Sun"].lon
    abda_lord = _weekday_lord(_sun_ingress_before(jd, 0, s), place.lon)
    masa_lord = _weekday_lord(_sun_ingress_before(jd, chart.bodies["Sun"].sign, s), place.lon)
    elong = _ang(chart.bodies["Moon"].lon, sun)

    out = {}
    for p in SEVEN:
        d = {}
        if p == "Mercury":
            d["nathonnatha"] = 60.0
        elif p in ("Sun", "Jupiter", "Venus"):
            d["nathonnatha"] = 60 * from_midnight / 12
        else:
            d["nathonnatha"] = 60 - 60 * from_midnight / 12
        pb = elong / 3 if p in BENEFICS else (180 - elong) / 3
        d["paksha"] = pb * 2 if p == "Moon" else pb
        d["tribhaga"] = 60.0 if p in ("Jupiter", tri_lord) else 0.0
        d["abda"] = 15.0 if p == abda_lord else 0.0
        d["masa"] = 30.0 if p == masa_lord else 0.0
        d["vara"] = 45.0 if p == vara_lord else 0.0
        d["hora"] = 60.0 if p == hora_lord else 0.0
        xx, _ = swe.calc_ut(jd, core.SWE_IDS[p], swe.FLG_EQUATORIAL | (swe.FLG_SWIEPH if s.ephe_path else swe.FLG_MOSEPH))
        decl = xx[1]
        if p == "Mercury":
            ay = (24 + abs(decl)) * 60 / 48
        elif p in ("Moon", "Saturn"):
            ay = (24 - decl) * 60 / 48
        else:
            ay = (24 + decl) * 60 / 48
        d["ayana"] = ay * 2 if p == "Sun" else ay
        d["yuddha"] = 0.0
        out[p] = d
    info = {"vara_lord": vara_lord, "hora_lord": hora_lord, "abda_lord": abda_lord, "masa_lord": masa_lord,
            "tribhaga_lord": tri_lord, "day_birth": is_day}
    return out, info


# ---------------------------------------------------------------- chesta bala

def chesta(p: str, chart, kala_parts: dict) -> float:
    if p == "Sun":
        return kala_parts["Sun"]["ayana"]
    if p == "Moon":
        return kala_parts["Moon"]["paksha"] / 2
    v = chart.bodies[p].speed
    mean = MEAN_SPEED[p]
    if v < 0:
        return 60.0                      # vakra (retrograde)
    r = v / mean
    if r < 0.1:
        return 15.0                      # vikala (stationary)
    if r < 0.5:
        return 15.0                      # mandatara (very slow)
    if r < 0.9:
        return 30.0                      # manda (slow)
    if r <= 1.1:
        return 7.5                       # sama (mean)
    if r <= 1.5:
        return 45.0                      # chara (fast)
    return 30.0                          # atichara (very fast)


# ----------------------------------------------------------------- drik bala

def drishti_value(src: str, d: float) -> float:
    """BPHS aspect value (virupas) of a planet on a point `d` degrees ahead of it."""
    d %= 360
    if 30 <= d < 60:
        v = (d - 30) / 2
    elif 60 <= d < 90:
        v = d - 60 + 15
    elif 90 <= d < 120:
        v = (120 - d) / 2 + 30
    elif 120 <= d < 150:
        v = 150 - d
    elif 150 <= d < 180:
        v = (d - 150) * 2
    elif 180 <= d < 300:
        v = (300 - d) / 2
    else:
        v = 0.0
    if src == "Saturn" and (60 <= d < 90 or 270 <= d < 300):
        v += 45
    if src == "Jupiter" and (120 <= d < 150 or 240 <= d < 270):
        v += 30
    if src == "Mars" and (90 <= d < 120 or 210 <= d < 240):
        v += 15
    return v


def drik(p: str, chart) -> float:
    total = 0.0
    for q in SEVEN:
        if q == p:
            continue
        v = drishti_value(q, chart.bodies[p].lon - chart.bodies[q].lon)
        total += v if q in BENEFICS else -v
    return total / 4


# ------------------------------------------------------------------- totals

def shadbala(chart) -> dict:
    s = chart.settings
    _cusps, ascmc = swe.houses_ex(chart.jd, chart.birth.place.lat, chart.birth.place.lon, b"P", swe.FLG_SIDEREAL)
    asc, mc = ascmc[0] % 360, ascmc[1] % 360
    kparts, kinfo = kala(chart, s)
    rows = {}
    for p in SEVEN:
        lon = chart.bodies[p].lon
        sth = {"uchcha": uchcha(p, lon), "saptavargaja": saptavargaja(p, chart), "ojhayugma": ojhayugma(p, lon),
               "kendradi": kendradi(chart.house_of(p)), "drekkana": drekkana(p, lon)}
        comp = {
            "sthana": sum(sth.values()),
            "dig": dig(p, lon, asc, mc),
            "kala": sum(kparts[p].values()),
            "chesta": chesta(p, chart, kparts),
            "naisargika": NAISARGIKA[p],
            "drik": drik(p, chart),
        }
        total = sum(comp.values())
        rows[p] = {
            "total_rupas": round(total / 60, 2), "required_rupas": round(REQUIRED[p] / 60, 2),
            "ratio": round(total / REQUIRED[p], 2), "strong": total >= REQUIRED[p],
            "components_virupas": {k: round(v, 1) for k, v in comp.items()},
            "sthana_detail": {k: round(v, 1) for k, v in sth.items()},
            "kala_detail": {k: round(v, 1) for k, v in kparts[p].items()},
        }
    ranked = sorted(rows, key=lambda p: -rows[p]["ratio"])
    return {"planets": rows, "rank_by_ratio": ranked, "kala_lords": kinfo, "method_notes": METHOD_NOTES,
            "source": "BPHS ch. 27 (Shadbala); check against Jagannatha Hora"}
