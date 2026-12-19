"""Hand-filled journal: you rate each day 1-10 per area; the engine compares.

CSV columns: date, then for each area `<area>_engine` (filled by the template) and
`<area>_you` (you fill), plus `notes`. Blank cells are skipped.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path

from .forecast import AREAS


def template(rows: list[dict], path: Path) -> Path:
    cols = ["date"] + [f"{a}_{w}" for a in AREAS for w in ("engine", "you")] + ["notes"]
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r["date"]] + [x for a in AREAS for x in (r["scores"][a], "")] + [""])
    return path


def _corr(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return None if sx == 0 or sy == 0 else round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy), 2)


def compare(path: Path) -> dict:
    rows = list(csv.DictReader(path.open()))
    out = {}
    for a in AREAS:
        pairs = [(float(r[f"{a}_engine"]), float(r[f"{a}_you"])) for r in rows
                 if r.get(f"{a}_engine") not in (None, "") and r.get(f"{a}_you") not in (None, "")]
        if not pairs:
            out[a] = {"days": 0}
            continue
        xs, ys = zip(*pairs)
        same = sum(1 for x, y in pairs if (x >= 5) == (y >= 5))
        out[a] = {"days": len(pairs), "mean_gap": round(sum(abs(x - y) for x, y in pairs) / len(pairs), 2),
                  "same_side_of_5": f"{same}/{len(pairs)}", "correlation": _corr(list(xs), list(ys))}
    out["_note"] = ("Correlation needs 30+ days to mean much. A rule is worth tuning only when an area "
                    "is wrong on the same side for weeks.")
    return out
