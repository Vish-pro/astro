"""North and South Indian chart drawings, drawn with Kivy lines on a soft square."""
from __future__ import annotations

from kivy.graphics import Color, Line
from kivy.metrics import dp, sp
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from . import theme as T
from .widgets import Soft

# North Indian: house n -> centre (fraction of the square, y up). House 1 is the top diamond.
NORTH = {1: (0.5, 0.74), 2: (0.25, 0.9), 3: (0.1, 0.75), 4: (0.25, 0.5), 5: (0.1, 0.25), 6: (0.25, 0.1),
         7: (0.5, 0.26), 8: (0.75, 0.1), 9: (0.9, 0.25), 10: (0.75, 0.5), 11: (0.9, 0.75), 12: (0.75, 0.9)}
# Where the sign number sits in each house (near the centre of the square).
NORTH_NUM = {1: (0.5, 0.58), 2: (0.25, 0.79), 3: (0.2, 0.75), 4: (0.4, 0.5), 5: (0.2, 0.25), 6: (0.25, 0.21),
             7: (0.5, 0.42), 8: (0.75, 0.21), 9: (0.8, 0.25), 10: (0.6, 0.5), 11: (0.8, 0.75), 12: (0.75, 0.79)}
# South Indian: fixed sign cells (col, row from top) on a 4x4 grid, Pisces at top-left.
SOUTH = {11: (0, 0), 0: (1, 0), 1: (2, 0), 2: (3, 0), 3: (3, 1), 4: (3, 2), 5: (3, 3), 6: (2, 3), 7: (1, 3),
         8: (0, 3), 9: (0, 2), 10: (0, 1)}
SIGN_SHORT = ["Ari", "Tau", "Gem", "Can", "Leo", "Vir", "Lib", "Sco", "Sag", "Cap", "Aqu", "Pis"]


class ChartView(Soft, Widget):
    def __init__(self, data: dict, style: str = "north", **kw):
        super().__init__(size_hint_y=None, **kw)
        self.data, self.style = data, style
        self.radius, self.depth = dp(22), dp(5)
        self.bind(width=lambda *_: setattr(self, "height", self.width), pos=self.redraw, size=self.redraw)
        self.init_soft()

    def set(self, data=None, style=None):
        self.data = data or self.data
        self.style = style or self.style
        self.redraw()

    def _by_sign(self):
        out = {s: [] for s in range(12)}
        for p, s in self.data["signs"].items():
            mark = "(R)" if p in self.data["retro"] else ""
            out[s].append((p, T.SHORT.get(p, p[:2]) + mark))
        return out

    def _label(self, text, x, y, size=13, color=T.INK, bold=True, font=None):
        lab = Label(text=text, markup=True, font_size=sp(size), color=color, bold=bold, halign="center",
                    size_hint=(None, None), **({"font_name": font} if font else {}))
        lab.texture_update()
        lab.size = lab.texture_size
        lab.center = (x, y)
        self.add_widget(lab)

    def redraw(self, *_):
        self.clear_widgets()
        self.canvas.clear()
        pad = dp(14)
        s = min(self.width, self.height) - 2 * pad
        if s <= 0:
            return
        x0, y0 = self.x + pad, self.y + pad
        by_sign = self._by_sign()
        lag = self.data["lagna"]
        with self.canvas:
            Color(*T.ACCENT[:3], 0.55)
            if self.style == "north":
                Line(rectangle=(x0, y0, s, s), width=dp(1.3))
                Line(points=[x0, y0, x0 + s, y0 + s], width=dp(1.1))
                Line(points=[x0, y0 + s, x0 + s, y0], width=dp(1.1))
                Line(points=[x0 + s / 2, y0, x0 + s, y0 + s / 2, x0 + s / 2, y0 + s, x0, y0 + s / 2, x0 + s / 2, y0],
                     width=dp(1.1))
            else:
                c = s / 4
                for i in range(5):
                    if i in (0, 4):
                        Line(points=[x0, y0 + i * c, x0 + s, y0 + i * c], width=dp(1.2))
                        Line(points=[x0 + i * c, y0, x0 + i * c, y0 + s], width=dp(1.2))
                    else:
                        Line(points=[x0, y0 + i * c, x0 + c, y0 + i * c], width=dp(1.1))
                        Line(points=[x0 + 3 * c, y0 + i * c, x0 + s, y0 + i * c], width=dp(1.1))
                        Line(points=[x0 + i * c, y0, x0 + i * c, y0 + c], width=dp(1.1))
                        Line(points=[x0 + i * c, y0 + 3 * c, x0 + i * c, y0 + s], width=dp(1.1))
                Line(rectangle=(x0 + c, y0 + c, 2 * c, 2 * c), width=dp(1.1))
                col, row = SOUTH[lag]
                cx0, cy1 = x0 + col * c, y0 + s - row * c
                Color(*T.TONE["hard"][:3], 0.8)
                Line(points=[cx0, cy1 - c * 0.28, cx0 + c * 0.28, cy1], width=dp(1.4))
        if self.style == "north":
            for h in range(1, 13):
                sign = (lag + h - 1) % 12
                nx, ny = NORTH_NUM[h]
                self._label(str(sign + 1), x0 + nx * s, y0 + ny * s, size=11, color=T.FAINT)
                cx, cy = NORTH[h]
                items = by_sign[sign]
                if h == 1:
                    items = [("Asc", "[color=#E0475B]Asc[/color]")] + items
                self._planets_safe(items, x0 + cx * s, y0 + cy * s)
            self._label(f"[b]{self.data['code']}[/b]", x0 + s / 2, y0 + s / 2, size=13, color=T.ACCENT)
        else:
            c = s / 4
            for sign, (col, row) in SOUTH.items():
                cx, cy = x0 + col * c + c / 2, y0 + s - row * c - c / 2
                self._label(SIGN_SHORT[sign], x0 + col * c + dp(16), y0 + s - row * c - dp(10), size=10,
                            color=T.FAINT, bold=False)
                items = by_sign[sign]
                if sign == lag:
                    items = [("Asc", "[color=#E0475B]Asc[/color]")] + items
                self._planets_safe(items, cx, cy - dp(3))
            self._label(f"[b]{self.data['code']}[/b]", x0 + s / 2, y0 + s / 2 + dp(10), size=18, color=T.ACCENT)
            self._label(self.data["title"].split(":")[0], x0 + s / 2, y0 + s / 2 - dp(12), size=12,
                        color=T.MUTED, bold=False)

    def _planets_safe(self, items, x, y):
        rows = [items[i:i + 2] for i in range(0, len(items), 2)]
        line_h = sp(13) * 1.3
        top = y + line_h * (len(rows) - 1) / 2
        for i, row in enumerate(rows):
            parts = []
            for p, s in row:
                parts.append(s if p == "Asc" else f"[color={_hex(T.PLANET[p][1])}]{s}[/color]")
            self._label("  ".join(parts), x, top - i * line_h, size=13)


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(v * 255) for v in c[:3])
