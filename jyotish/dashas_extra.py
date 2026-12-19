"""Yogini dasha and Jaimini Chara dasha.

Yogini dasha (BPHS dasha chapters, Santhanam ed. ch. 46; also Mansagari):
  8 yoginis, 36-year cycle. Starting yogini = (birth nakshatra number + 3) mod 8,
  counting Ashwini as 1 and 0 as 8. Balance at birth = fraction of the birth
  nakshatra still to run. Sub-periods run in the same order from the main yogini,
  each proportional to its years / 36.

Chara dasha, K.N. Rao's method (Predicting Through Jaimini's Chara Dasha):
  - Sequence starts from the Lagna sign. It runs forward if the 9th sign from
    Lagna is savya (Aries, Taurus, Gemini, Libra, Scorpio, Sagittarius), else backward.
  - Years of a sign: count from the sign to the sign holding its lord, inclusive,
    forward for savya signs and backward for apasavya signs, then subtract 1.
    Lord in its own sign = 12 years.
  - Scorpio (Mars, Ketu) and Aquarius (Saturn, Rahu): if one lord is in the sign,
    use the other; both in the sign = 12; else the lord with more planets;
    then dual > fixed > movable sign of the lord; then the one giving more years.
  - K.N. Rao makes no +1/-1 for exaltation/debilitation (BPHS school does:
    set bphs_adjust=True).
  - Second cycle: 12 minus the first-cycle years (common practice; K.N. Rao's
    book is not checked on this point).
  - Antardashas: 12 equal parts, same direction as the main sequence, starting
    from the sign after the dasha sign; the dasha sign's own part comes last.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from .constants import EXALTATION, NAK_SPAN, SIGN_LORD, SIGNS
from .dasha import Period

YOGINIS = [("Mangala", "Moon", 1), ("Pingala", "Sun", 2), ("Dhanya", "Jupiter", 3),
           ("Bhramari", "Mars", 4), ("Bhadrika", "Mercury", 5), ("Ulka", "Saturn", 6),
           ("Siddha", "Venus", 7), ("Sankata", "Rahu", 8)]
YOGINI_TOTAL = 36.0
SAVYA = {0, 1, 2, 6, 7, 8}
DUAL_LORDS = {7: ("Mars", "Ketu"), 10: ("Saturn", "Rahu")}


def _dated(d: dict) -> dict:
    """Show dates only, so outputs don't carry the clock time of birth."""
    return {**d, "start": d["start"][:10], "end": d["end"][:10]}


# ---------------------------------------------------------------- Yogini
def _yname(i: int) -> str:
    n, lord, _ = YOGINIS[i % 8]
    return f"{n} ({lord})"


def yogini_start(moon_lon: float) -> tuple[int, float]:
    nak = int(moon_lon // NAK_SPAN) % 27 + 1
    idx = (nak + 3) % 8
    idx = 8 if idx == 0 else idx
    balance = 1 - (moon_lon % NAK_SPAN) / NAK_SPAN
    return idx - 1, balance


def yogini_mahadashas(moon_lon: float, birth: datetime, year_days: float = 365.25,
                      cycles: int = 3) -> list[Period]:
    i0, bal = yogini_start(moon_lon)
    yr = timedelta(days=year_days)
    start = birth - yr * YOGINIS[i0][2] * (1 - bal)
    out = []
    for k in range(8 * cycles):
        i = (i0 + k) % 8
        d = yr * YOGINIS[i][2]
        out.append(Period((_yname(i),), start, start + d))
        start += d
    return out


def _ysub(parent: Period) -> list[Period]:
    i0 = next(i for i in range(8) if _yname(i) == parent.lord)
    span, t, out = parent.end - parent.start, parent.start, []
    for k in range(8):
        i = (i0 + k) % 8
        d = span * (YOGINIS[i][2] / YOGINI_TOTAL)
        out.append(Period(parent.lords + (_yname(i),), t, t + d))
        t += d
    out[-1].end = parent.end
    return out


def yogini(chart, when: datetime, horizon_years: int = 10, depth: int = 2) -> dict:
    birth = chart.birth.utc
    mds = yogini_mahadashas(chart.bodies["Moon"].lon, birth, chart.settings.year_days)
    chain, level = [], mds
    for _ in range(depth + 1):
        cur = next((p for p in level if p.start <= when < p.end), None)
        if not cur:
            break
        chain.append(cur)
        level = _ysub(cur)
    end = when + timedelta(days=365.25 * horizon_years)
    upcoming = [c for p in mds if p.end > when and p.start < end for c in _ysub(p)
                if c.end > when and c.start < end]
    return {"system": "Yogini", "source": "BPHS dasha chapters (Santhanam ch. 46); start = (nakshatra + 3) mod 8",
            "mahadashas": [_dated(p.as_dict()) for p in mds if p.end > birth][:10],
            "running": [_dated(p.as_dict()) for p in chain],
            "antardashas_ahead": [_dated(p.as_dict()) for p in upcoming]}


# ---------------------------------------------------------------- Chara
def _count(frm: int, to: int, forward: bool) -> int:
    return ((to - frm) % 12 if forward else (frm - to) % 12) + 1


def _sign_kind(s: int) -> int:
    return {0: 0, 1: 1, 2: 2}[s % 3]  # movable 0, fixed 1, dual 2


def _years_for(chart, sign: int, bphs_adjust: bool) -> tuple[int, str]:
    occ = {s: [p for p, b in chart.bodies.items() if b.sign == s] for s in range(12)}
    fwd = sign in SAVYA
    if sign in DUAL_LORDS:
        a, b = DUAL_LORDS[sign]
        sa, sb = chart.bodies[a].sign, chart.bodies[b].sign
        if sa == sign and sb == sign:
            return 12, f"both lords {a} and {b} in the sign"
        if sa == sign:
            lord = b
        elif sb == sign:
            lord = a
        else:
            na, nb = len(occ[sa]), len(occ[sb])
            if na != nb:
                lord = a if na > nb else b
            elif _sign_kind(sa) != _sign_kind(sb):
                lord = a if _sign_kind(sa) > _sign_kind(sb) else b
            else:
                ya, yb = _count(sign, sa, fwd) - 1, _count(sign, sb, fwd) - 1
                lord = a if ya >= yb else b
    else:
        lord = SIGN_LORD[sign]
    ls = chart.bodies[lord].sign
    if ls == sign:
        yrs, why = 12, f"lord {lord} in own sign"
    else:
        yrs = _count(sign, ls, fwd) - 1
        why = f"{'forward' if fwd else 'backward'} from {SIGNS[sign]} to {lord} in {SIGNS[ls]}"
    if bphs_adjust and lord in EXALTATION:
        if ls == EXALTATION[lord]:
            yrs, why = min(12, yrs + 1), why + "; +1 exalted (BPHS school)"
        elif ls == (EXALTATION[lord] + 6) % 12:
            yrs, why = max(1, yrs - 1), why + "; -1 debilitated (BPHS school)"
    return yrs, why


def chara_mahadashas(chart, bphs_adjust: bool = False) -> list[dict]:
    lag = chart.lagna_sign
    forward = ((lag + 8) % 12) in SAVYA
    birth = chart.birth.utc
    yr = timedelta(days=chart.settings.year_days)
    seq = [(lag + k) % 12 if forward else (lag - k) % 12 for k in range(12)]
    first = {s: _years_for(chart, s, bphs_adjust) for s in seq}
    out, t = [], birth
    for cycle in (1, 2):
        for s in seq:
            y = first[s][0] if cycle == 1 else 12 - first[s][0]
            if y <= 0:
                continue
            out.append({"sign": s, "years": y, "cycle": cycle, "why": first[s][1] if cycle == 1 else "12 minus first cycle",
                        "start": t, "end": t + yr * y, "forward": forward})
            t += yr * y
    return out


def chara_sub(md: dict) -> list[Period]:
    s0, fwd = md["sign"], md["forward"]
    span = (md["end"] - md["start"]) / 12
    out, t = [], md["start"]
    for k in range(1, 13):
        s = (s0 + k) % 12 if fwd else (s0 - k) % 12
        out.append(Period((SIGNS[s0], SIGNS[s]), t, t + span))
        t += span
    return out


def chara(chart, when: datetime, horizon_years: int = 10, bphs_adjust: bool = False) -> dict:
    mds = chara_mahadashas(chart, bphs_adjust)
    rows = [{"sign": SIGNS[m["sign"]], "years": m["years"], "cycle": m["cycle"], "why": m["why"],
             "start": m["start"].date().isoformat(), "end": m["end"].date().isoformat()}
            for m in mds]
    cur = next((m for m in mds if m["start"] <= when < m["end"]), None)
    end = when + timedelta(days=365.25 * horizon_years)
    ads = [_dated(p.as_dict()) for m in mds if m["end"] > when and m["start"] < end for p in chara_sub(m)
           if p.end > when and p.start < end]
    for a in ads:
        a["level"] = "Chara antardasha"
    return {"system": "Chara (Jaimini)", "method": "K.N. Rao" + (" with BPHS exaltation +1/-1" if bphs_adjust else ""),
            "direction": "forward" if mds[0]["forward"] else "backward",
            "verified": False,
            "note": "Schools differ on direction, dual lords, second cycle and antardasha order. Compare with JHora set to K.N. Rao's Chara dasha.",
            "mahadashas": rows,
            "running": None if not cur else {"sign": SIGNS[cur["sign"]], "until": cur["end"].date().isoformat()},
            "antardashas_ahead": ads}
