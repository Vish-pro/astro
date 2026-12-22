"""Saved birth profiles: kept on the phone, and sent to the owner's Google Sheet only on consent.

The sheet side is an append-only Google Apps Script web app (docs/SHEET_SETUP.md). Its URL is
written into astro_config.py at build time from a GitHub secret, never committed. The script
can only add rows; it has no way to read them back, so the URL being inside the APK exposes
nothing that is already in the sheet.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date

try:  # written by the build from a repository secret; empty in the public repo
    from astro_config import SHEET_URL as _URL
except Exception:  # pragma: no cover - missing file means the feature is off
    _URL = ""

SHEET_URL = _URL if re.fullmatch(r"https://script\.google\.com/macros/s/[A-Za-z0-9_-]{20,}/exec", _URL or "") else ""
MAX_PROFILES = 30


@dataclass
class Profile:
    name: str
    born: str  # YYYY-MM-DD
    time_hm: str  # HH:MM, 24-hour
    place: str
    lat: float
    lon: float
    tz: str
    country: str = ""
    admin1: str = ""
    sent: bool = False
    queued: bool = False  # the person ticked the box; still to be sent

    @property
    def key(self) -> tuple:
        return (self.name.strip().lower(), self.born, self.time_hm, round(self.lat, 2), round(self.lon, 2))

    def label(self) -> str:
        who = self.name.strip() or "No name"
        return who

    def detail(self) -> str:
        d = date.fromisoformat(self.born)
        h, m = map(int, self.time_hm.split(":"))
        ampm = f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"
        return f"{d:%d %b %Y} · {ampm} · {self.place}"


class Store:
    """A small JSON file of profiles in the app's own private folder."""

    def __init__(self, folder: str):
        self.path = os.path.join(folder, "profiles.json")
        self.items: list[Profile] = []
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self.items = [Profile(**{k: v for k, v in r.items() if k in Profile.__dataclass_fields__})
                          for r in raw if isinstance(r, dict)]
        except (OSError, ValueError, TypeError):
            self.items = []

    def save(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump([asdict(p) for p in self.items], f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def add(self, p: Profile) -> Profile:
        """Keep p, newest first; an identical earlier entry is replaced (keeping its sent mark)."""
        old = next((x for x in self.items if x.key == p.key), None)
        if old:
            p.sent = p.sent or old.sent
            self.items.remove(old)
        self.items.insert(0, p)
        del self.items[MAX_PROFILES:]
        self.save()
        return p

    def remove(self, p: Profile) -> None:
        self.items = [x for x in self.items if x.key != p.key]
        self.save()

    def clear(self) -> None:
        self.items = []
        self.save()


def from_person(name: str, born: date, time_hm: str, hit) -> Profile:
    return Profile(name=(name or "").strip()[:60], born=born.isoformat(), time_hm=time_hm, place=hit.name,
                   lat=float(hit.lat), lon=float(hit.lon), tz=hit.tz, country=getattr(hit, "country", ""),
                   admin1=getattr(hit, "admin1", ""))


def payload(p: Profile, version: str) -> dict:
    """Only what the sheet keeps: name, date, time, place (with its coordinates and zone), version."""
    return {"name": p.name, "born": p.born, "time": p.time_hm, "place": p.place, "lat": round(p.lat, 4),
            "lon": round(p.lon, 4), "tz": p.tz, "version": version}


def _context() -> ssl.SSLContext:
    try:
        import certifi  # Android has no system certificate file that Python can read
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def send(p: Profile, version: str, url: str | None = None, timeout: float = 20) -> tuple[bool, str]:
    """Post one profile to the sheet. Returns (ok, message). Never raises."""
    url = url if url is not None else SHEET_URL
    if not url:
        return False, "Saving to the sheet is not set up in this build."
    body = json.dumps(payload(p, version)).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "Astro-app"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_context()) as r:
            text = r.read(2000).decode("utf-8", "replace")
        try:
            ok = bool(json.loads(text).get("ok"))
        except ValueError:
            ok = False
        return (True, "Saved to the sheet.") if ok else (False, "The sheet did not accept it.")
    except Exception as e:  # no network, timeout, certificate trouble
        return False, f"Could not reach the sheet ({type(e).__name__})."
