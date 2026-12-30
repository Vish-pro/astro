"""Each person's worked-out pages, kept on the phone between visits.

A page that does not change with the day (a year's cards, the personality reading) is worked out
once and read back from here afterwards. Pages that change daily are kept under today's date and
dropped the next day. The file is tied to the app version, so a new version never shows pages made
by an older engine. Nothing here leaves the phone.
"""
from __future__ import annotations

import hashlib
import os
import pickle
from datetime import date

KEEP_PEOPLE = 6


def signature(person) -> str:
    pl = person.place
    return f"{person.born}|{person.time_hm}|{pl.lat:.4f}|{pl.lon:.4f}|{pl.tz}"


def _path(folder: str, sig: str, version: str) -> str:
    h = hashlib.sha1(f"{version}|{sig}".encode()).hexdigest()[:16]
    return os.path.join(folder, "pagecache", h + ".pickle")


def _fresh(key, today: date) -> bool:
    """Daily pages ("page", name, day) are good for their day only; everything else keeps."""
    return not (isinstance(key, tuple) and key and key[0] == "page" and isinstance(key[-1], date)
                and key[-1] != today)


def load(folder: str, sig: str, version: str, today: date | None = None) -> dict:
    today = today or date.today()
    try:
        with open(_path(folder, sig, version), "rb") as f:
            data = pickle.load(f)
        return {k: v for k, v in data.items() if _fresh(k, today)}
    except Exception:  # missing, from an older app or damaged: just work the pages out again
        return {}


def save(folder: str, sig: str, version: str, cache: dict, today: date | None = None) -> None:
    today = today or date.today()
    keep = {}
    for k, v in list(cache.items()):
        if not _fresh(k, today):
            continue
        try:
            pickle.dumps(v)
        except Exception:
            continue
        keep[k] = v
    path = _path(folder, sig, version)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            pickle.dump(keep, f, protocol=4)
        os.replace(tmp, path)
        _prune(os.path.dirname(path))
    except OSError:
        pass


def _prune(folder: str) -> None:
    files = sorted((os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".pickle")),
                   key=os.path.getmtime, reverse=True)
    for f in files[KEEP_PEOPLE:]:
        try:
            os.remove(f)
        except OSError:
            pass
