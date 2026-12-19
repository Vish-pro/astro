"""Lal Kitab chart (Pt. Roop Chand Joshi, 1939-1952).

Lal Kitab uses a fixed-sign chart: house 1 is always Aries, and each planet
keeps the house number it has from the Lagna in the birth chart.

Built: the chart and the planets' permanent houses (pakka ghar).
Not built, because the rules must come from the text itself and the books are
in copyright in India until the end of 2042: the 120-year varshphal table,
debts (rin), sleeping planets and houses, and remedies. Each needs its rule
written in our own words from a copy of the 1952 edition you trust.
"""
from __future__ import annotations

from .constants import PLANETS, SIGNS

# Permanent house of each planet, as commonly listed (verify against the 1952 edition).
PAKKA_GHAR = {"Sun": [1], "Moon": [4], "Mars": [3, 8], "Mercury": [7], "Jupiter": [2],
              "Venus": [7], "Saturn": [8], "Rahu": [12], "Ketu": [6]}


def chart(natal) -> dict:
    houses = {h: [] for h in range(1, 13)}
    for p in PLANETS:
        houses[natal.house_of(p)].append(p)
    rows = []
    for h in range(1, 13):
        rows.append({"house": h, "fixed_sign": SIGNS[h - 1], "planets": houses[h],
                     "pakka_ghar_of": [p for p, hs in PAKKA_GHAR.items() if h in hs]})
    in_own = [p for p in PLANETS if natal.house_of(p) in PAKKA_GHAR[p]]
    return {"system": "Lal Kitab", "houses": rows, "planets_in_pakka_ghar": in_own,
            "not_built": ["varshphal (120-year table)", "rin (debts)", "sleeping planets and houses", "remedies"],
            "source": "Lal Kitab (Pt. Roop Chand Joshi, 1952 ed.); pakka ghar list to be verified",
            "source_verified": False}
