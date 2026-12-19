"""North Indian (houses fixed) and South Indian (signs fixed) chart drawings as SVG.

Style changes only the drawing; the chart data and analysis are the same.
"""
from __future__ import annotations

from .constants import PLANET_SHORT, SIGN_SHORT

SIZE = 400


def _labels(signs: dict[str, int], retro: set[str]) -> dict[int, list[str]]:
    by_sign: dict[int, list[str]] = {}
    for p, s in signs.items():
        tag = PLANET_SHORT.get(p, p[:2]) + ("(R)" if p in retro else "")
        by_sign.setdefault(s, []).append(tag)
    return by_sign


def _svg(body: str, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE + 30}" '
            f'font-family="sans-serif" font-size="13">'
            f'<rect width="{SIZE}" height="{SIZE + 30}" fill="white"/>'
            f'<text x="{SIZE / 2}" y="{SIZE + 22}" text-anchor="middle" font-size="14">{title}</text>{body}</svg>')


def north(signs: dict[str, int], lagna_sign: int, title: str = "", retro: set[str] = frozenset()) -> str:
    A, B, C, D = (0, 0), (SIZE, 0), (SIZE, SIZE), (0, SIZE)
    T, R, Bm, L = (SIZE / 2, 0), (SIZE, SIZE / 2), (SIZE / 2, SIZE), (0, SIZE / 2)
    O = (SIZE / 2, SIZE / 2)
    P1, P2, P3, P4 = (SIZE / 4, SIZE / 4), (3 * SIZE / 4, SIZE / 4), (3 * SIZE / 4, 3 * SIZE / 4), (SIZE / 4, 3 * SIZE / 4)
    houses = {1: [T, P2, O, P1], 2: [A, T, P1], 3: [A, P1, L], 4: [L, P1, O, P4], 5: [L, P4, D],
              6: [D, P4, Bm], 7: [Bm, P4, O, P3], 8: [Bm, P3, C], 9: [C, P3, R], 10: [R, P3, O, P2],
              11: [R, P2, B], 12: [B, P2, T]}
    lines = [f'<rect x="1" y="1" width="{SIZE - 2}" height="{SIZE - 2}" fill="none" stroke="black"/>',
             f'<line x1="0" y1="0" x2="{SIZE}" y2="{SIZE}" stroke="black"/>',
             f'<line x1="{SIZE}" y1="0" x2="0" y2="{SIZE}" stroke="black"/>',
             f'<polygon points="{T[0]},{T[1]} {R[0]},{R[1]} {Bm[0]},{Bm[1]} {L[0]},{L[1]}" fill="none" stroke="black"/>']
    by_sign = _labels(signs, retro)
    for h, poly in houses.items():
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        sign = (lagna_sign + h - 1) % 12
        lines.append(f'<text x="{cx}" y="{cy - 14}" text-anchor="middle" fill="#888" font-size="11">{sign + 1}</text>')
        for i, lab in enumerate(by_sign.get(sign, [])):
            lines.append(f'<text x="{cx}" y="{cy + 2 + i * 14}" text-anchor="middle">{lab}</text>')
    lines.append(f'<text x="{SIZE / 2}" y="{SIZE / 4 - 30}" text-anchor="middle" fill="#b00" font-size="11">Asc</text>')
    return _svg("".join(lines), title)


SOUTH_GRID = {11: (0, 0), 0: (0, 1), 1: (0, 2), 2: (0, 3), 3: (1, 3), 4: (2, 3),
              5: (3, 3), 6: (3, 2), 7: (3, 1), 8: (3, 0), 9: (2, 0), 10: (1, 0)}


def south(signs: dict[str, int], lagna_sign: int, title: str = "", retro: set[str] = frozenset()) -> str:
    cell = SIZE / 4
    by_sign = _labels(signs, retro)
    parts = []
    for sign, (r, c) in SOUTH_GRID.items():
        x, y = c * cell, r * cell
        parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="none" stroke="black"/>')
        parts.append(f'<text x="{x + 5}" y="{y + 14}" fill="#888" font-size="11">{SIGN_SHORT[sign]}</text>')
        if sign == lagna_sign:
            parts.append(f'<line x1="{x}" y1="{y + 22}" x2="{x + 22}" y2="{y}" stroke="#b00"/>')
            parts.append(f'<text x="{x + cell - 5}" y="{y + 14}" text-anchor="end" fill="#b00" font-size="11">Asc</text>')
        for i, lab in enumerate(by_sign.get(sign, [])):
            parts.append(f'<text x="{x + cell / 2}" y="{y + 36 + i * 14}" text-anchor="middle">{lab}</text>')
    parts.append(f'<text x="{SIZE / 2}" y="{SIZE / 2}" text-anchor="middle" font-size="14">{title}</text>')
    return _svg("".join(parts), "")


def draw(chart, style: str = "north", varga: dict | None = None, title: str = "") -> str:
    if varga is None:
        signs = {n: b.sign for n, b in chart.bodies.items()}
        lagna = chart.lagna_sign
    else:
        signs = {k: v for k, v in varga.items() if k != "Lagna"}
        lagna = varga["Lagna"]
    retro = {n for n, b in chart.bodies.items() if b.retro}
    return (north if style == "north" else south)(signs, lagna, title, retro)
