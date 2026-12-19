"""Vimshottari dasha to five levels (BPHS ch. 46-53).

Levels: 1 Mahadasha, 2 Antardasha, 3 Pratyantardasha, 4 Sookshma, 5 Prana.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .constants import NAK_SPAN, VIMSHOTTARI_ORDER, VIMSHOTTARI_YEARS

LEVEL_NAMES = ["Mahadasha", "Antardasha", "Pratyantardasha", "Sookshma", "Prana"]
TOTAL = 120.0


@dataclass
class Period:
    lords: tuple[str, ...]
    start: datetime
    end: datetime

    @property
    def lord(self) -> str:
        return self.lords[-1]

    @property
    def level(self) -> int:
        return len(self.lords)

    @property
    def label(self) -> str:
        return "/".join(self.lords)

    def as_dict(self) -> dict:
        return {"level": LEVEL_NAMES[self.level - 1], "lords": self.label,
                "start": self.start.isoformat(timespec="minutes"),
                "end": self.end.isoformat(timespec="minutes"),
                "days": round((self.end - self.start).total_seconds() / 86400, 2)}


def _seq_from(lord: str) -> list[str]:
    i = VIMSHOTTARI_ORDER.index(lord)
    return VIMSHOTTARI_ORDER[i:] + VIMSHOTTARI_ORDER[:i]


def birth_balance(moon_lon: float) -> tuple[str, float]:
    """(Mahadasha lord at birth, fraction of it still to run)."""
    nak = int(moon_lon // NAK_SPAN) % 27
    lord = VIMSHOTTARI_ORDER[nak % 9]
    traversed = (moon_lon % NAK_SPAN) / NAK_SPAN
    return lord, 1.0 - traversed


def subperiods(parent: Period) -> list[Period]:
    span = parent.end - parent.start
    out, t = [], parent.start
    for lord in _seq_from(parent.lord):
        d = span * (VIMSHOTTARI_YEARS[lord] / TOTAL)
        out.append(Period(parent.lords + (lord,), t, t + d))
        t += d
    out[-1].end = parent.end
    return out


def mahadashas(moon_lon: float, birth_dt: datetime, year_days: float = 365.25, cycles: int = 1) -> list[Period]:
    lord, frac = birth_balance(moon_lon)
    seq = _seq_from(lord) * cycles
    years = timedelta(days=year_days)
    first_full = years * VIMSHOTTARI_YEARS[lord]
    start = birth_dt - first_full * (1 - frac)  # the period started before birth
    out = []
    for l in seq:
        d = years * VIMSHOTTARI_YEARS[l]
        out.append(Period((l,), start, start + d))
        start += d
    return out


def running(moon_lon: float, birth_dt: datetime, when: datetime, depth: int = 5,
            year_days: float = 365.25) -> list[Period]:
    """The chain of periods (Maha .. depth) running at `when`."""
    level = mahadashas(moon_lon, birth_dt, year_days, cycles=2)
    chain = []
    for _ in range(depth):
        cur = next((p for p in level if p.start <= when < p.end), None)
        if cur is None:
            break
        chain.append(cur)
        level = subperiods(cur)
    return chain


def periods_between(moon_lon: float, birth_dt: datetime, start: datetime, end: datetime,
                    depth: int = 3, year_days: float = 365.25) -> list[Period]:
    """All periods at exactly `depth` overlapping [start, end)."""
    level = [p for p in mahadashas(moon_lon, birth_dt, year_days, cycles=2) if p.end > start and p.start < end]
    for _ in range(depth - 1):
        level = [c for p in level for c in subperiods(p) if c.end > start and c.start < end]
    return level
