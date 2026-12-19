"""Astronomy core: time, ayanamsa, planet positions, ascendant.

Uses the Swiss Ephemeris (pyswisseph). With no ephemeris files present it
uses its built-in Moshier ephemeris, which Astrodienst describes as covering
1200-2400 CE without extra files. Licence: AGPL for personal use; buy the
Swiss Ephemeris Professional License before any public release.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import swisseph as swe

from .constants import NAK_LORD, NAK_SPAN, NAKSHATRAS, PLANETS, SIGNS

AYANAMSAS = {
    "lahiri": swe.SIDM_LAHIRI,
    "raman": swe.SIDM_RAMAN,
    "kp": swe.SIDM_KRISHNAMURTI,
    "true_chitra": swe.SIDM_TRUE_CITRA,
    "yukteshwar": swe.SIDM_YUKTESHWAR,
}
SWE_IDS = {"Sun": swe.SUN, "Moon": swe.MOON, "Mars": swe.MARS, "Mercury": swe.MERCURY,
           "Jupiter": swe.JUPITER, "Venus": swe.VENUS, "Saturn": swe.SATURN}


@dataclass(frozen=True)
class Settings:
    ayanamsa: str = "lahiri"
    node: str = "mean"          # "mean" or "true"
    node_aspects: bool = True   # Rahu/Ketu 5th and 9th aspects
    year_days: float = 365.25   # dasha year length
    ephe_path: str | None = None


DEFAULT = Settings()


def _flags(s: Settings) -> int:
    base = swe.FLG_SPEED | swe.FLG_SIDEREAL
    return base | (swe.FLG_SWIEPH if s.ephe_path else swe.FLG_MOSEPH)


def setup(s: Settings = DEFAULT) -> None:
    if s.ephe_path:
        swe.set_ephe_path(s.ephe_path)
    swe.set_sid_mode(AYANAMSAS[s.ayanamsa], 0, 0)


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    tz: str = "Asia/Kolkata"
    alt: float = 0.0


@dataclass(frozen=True)
class Birth:
    name: str
    local: datetime  # naive local clock time
    place: Place

    @property
    def utc(self) -> datetime:
        return to_utc(self.local, self.place.tz)


def to_utc(local: datetime, tz: str) -> datetime:
    """Local clock time -> UTC using the IANA database (handles pre-1955 Indian zones)."""
    if local.tzinfo is None:
        local = local.replace(tzinfo=ZoneInfo(tz))
    return local.astimezone(timezone.utc)


def jd_ut(dt_utc: datetime) -> float:
    dt_utc = dt_utc.astimezone(timezone.utc)
    h = dt_utc.hour + dt_utc.minute / 60 + (dt_utc.second + dt_utc.microsecond / 1e6) / 3600
    return swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, h)


def jd_to_utc(jd: float) -> datetime:
    y, m, d, h = swe.revjul(jd)
    return datetime(y, m, d, tzinfo=timezone.utc) + timedelta(hours=h)


def jd_to_local(jd: float, tz: str) -> datetime:
    return jd_to_utc(jd).astimezone(ZoneInfo(tz))


def ayanamsa(jd: float, s: Settings = DEFAULT) -> float:
    setup(s)
    return swe.get_ayanamsa_ut(jd)


@dataclass
class Body:
    name: str
    lon: float       # sidereal longitude 0..360
    speed: float     # deg/day
    lat: float = 0.0

    @property
    def sign(self) -> int:
        return int(self.lon // 30) % 12

    @property
    def deg(self) -> float:
        return self.lon % 30

    @property
    def retro(self) -> bool:
        return self.speed < 0 and self.name not in ("Rahu", "Ketu")

    @property
    def nakshatra(self) -> int:
        return int(self.lon // NAK_SPAN) % 27

    @property
    def pada(self) -> int:
        return int((self.lon % NAK_SPAN) // (NAK_SPAN / 4)) + 1

    def describe(self) -> dict:
        return {
            "planet": self.name, "lon": round(self.lon, 4), "sign": SIGNS[self.sign],
            "deg": fmt_deg(self.deg), "nakshatra": NAKSHATRAS[self.nakshatra],
            "pada": self.pada, "nak_lord": NAK_LORD[self.nakshatra],
            "retro": self.retro, "speed": round(self.speed, 4),
        }


def fmt_deg(d: float) -> str:
    deg = int(d)
    m_full = (d - deg) * 60
    m = int(m_full)
    sec = int(round((m_full - m) * 60))
    if sec == 60:
        m, sec = m + 1, 0
    if m == 60:
        deg, m = deg + 1, 0
    return f"{deg:02d}°{m:02d}'{sec:02d}\""


def planet(jd: float, name: str, s: Settings = DEFAULT) -> Body:
    setup(s)
    if name in SWE_IDS:
        xx, _ = swe.calc_ut(jd, SWE_IDS[name], _flags(s))
        return Body(name, xx[0] % 360, xx[3], xx[1])
    node_id = swe.MEAN_NODE if s.node == "mean" else swe.TRUE_NODE
    xx, _ = swe.calc_ut(jd, node_id, _flags(s))
    if name == "Rahu":
        return Body("Rahu", xx[0] % 360, xx[3])
    if name == "Ketu":
        return Body("Ketu", (xx[0] + 180) % 360, xx[3])
    raise ValueError(name)


def planets(jd: float, s: Settings = DEFAULT, names=PLANETS) -> dict[str, Body]:
    return {n: planet(jd, n, s) for n in names}


def ascendant(jd: float, lat: float, lon: float, s: Settings = DEFAULT) -> float:
    """Sidereal ascendant longitude."""
    setup(s)
    _cusps, ascmc = swe.houses_ex(jd, lat, lon, b"P", swe.FLG_SIDEREAL)
    return ascmc[0] % 360


def bhava_cusps(jd: float, lat: float, lon: float, system: bytes = b"P", s: Settings = DEFAULT) -> list[float]:
    """Sidereal house cusps for systems other than whole sign (Placidus for KP, 'O' Porphyry ~ Sripati)."""
    setup(s)
    cusps, _ = swe.houses_ex(jd, lat, lon, system, swe.FLG_SIDEREAL)
    return [c % 360 for c in cusps[:12]]


@dataclass
class Chart:
    birth: Birth
    jd: float
    settings: Settings
    ayanamsa: float
    lagna: float
    bodies: dict[str, Body] = field(default_factory=dict)

    @property
    def lagna_sign(self) -> int:
        return int(self.lagna // 30)

    def house_of(self, name: str) -> int:
        """Whole-sign house (1-12) from Lagna."""
        return (self.bodies[name].sign - self.lagna_sign) % 12 + 1

    def house_from(self, name: str, ref_sign: int) -> int:
        return (self.bodies[name].sign - ref_sign) % 12 + 1

    @property
    def moon_sign(self) -> int:
        return self.bodies["Moon"].sign


def natal_chart(b: Birth, s: Settings = DEFAULT) -> Chart:
    jd = jd_ut(b.utc)
    return Chart(b, jd, s, ayanamsa(jd, s), ascendant(jd, b.place.lat, b.place.lon, s), planets(jd, s))


def sign_of(lon: float) -> int:
    return int(lon // 30) % 12
