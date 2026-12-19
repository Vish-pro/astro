"""Offline birth-place lookup: type a town name, get latitude, longitude and time zone.

Data: data/places.tsv.gz, built from GeoNames (geonames.org, CC BY 4.0) by
tools/build_places.py. About 235,000 towns of 500+ people. No internet needed.
"""
from __future__ import annotations

import difflib
import gzip
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "places.tsv.gz"

COUNTRY_WORDS = {"india": "IN", "bharat": "IN", "usa": "US", "us": "US", "united states": "US",
                 "uk": "GB", "united kingdom": "GB", "england": "GB", "uae": "AE", "dubai": "AE",
                 "nepal": "NP", "sri lanka": "LK", "singapore": "SG", "canada": "CA", "australia": "AU",
                 "germany": "DE", "oman": "OM", "qatar": "QA", "kuwait": "KW", "saudi arabia": "SA"}

# GeoNames admin1 codes for Indian states, so "Puttur, Karnataka" style input works.
IN_STATES = {"andaman and nicobar": "01", "andhra pradesh": "02", "assam": "03", "chandigarh": "05",
             "delhi": "07", "gujarat": "09", "haryana": "10", "himachal pradesh": "11",
             "jammu and kashmir": "12", "kerala": "13", "lakshadweep": "14", "maharashtra": "16",
             "manipur": "17", "meghalaya": "18", "karnataka": "19", "nagaland": "20", "odisha": "21",
             "orissa": "21", "puducherry": "22", "punjab": "23", "rajasthan": "24", "tamil nadu": "25",
             "tripura": "26", "west bengal": "28", "sikkim": "29", "arunachal pradesh": "30",
             "mizoram": "31", "goa": "33", "bihar": "34", "madhya pradesh": "35", "uttar pradesh": "36",
             "chhattisgarh": "37", "jharkhand": "38", "uttarakhand": "39", "telangana": "40"}
IN_STATE_NAMES = {}
for _k, _v in IN_STATES.items():
    IN_STATE_NAMES.setdefault(_v, _k.title().replace(" And ", " and "))


@dataclass(frozen=True)
class PlaceHit:
    name: str
    lat: float
    lon: float
    tz: str
    country: str
    admin1: str
    population: int

    def label(self) -> str:
        where = IN_STATE_NAMES.get(self.admin1, "India") if self.country == "IN" else self.country
        return f"{self.name}, {where} ({self.lat:.2f}, {self.lon:.2f}, {self.tz})"


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(s.lower().replace(".", " ").replace("-", " ").split())


@lru_cache(maxsize=1)
def _index() -> tuple[dict[str, list[PlaceHit]], list[str]]:
    idx: dict[str, list[PlaceHit]] = {}
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            name, asc, alts, lat, lon, tz, cc, a1, pop = line.rstrip("\n").split("\t")
            hit = PlaceHit(name, float(lat), float(lon), tz, cc, a1, int(pop or 0))
            for key in {fold(name), fold(asc), *(fold(a) for a in alts.split("|") if a)}:
                if key:
                    idx.setdefault(key, []).append(hit)
    return idx, sorted(idx)


def _filters(parts: list[str]) -> tuple[str | None, str | None]:
    cc = a1 = None
    for p in parts:
        k = fold(p)
        if k in IN_STATES:
            cc, a1 = "IN", IN_STATES[k]
        elif k in COUNTRY_WORDS:
            cc = COUNTRY_WORDS[k]
        elif len(k) == 2:
            cc = k.upper()
    return cc, a1


def find(text: str, limit: int = 5) -> list[PlaceHit]:
    """Matches for 'Town', 'Town, State' or 'Town, Country', largest first. India first on ties."""
    parts = [p for p in text.split(",") if p.strip()]
    if not parts:
        return []
    idx, _ = _index()
    cc, a1 = _filters(parts[1:])
    hits = list({h: None for h in idx.get(fold(parts[0]), [])})
    if cc:
        hits = [h for h in hits if h.country == cc] or hits
    if a1:
        hits = [h for h in hits if h.admin1 == a1] or hits
    key = fold(parts[0])

    def score(h: PlaceHit) -> float:  # own name beats a spelling variant; India gets a small edge
        return (h.population + 1) * (5 if fold(h.name) == key else 1) * (3 if h.country == "IN" else 1)
    hits.sort(key=score, reverse=True)
    return hits[:limit]


def suggest(text: str, n: int = 5) -> list[str]:
    _, keys = _index()
    return difflib.get_close_matches(fold(text.split(",")[0]), keys, n=n, cutoff=0.8)


def resolve(text: str) -> tuple[PlaceHit, list[PlaceHit]]:
    """Best match plus the other candidates. Raises LookupError with suggestions if none."""
    hits = find(text)
    if not hits:
        sug = suggest(text)
        raise LookupError(f"No town called '{text}' in the place list."
                          + (f" Did you mean: {', '.join(sug)}?" if sug else "")
                          + " You can also give --lat, --lon and --tz.")
    return hits[0], hits[1:]
