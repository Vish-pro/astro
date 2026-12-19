"""Panchang for a date and place: sunrise/sunset, tithi, vara, nakshatra, yoga,
karana with end times, Rahu kaal, Yamaganda, Gulika kaal, and the 24 horas."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import swisseph as swe

from . import core
from .constants import (GULIKA_KAAL_PART, HORA_SEQUENCE, MOVABLE_KARANAS, NAK_SPAN, NAKSHATRAS,
                        RAHU_KAAL_PART, TITHIS, VARA, VARA_LORD, YAMAGANDA_PART, YOGAS)


def _sun_moon(jd: float, s: core.Settings) -> tuple[float, float]:
    return core.planet(jd, "Sun", s).lon, core.planet(jd, "Moon", s).lon


def _rise_set(jd_start: float, place: core.Place, which: int, s: core.Settings) -> float:
    flags = swe.FLG_SWIEPH if s.ephe_path else swe.FLG_MOSEPH
    res, tret = swe.rise_trans(jd_start, swe.SUN, which, (place.lon, place.lat, place.alt), 1013.25, 25.0, flags)
    if res != 0:
        raise ValueError("Sun does not rise/set at this place on this date")
    return tret[0]


def sunrise(d: date, place: core.Place, s: core.Settings = core.DEFAULT) -> float:
    midnight = datetime.combine(d, time(0, 0), tzinfo=ZoneInfo(place.tz))
    return _rise_set(core.jd_ut(midnight), place, swe.CALC_RISE, s)


def sunset_after(jd: float, place: core.Place, s: core.Settings = core.DEFAULT) -> float:
    return _rise_set(jd, place, swe.CALC_SET, s)


# --- angle functions and generic crossing search ---------------------------

def tithi_angle(jd, s): sun, moon = _sun_moon(jd, s); return (moon - sun) % 360
def yoga_angle(jd, s): sun, moon = _sun_moon(jd, s); return (moon + sun) % 360
def moon_angle(jd, s): return core.planet(jd, "Moon", s).lon


def _next_crossing(fn, jd: float, step: float, s: core.Settings, span: float = 3.0) -> float:
    """Time after jd when fn(jd) (an increasing angle mod 360) crosses the next multiple of `step`."""
    a0 = fn(jd, s)
    target = (int(a0 // step) + 1) * step
    def gap(t):
        return (fn(t, s) - target + 180) % 360 - 180
    lo, hi = jd, jd + 0.25
    while gap(hi) < 0 and hi < jd + span:
        lo, hi = hi, hi + 0.25
    for _ in range(50):
        mid = (lo + hi) / 2
        if gap(mid) < 0:
            lo = mid
        else:
            hi = mid
    return hi


def karana_name(k: int) -> str:
    """k = 0..59 half-tithi index from new moon."""
    if k == 0:
        return "Kimstughna"
    if k >= 57:
        return ["Shakuni", "Chatushpada", "Naga"][k - 57]
    return MOVABLE_KARANAS[(k - 1) % 7]


@dataclass
class Panchang:
    data: dict


def _part(rise: float, sset: float, n: int) -> tuple[float, float]:
    span = (sset - rise) / 8
    return rise + span * (n - 1), rise + span * n


def horas(rise: float, sset: float, next_rise: float, weekday_sun0: int) -> list[tuple[str, float, float]]:
    out = []
    lord = VARA_LORD[weekday_sun0]
    i = HORA_SEQUENCE.index(lord)
    day, night = (sset - rise) / 12, (next_rise - sset) / 12
    for n in range(24):
        start = rise + n * day if n < 12 else sset + (n - 12) * night
        end = start + (day if n < 12 else night)
        out.append((HORA_SEQUENCE[(i + n) % 7], start, end))
    return out


def panchang(d: date, place: core.Place, s: core.Settings = core.DEFAULT) -> dict:
    tz = place.tz
    rise = sunrise(d, place, s)
    sset = sunset_after(rise, place, s)
    next_rise = sunrise(date.fromordinal(d.toordinal() + 1), place, s)
    loc = lambda jd: core.jd_to_local(jd, tz).strftime("%Y-%m-%d %H:%M")

    weekday_sun0 = (d.weekday() + 1) % 7  # Python Monday=0 -> Sunday=0
    ta = tithi_angle(rise, s)
    tithi_no = int(ta // 12) + 1
    paksha = "Shukla" if tithi_no <= 15 else "Krishna"
    t_in_paksha = (tithi_no - 1) % 15
    tithi_name = ("Purnima" if tithi_no == 15 else "Amavasya" if tithi_no == 30 else TITHIS[t_in_paksha])
    moon = core.planet(rise, "Moon", s)
    yg = yoga_angle(rise, s)
    k = int(ta // 6)

    rk = _part(rise, sset, RAHU_KAAL_PART[weekday_sun0])
    ym = _part(rise, sset, YAMAGANDA_PART[weekday_sun0])
    gk = _part(rise, sset, GULIKA_KAAL_PART[weekday_sun0])

    return {
        "date": d.isoformat(), "place": place.name,
        "sunrise": loc(rise), "sunset": loc(sset), "next_sunrise": loc(next_rise),
        "vara": VARA[weekday_sun0], "day_lord": VARA_LORD[weekday_sun0],
        "tithi": {"number": tithi_no, "paksha": paksha, "name": tithi_name,
                  "ends": loc(_next_crossing(tithi_angle, rise, 12, s))},
        "nakshatra": {"name": NAKSHATRAS[moon.nakshatra], "index": moon.nakshatra, "pada": moon.pada,
                      "ends": loc(_next_crossing(moon_angle, rise, NAK_SPAN, s))},
        "yoga": {"name": YOGAS[int(yg // NAK_SPAN) % 27],
                 "ends": loc(_next_crossing(yoga_angle, rise, NAK_SPAN, s))},
        "karana": {"name": karana_name(k), "ends": loc(_next_crossing(tithi_angle, rise, 6, s))},
        "moon_sign": core.SIGNS[moon.sign],
        "rahu_kaal": [loc(rk[0]), loc(rk[1])],
        "yamaganda": [loc(ym[0]), loc(ym[1])],
        "gulika_kaal": [loc(gk[0]), loc(gk[1])],
        "horas": [{"lord": l, "start": loc(a), "end": loc(b)} for l, a, b in horas(rise, sset, next_rise, weekday_sun0)],
        "_jd": {"sunrise": rise, "sunset": sset, "next_sunrise": next_rise},
    }
