"""Divisional charts (Shodashavarga), BPHS ch. 6-7 conventions.

Every function maps a sidereal longitude to the varga sign (0-11).
"""
from __future__ import annotations

from math import floor


def _parts(lon: float, n: int) -> tuple[int, int]:
    sign = int(lon // 30) % 12
    part = min(int(floor((lon % 30) / (30 / n))), n - 1)
    return sign, part


def _odd(sign: int) -> bool:
    return sign % 2 == 0  # Aries (0) is an odd sign


def _modality(sign: int) -> str:
    return ("movable", "fixed", "dual")[sign % 3]


def d1(lon): return int(lon // 30) % 12


def d2(lon):
    sign, part = _parts(lon, 2)
    if _odd(sign):
        return 4 if part == 0 else 3  # Sun (Leo) then Moon (Cancer)
    return 3 if part == 0 else 4


def d3(lon):
    sign, part = _parts(lon, 3)
    return (sign + 4 * part) % 12


def d4(lon):
    sign, part = _parts(lon, 4)
    return (sign + 3 * part) % 12


def d7(lon):
    sign, part = _parts(lon, 7)
    start = sign if _odd(sign) else (sign + 6) % 12
    return (start + part) % 12


def d9(lon):
    return int(floor((lon % 360) / (30 / 9))) % 12


def d10(lon):
    sign, part = _parts(lon, 10)
    start = sign if _odd(sign) else (sign + 8) % 12
    return (start + part) % 12


def d12(lon):
    sign, part = _parts(lon, 12)
    return (sign + part) % 12


def d16(lon):
    sign, part = _parts(lon, 16)
    start = {"movable": 0, "fixed": 4, "dual": 8}[_modality(sign)]
    return (start + part) % 12


def d20(lon):
    sign, part = _parts(lon, 20)
    start = {"movable": 0, "fixed": 8, "dual": 4}[_modality(sign)]
    return (start + part) % 12


def d24(lon):
    sign, part = _parts(lon, 24)
    start = 4 if _odd(sign) else 3
    return (start + part) % 12


def d27(lon):
    return int(floor((lon % 360) / (30 / 27))) % 12


def d30(lon):
    sign = int(lon // 30) % 12
    deg = lon % 30
    if _odd(sign):
        bounds = [(5, 0), (10, 10), (18, 8), (25, 2), (30, 6)]  # Mars, Saturn, Jupiter, Mercury, Venus
    else:
        bounds = [(5, 1), (12, 5), (20, 11), (25, 9), (30, 7)]  # Venus, Mercury, Jupiter, Saturn, Mars
    for limit, target in bounds:
        if deg < limit:
            return target
    return bounds[-1][1]


def d40(lon):
    sign, part = _parts(lon, 40)
    start = 0 if _odd(sign) else 6
    return (start + part) % 12


def d45(lon):
    sign, part = _parts(lon, 45)
    start = {"movable": 0, "fixed": 4, "dual": 8}[_modality(sign)]
    return (start + part) % 12


def d60(lon):
    sign, part = _parts(lon, 60)
    return (sign + part) % 12


VARGAS = {
    "D1": (d1, "Rashi: body, overall life"), "D2": (d2, "Hora: wealth"),
    "D3": (d3, "Drekkana: siblings, courage"), "D4": (d4, "Chaturthamsa: property, home"),
    "D7": (d7, "Saptamsa: children"), "D9": (d9, "Navamsa: spouse, dharma, strength"),
    "D10": (d10, "Dasamsa: career"), "D12": (d12, "Dwadasamsa: parents"),
    "D16": (d16, "Shodasamsa: vehicles, comforts"), "D20": (d20, "Vimsamsa: spiritual life"),
    "D24": (d24, "Chaturvimsamsa: education"), "D27": (d27, "Bhamsa: strengths, weaknesses"),
    "D30": (d30, "Trimsamsa: misfortunes"), "D40": (d40, "Khavedamsa: maternal legacy"),
    "D45": (d45, "Akshavedamsa: paternal legacy, character"), "D60": (d60, "Shashtiamsa: past karma, all matters"),
}


def varga_chart(chart, code: str) -> dict:
    fn = VARGAS[code][0]
    out = {name: fn(b.lon) for name, b in chart.bodies.items()}
    out["Lagna"] = fn(chart.lagna)
    return out
