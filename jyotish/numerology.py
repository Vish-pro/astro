"""Numerology from the birth date (rules/numerology.yaml). Template text only."""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "numerology.yaml"
LOSHU = [[4, 9, 2], [3, 5, 7], [8, 1, 6]]


def reduce(n: int) -> int:
    while n > 9:
        n = sum(int(c) for c in str(n))
    return n


def numbers(d: date) -> dict:
    digits = [int(c) for c in d.strftime("%d%m%Y")]
    mul, bhag = reduce(d.day), reduce(sum(digits))
    grid_digits = [x for x in digits if x] + [mul, bhag]
    counts = {n: grid_digits.count(n) for n in range(1, 10)}
    return {"mulank": mul, "bhagyank": bhag, "has_zero": 0 in digits, "counts": counts,
            "missing": [n for n, c in counts.items() if c == 0],
            "repeated": [n for n, c in counts.items() if c > 1]}


@lru_cache(maxsize=1)
def _rules() -> dict:
    return yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))


def lucky_ages(mulank: int, upto: int = 70) -> list[int]:
    return [a for a in range(1, upto + 1) if reduce(a) == mulank and a >= 10]


def reading(d: date, name: str | None = None, today: date | None = None) -> dict:
    R = _rules()
    n = numbers(d)
    today = today or date.today()
    age = today.year - d.year - ((today.month, today.day) < (d.month, d.day))
    m = R["mulank"].get(n["mulank"])
    ages = [a for a in lucky_ages(n["mulank"]) if a >= age][:3]
    lines = [f"Mulank (day number) {n['mulank']}, ruled by {R['planet'][n['mulank']]}; "
             f"bhagyank (full-date number) {n['bhagyank']}, ruled by {R['planet'][n['bhagyank']]}."]
    if m:
        lines += ["Nature: " + "; ".join(m["traits"]) + ".", "Work that suits: " + "; ".join(m["careers"]) + ".",
                  f"Key to success: {m['tip']}."]
        if m.get("colours"):
            lines.append("Colours: " + ", ".join(m["colours"]) + ".")
        if m.get("compatible"):
            lines.append("Get on best with mulank " + ", ".join(map(str, m["compatible"])) + ".")
    else:
        pass  # traits for this mulank are not in the rules yet, so nothing is said
    if ages:
        yrs = [f"age {a} (from {d.replace(year=d.year + a):%b %Y})" for a in ages]
        lines.append("Milestone years for big decisions: " + ", ".join(yrs) + ".")
    if n["has_zero"]:
        lines.append("A zero in the birth date: success comes, but tends to come later in life.")
    grid = "\n".join("  " + " ".join(str(x) * n["counts"][x] or "-" for x in row) for row in LOSHU)
    full_planes = [k for k, v in R.get("planes", {}).items() if all(n["counts"][c] for c in v["cells"])]
    lines += ["Lo Shu grid (as taught in the videos: date digits without zeros, plus mulank and bhagyank):", grid,
              "Missing numbers: " + (", ".join(map(str, n["missing"])) or "none") + "; repeated: "
              + (", ".join(map(str, n["repeated"])) or "none") + ".",
              "Complete planes: " + (", ".join(f"{k} ({R['planes'][k]['text']})" for k in full_planes) or "none") + "."]
    nm = None
    if name:
        nm = name_reading(name, n, R)
        lines += nm["lines"]
        if not n["counts"][nm["full"]]:
            lines.append(f"Adding the name number {nm['full']} to the grid fills the empty {nm['full']} box (OG1 7:39).")
    return {**n, "lucky_ages": ages, "name": nm and {k: v for k, v in nm.items() if k != "lines"},
            "text": "\n".join(lines)}


def _clean(name: str, R: dict) -> list[str]:
    words = [w for w in "".join(c if c.isalpha() or c.isspace() else " " for c in name.upper()).split()]
    return [w for w in words if w not in R["prefixes"]]


def _total(words: list[str], R: dict) -> int:
    return sum(R["chaldean"][c] for w in words for c in w)


def relation(a: int, b: int, R: dict) -> str:
    """How number b stands with number a (a's row of the table)."""
    row = R["relations"][a]
    return "friend" if b in row["friend"] else "enemy" if b in row["enemy"] else "neutral"


def check_name(words: list[str], n: dict, R: dict) -> dict:
    """Apply his name-correction rules (OG1) to a spelling. Returns the numbers and the rule results."""
    comp, first_c = _total(words, R), _total(words[:1], R)
    full, first = reduce(comp), reduce(first_c)
    rel = [relation(n["mulank"], full, R), relation(n["bhagyank"], full, R)]
    grid = dict(n["counts"])
    issues = []
    if "enemy" in rel:
        issues.append(f"an enemy of {'the mulank' if rel[0] == 'enemy' else 'the bhagyank'}")
    if full in (4, 8):
        issues.append(f"totals {full}, which his rules never allow for a full name")
    elif full == 9:
        issues.append("totals 9, which he advises avoiding for a full name")
    elif full in (2, 7) and not (grid.get(5) and grid.get(6)):
        issues.append(f"totals {full}, allowed only when 5 and 6 are in the Lo Shu grid and the work is medical, "
                      "education or healing")
    if first in (4, 8):
        issues.append(f"the first name totals {first}")
    d = [int(x) for x in str(comp)] if comp > 9 else []
    if len(d) == 2 and 0 not in d and comp not in (24, 42, 41, 14) and \
            (relation(d[0], d[1], R) == "enemy" or relation(d[1], d[0], R) == "enemy"):
        issues.append(f"the two-digit total {comp} pairs enemy numbers")
    return {"compound": comp, "full": full, "first_compound": first_c, "first": first,
            "with_mulank": rel[0], "with_bhagyank": rel[1], "best_total": full in (1, 3, 5, 6), "issues": issues}


def name_options(words: list[str], n: dict, R: dict, limit: int = 3) -> list[str]:
    """Spellings one letter away (a doubled letter, or an added A, E, H, I or Y) that meet every rule."""
    seen, good = set(), []
    for wi, w in enumerate(words):
        for i in range(1, len(w) + 1):
            for add in {w[i - 1], "A", "E", "H", "I", "Y"}:
                nw = w[:i] + add + w[i:]
                cand = words[:wi] + [nw] + words[wi + 1:]
                key = " ".join(cand)
                if key in seen:
                    continue
                seen.add(key)
                c = check_name(cand, n, R)
                if not c["issues"] and c["best_total"]:
                    score = (c["with_mulank"] == "friend") + (c["with_bhagyank"] == "friend") + 2 * (add == w[i - 1] or (i < len(w) and add == w[i]))
                    good.append((-score, len(key), key, c["full"]))
    good.sort()
    return [f"{k} (totals {f})" for _, _, k, f in good[:limit]]


def name_reading(name: str, n: dict, R: dict) -> dict:
    words = _clean(name, R)
    c = check_name(words, n, R)
    lines = [f"Name number (Chaldean, as taught in the videos): full name {c['compound']} -> {c['full']}, first name "
             f"{c['first_compound']} -> {c['first']}. With the mulank it is a {c['with_mulank']}; "
             f"with the bhagyank a {c['with_bhagyank']}."]
    if c["issues"] or not c["best_total"]:
        why = "; ".join(c["issues"]) or f"totals {c['full']}, not one of his preferred 1, 3, 5 or 6"
        lines.append(f"By his name rules this spelling falls short: it {why}.")
        opts = name_options(words, n, R)
        if opts:
            lines.append("Spellings one letter away that meet all his rules (only if you ever want to use one): "
                         + "; ".join(opts) + ".")
    else:
        lines.append("By his name rules this spelling works well.")
    return {**c, "lines": lines}
