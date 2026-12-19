"""Graha drishti (BPHS ch. 26) and Jaimini rashi drishti."""
from __future__ import annotations

from .constants import NODE_ASPECTS, SPECIAL_ASPECTS


def aspect_houses(planet: str, node_aspects: bool = True) -> list[int]:
    """Houses (counted from the planet, 1 = its own sign) that it fully aspects."""
    if planet in SPECIAL_ASPECTS:
        return SPECIAL_ASPECTS[planet]
    if planet in ("Rahu", "Ketu"):
        return NODE_ASPECTS if node_aspects else [7]
    return [7]


def aspected_signs(planet: str, sign: int, node_aspects: bool = True) -> list[int]:
    return [(sign + h - 1) % 12 for h in aspect_houses(planet, node_aspects)]


def aspects_between(src: dict[str, int], dst: dict[str, int], node_aspects: bool = True,
                    same_set: bool = False) -> list[tuple[str, str, int]]:
    """List (aspecting, aspected, house_count) using sign-based full aspects.

    src/dst map planet -> sign. With same_set, a planet does not aspect itself.
    """
    out = []
    for p, s in src.items():
        if p == "Lagna":
            continue
        targets = aspect_houses(p, node_aspects)
        for q, t in dst.items():
            if same_set and p == q:
                continue
            h = (t - s) % 12 + 1
            if h in targets:
                out.append((p, q, h))
    return out


def conjunctions(src: dict[str, int], dst: dict[str, int], same_set: bool = False) -> list[tuple[str, str]]:
    out = []
    for p, s in src.items():
        for q, t in dst.items():
            if same_set and (p == q or (q, p) in out):
                continue
            if s == t and p != "Lagna":
                out.append((p, q))
    return out


# Jaimini rashi drishti: movable signs aspect fixed signs except the adjacent one;
# fixed aspect movable except adjacent; dual signs aspect the other duals.
def rashi_drishti(sign: int) -> list[int]:
    mod = sign % 3
    if mod == 0:   # movable
        return [s for s in range(12) if s % 3 == 1 and s != (sign + 1) % 12]
    if mod == 1:   # fixed
        return [s for s in range(12) if s % 3 == 0 and s != (sign - 1) % 12]
    return [s for s in range(12) if s % 3 == 2 and s != sign]
