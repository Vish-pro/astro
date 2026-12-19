"""Tradition module: applies only rules listed in rules/tradition.yaml.

It never names a spirit's identity or a cause of death: no cited rule gives that.
"""
from __future__ import annotations

from . import shadbala
from .constants import NATURAL_MALEFICS, SIGN_LORD
from .forecast import rules


def natal(chart) -> dict:
    r = rules()["tradition"]
    return {"system": "Tradition (cited rules only)", "natal_rules_available": len(r["natal"]),
            "findings": [],
            "note": "No birth-chart rule with a cited verse exists yet for Brahma Rakshasa or Nakshatra Yakshini. "
                    "The engine says nothing rather than guess.",
            "leads": r["leads_not_yet_encoded"]}


def prashna(chart, topic: str) -> dict:
    """Apply Prashna rules to a chart cast for the moment of the question."""
    r = rules()["tradition"]
    sb = shadbala.shadbala(chart)["planets"]
    out = []
    for rule in r["prashna"]:
        if rule["topic"] != topic:
            continue
        if rule["id"] == "PM_18_60":
            lagna_lord = SIGN_LORD[chart.lagna_sign]
            fifth_lord = SIGN_LORD[(chart.lagna_sign + 4) % 12]
            weak = {n: not sb[n]["strong"] for n in {lagna_lord, fifth_lord, "Jupiter"} if n in sb}
            fifth_has_malefic = any(chart.house_of(p) == 5 for p in NATURAL_MALEFICS)
            joined = [f"{x} with {m}" for x in ("Jupiter", "Venus") for m in NATURAL_MALEFICS
                      if chart.bodies[x].sign == chart.bodies[m].sign]
            all_weak = all(weak.values())
            out.append({"rule": rule["name"], "source": rule["source"],
                        "met": bool(all_weak and joined),
                        "checks": {"lagna_lord_weak": weak.get(lagna_lord), "fifth_lord_weak": weak.get(fifth_lord),
                                   "jupiter_weak": weak.get("Jupiter"), "malefic_in_5th": fifth_has_malefic,
                                   "jupiter_or_venus_with_malefic": joined},
                        "applies_to": rule["applies_to"], "weak_means": rule["weak_means"]})
    return {"system": "Tradition: Prashna", "topic": topic, "results": out}
