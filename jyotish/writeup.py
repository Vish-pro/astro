"""Plain-language write-ups built only from the engine's own output.

Rules for this layer:
- Every sentence comes from a computed fact or a cited rule's reason text.
- No claims beyond those reasons (no events, no names, no certainties).
- Scores are put into words with fixed bands so the same number always reads the same way.
"""
from __future__ import annotations

from .constants import SIGNS

BANDS = [(7.0, "strong"), (5.8, "good"), (4.3, "mixed"), (3.0, "slow"), (0.0, "hard")]
AREA_WORDS = {"work": "work", "money": "money", "relationships": "people close to you",
              "communication": "talks and messages", "travel": "travel", "energy": "your energy"}


def band(v: float) -> str:
    return next(w for lim, w in BANDS if v >= lim)


def _join(xs: list[str]) -> str:
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def day(f: dict) -> str:
    pc = f["panchang"]
    sc = f["scores"]
    order = sorted(sc, key=lambda a: -sc[a])
    best, worst = order[0], order[-1]
    out = [f"{f['date']}: a {band(sum(sc.values()) / len(sc))} day overall.", ""]
    out.append(f"The Moon is in {pc['nakshatra']['name']}, which is {f['tara']} tara from your birth star.")
    if f["helping"][best]:
        out.append(f"{AREA_WORDS[best].capitalize()} looks {band(sc[best])} ({sc[best]}): "
                   + "; ".join(f["helping"][best]) + ".")
    if f["hindering"][worst]:
        out.append(f"{AREA_WORDS[worst].capitalize()} looks {band(sc[worst])} ({sc[worst]}): "
                   + "; ".join(f["hindering"][worst]) + ".")
    bg = f["background"]
    lo = min(bg, key=bg.get)
    if f["background_reasons"][lo]:
        out.append(f"In the background this season, {AREA_WORDS[lo]} is {band(bg[lo])}: "
                   + "; ".join(f["background_reasons"][lo]) + ".")
    if f["best_hours"]:
        out.append("Better hours for important tasks: " + _join(f["best_hours"][:3]) + ".")
    out.append("Hours to keep for routine work: " + _join(f["caution_hours"][:3]) + ".")
    chain = " / ".join(p["lords"].split("/")[-1] for p in f["dasha"][:3])
    out.append(f"Running dasha: {chain}.")
    return "\n".join(out)


def period(r: dict) -> str:
    sc = r["scores"]
    best, worst = max(sc, key=sc.get), min(sc, key=sc.get)
    out = [f"{r['start'][:10]} to {r['end'][:10]} ({r['days']} days), opened by {r['opened_by']}. "
           f"Dasha: {r['dasha']}."]
    out.append(f"{AREA_WORDS[best].capitalize()} is the {band(sc[best])} side ({sc[best]})"
               + (": " + "; ".join(r["helping"][best]) if r["helping"][best] else "") + ".")
    out.append(f"{AREA_WORDS[worst].capitalize()} needs more care ({sc[worst]})"
               + (": " + "; ".join(r["hindering"][worst]) if r["hindering"][worst] else "") + ".")
    if r["events_inside"]:
        out.append("Inside this window: " + _join([f"{e['planet']} {e['event'].replace('_', ' ')} on {e['when'][:10]}"
                                                 for e in r["events_inside"][:4]]) + ".")
    return " ".join(out)


def year(rows: list[dict]) -> str:
    def avg(r):
        return sum(r[a] for a in AREA_WORDS) / len(AREA_WORDS)
    hi, lo = max(rows, key=avg), min(rows, key=avg)
    out = [f"Best stretch: {hi['period']} ({avg(hi):.1f}), led by "
           f"{AREA_WORDS[max(AREA_WORDS, key=lambda a: hi[a])]}.",
           f"Slowest stretch: {lo['period']} ({avg(lo):.1f}), with "
           f"{AREA_WORDS[min(AREA_WORDS, key=lambda a: lo[a])]} lowest."]
    for r in rows:
        ch = r.get("changes") or r.get("slow_changes") or []
        out.append(f"- {r['period']}: {band(avg(r))} ({avg(r):.1f})" + (f"; changes: {_join(ch[:3])}" if ch else ""))
    return "\n".join(out)


def dasha_lord(chart, lord: str, start: str, end: str, natal: dict) -> str:
    from .forecast import dignity, houses_owned
    if lord not in chart.bodies:
        return f"{lord}: {start} to {end}."
    b = chart.bodies[lord]
    owns = houses_owned(chart, lord)
    dg = dignity(lord, b.sign)
    rules = ""
    if owns:
        rules = f" and rules house{'s' if len(owns) > 1 else ''} {_join([str(h) for h in owns])}"
    return (f"{lord} period, {start} to {end}. In your chart {lord} sits in house {chart.house_of(lord)} "
            f"({SIGNS[b.sign]}{', ' + dg if dg else ''})" + rules
            + ". The houses it sits in and rules are the parts of life this period brings forward.")
