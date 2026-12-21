"""Colours, fonts and icons for the soft raised (neumorphic) look."""
from __future__ import annotations

from pathlib import Path

from kivy.utils import get_color_from_hex as hexc

ROOT = Path(__file__).resolve().parents[1]
ICON_FONT = str(ROOT / "assets" / "fonts" / "mdi.ttf")  # Material Design Icons (Pictogrammers), Apache 2.0
SYMBOL_FONT = "DejaVuSans"  # ships with Kivy; has the planet symbols

BG = hexc("#E5E8F0")
SURFACE = hexc("#E9ECF4")
SHADOW_DARK = (0.64, 0.68, 0.78, 0.55)
SHADOW_LIGHT = (1, 1, 1, 0.95)
INK = hexc("#272B41")
MUTED = hexc("#70758F")
FAINT = hexc("#A3A8BC")
ACCENT = hexc("#4553D8")
ACCENT_SOFT = hexc("#DADFFB")
WHITE = (1, 1, 1, 1)

TONE = {"good": hexc("#21A366"), "mixed": hexc("#E19A1C"), "hard": hexc("#E0475B")}
TONE_SOFT = {"good": hexc("#D5F1E3"), "mixed": hexc("#FBEBCB"), "hard": hexc("#F9D9DE")}
BAND_TONE = {"favourable": "good", "mixed": "mixed", "unfavourable": "hard",
             "strong": "good", "good": "good", "slow": "hard", "hard": "hard"}

PLANET = {  # symbol, colour
    "Sun": ("☉", hexc("#F08C1A")), "Moon": ("☽", hexc("#7C8AA8")), "Mars": ("♂", hexc("#E04848")),
    "Mercury": ("☿", hexc("#22A06B")), "Jupiter": ("♃", hexc("#E0A000")), "Venus": ("♀", hexc("#D9479A")),
    "Saturn": ("♄", hexc("#4553D8")), "Rahu": ("☊", hexc("#6B4FBB")), "Ketu": ("☋", hexc("#8A6A4F")),
}
SHORT = {"Sun": "Su", "Moon": "Mo", "Mars": "Ma", "Mercury": "Me", "Jupiter": "Ju", "Venus": "Ve",
         "Saturn": "Sa", "Rahu": "Ra", "Ketu": "Ke"}

ICONS = {
    "menu": "\U000f035c", "home": "\U000f02dc", "crystal-ball": "\U000f0b2f", "chat": "\U000f1739",
    "calendar-month": "\U000f0e17", "calendar-range": "\U000f0679", "timeline": "\U000f11fc",
    "numeric": "\U000f03a0", "sun": "\U000f0599", "moon": "\U000f0f65", "history": "\U000f02da",
    "account-edit": "\U000f06bc", "info": "\U000f02fd", "chevron-right": "\U000f0142", "back": "\U000f004d",
    "check-circle": "\U000f05e0", "alert-circle": "\U000f0028", "close-circle": "\U000f0159",
    "clock": "\U000f0150", "briefcase-outline": "\U000f0814", "cash": "\U000f0114", "heart-outline": "\U000f02d5",
    "message-text-outline": "\U000f036a", "airplane": "\U000f001d", "lightning-bolt": "\U000f140b",
    "up": "\U000f0737", "down": "\U000f072e", "bulb": "\U000f06e9", "copy": "\U000f018f", "search": "\U000f0349",
    "pin": "\U000f034e", "cake": "\U000f00eb", "progress": "\U000f0996", "orbit": "\U000f0018", "grid": "\U000f02c1",
    "sparkle": "\U000f0ae2", "pencil": "\U000f0cb6", "calendar-star": "\U000f09d3", "report": "\U000f09ed",
    "shield": "\U000f0cc8", "alert": "\U000f002a", "shooting-star": "\U000f1742", "account": "\U000f0009",
    "chart-timeline": "\U000f0e93", "night": "\U000f0594", "sunny": "\U000f05a8", "compass": "\U000f018c",
    "table": "\U000f04eb", "chev-up": "\U000f0143", "chev-down": "\U000f0140", "check": "\U000f012c",
    "calendar-today": "\U000f00f6", "shimmer": "\U000f1545", "delete": "\U000f09e7",
}


def rgba(c, a):
    return (c[0], c[1], c[2], a)
