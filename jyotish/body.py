"""Body tendencies from the nakshatras: the Moon's (the birth star) and, with a full chart, the rising degree's.

Rule based (rules/body.yaml). A nakshatra takes the humour of its Vimshottari lord (BPHS ch. 3 humours);
the humour's body type comes from Charaka (Vimana 8.96-98) and its first signs when raised from Ashtanga
Hridaya (Sutra 11.5-7); his birth-star video adds the body point for each star. The lagna report's own
Physical line leads, and a trait that would say the opposite of it is turned into one blend line.
Tendencies only: no diagnosis, no medicine or treatment advice.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from .constants import NAK_LORD, NAK_SPAN, NAKSHATRAS, SIGNS

ROOT = Path(__file__).resolve().parent.parent / "rules"


@lru_cache(maxsize=1)
def rules() -> dict:
    return yaml.safe_load((ROOT / "body.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _report() -> dict:
    return yaml.safe_load((ROOT / "report.yaml").read_text(encoding="utf-8"))


def nakshatra_of(lon: float) -> str:
    return NAKSHATRAS[int(lon // NAK_SPAN) % 27]


def nakshatras_in_sign(sign: str) -> list[str]:
    """The two or three nakshatras that fall (wholly or partly) in a sign, in order."""
    i = SIGNS.index(sign)
    start, end = i * 30.0, (i + 1) * 30.0
    first, last = int((start + 1e-6) // NAK_SPAN), int((end - 1e-6) // NAK_SPAN)
    return [NAKSHATRAS[k] for k in range(first, last + 1)]


def humour_key(nak: str) -> str:
    h = rules()["humour"][NAK_LORD[NAKSHATRAS.index(nak)]]
    return {("vata",): "vata", ("pitta",): "pitta", ("kapha",): "kapha"}.get(tuple(h)) or \
        ("all_three" if len(h) == 3 else "vata_kapha")


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else "; ".join(parts[:-1]) + "; and " + parts[-1]


def read(moon_nak: str, lagna_nak: str | None = None, lagna: str | None = None) -> dict:
    """Body lines for a Moon nakshatra, with the rising degree's nakshatra and rising sign when known."""
    R = rules()
    for n in (moon_nak, lagna_nak):
        if n is not None and n not in NAKSHATRAS:
            raise ValueError(f"unknown nakshatra {n!r}")
    if lagna is not None and lagna not in SIGNS:
        raise ValueError(f"unknown sign {lagna!r}")
    src = R["sources"]
    lines: list[dict] = []

    def add(text, kind, sources, axes=()):
        lines.append({"text": text, "kind": kind, "source": [src.get(s.split()[0], s) + (
            f", {s.split(' ', 1)[1]}" if " " in s else "") for s in sources], "axes": list(axes)})

    # the rising sign's own Physical line leads (never contradicted)
    lag_pole = None
    if lagna:
        add(_report()["lagna"][lagna]["physical"], "lagna", ["LAG"])
        tag = R["lagna"][lagna]
        lag_pole = tuple(tag["x"].split(".")) if tag.get("phrase") else None

    # which humour each nakshatra leans to
    who = {}
    for role, nak in (("moon", moon_nak), ("lagna", lagna_nak)):
        if nak:
            lord = NAK_LORD[NAKSHATRAS.index(nak)]
            label = f"Moon in {nak}" if role == "moon" else f"rising degree in {nak}"
            who.setdefault(humour_key(nak), []).append(f"{label}, ruled by {lord}")

    blends, watch = [], []
    for key, names in who.items():
        T = R["types"][key]
        keep, dropped = [], []
        for tr in T["traits"]:
            pole = tuple(tr["x"].split(".")) if tr.get("x") else None
            if lag_pole and pole and pole[0] == lag_pole[0] and pole[1] != lag_pole[1]:
                dropped.append(pole)
            else:
                keep.append(tr["t"])
        whos = " and ".join(names)
        add(f"{whos[0].upper() + whos[1:]}: leans to {T['label']}. Tends to have {_join(keep)}.", "type",
            ["RULE", "BPHS3", "CH8"], [tr["x"] for tr in T["traits"] if tr.get("x") and tr["t"] in keep])
        for ax, pole in dropped:
            A = R["axes"][ax]
            text = A["blend"].format(lagna=lagna, lagna_side=A[lag_pole[1]]["lagna"], nak_side=A[pole]["nak"],
                                     dosha=T["label"].split(",")[0], who=whos)
            blends.append((text, [f"{ax}.{lag_pole[1]}", f"{ax}.{pole}"]))
        if T.get("rises"):
            watch.append(T["rises"])
    for text, axes in blends:
        add(text, "blend", ["LAG", "CH8"], axes)

    # his body point for the birth star (and the rising degree's star, when it differs)
    for role, nak in (("moon", moon_nak), ("lagna", lagna_nak)):
        if not nak or (role == "lagna" and nak == moon_nak):
            continue
        e = R["nakshatra"][nak]
        if not e.get("t"):
            continue
        pole = tuple(e["x"].split(".")) if e.get("x") else None
        if lag_pole and pole and pole[0] == lag_pole[0] and pole[1] != lag_pole[1]:
            continue  # the blend above already joins the two sides
        lead = "Your birth star" if role == "moon" else "The star of your rising degree"
        refs = [f"V{part.strip()[1:]}" if part.strip().startswith("V") else part.strip() for part in e["src"].split(",")]
        add(f"{lead} ({nak}): {e['t']}", "teaching", refs, [e["x"]] if e.get("x") else [])
    for w in dict.fromkeys(watch):
        add(w, "watch", ["AH11"])
    return {"inputs": {"moon_nakshatra": moon_nak, "lagna_nakshatra": lagna_nak, "lagna": lagna,
                       "humours": {n: humour_key(n) for n in (moon_nak, lagna_nak) if n}},
            "lines": lines, "note": R["note"]}


def for_chart(chart) -> dict:
    return read(nakshatra_of(chart.bodies["Moon"].lon), nakshatra_of(chart.lagna), SIGNS[chart.lagna_sign])
