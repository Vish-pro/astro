"""Cheap soft shadows: a few small shared textures stretched as 9-slice images.

Kivy's BoxShadow gives every widget its own off-screen buffer the size of the widget, and
rebuilds it whenever the widget moves or resizes during layout. A page with a few hundred
soft widgets then holds hundreds of large textures, which makes building and scrolling
pages slow on phones. Here each distinct (radius, blur, offset, colour) shadow is worked
out once, in pure Python, as a small texture, and every widget reuses it.

The falloff copies Kivy's BoxShadow shader (rounded-box distance through a sigmoid), so the
look stays the same.
"""
from __future__ import annotations

import math

from kivy.graphics import BorderImage, Color, Rectangle
from kivy.graphics.texture import Texture

_CACHE: dict = {}


def _sdf(px: float, py: float, hx: float, hy: float, r: float) -> float:
    """Signed distance from a point to a rounded box centred at 0 with half-size hx, hy."""
    r = min(r, hx, hy)
    qx, qy = abs(px) - hx + r, abs(py) - hy + r
    out = math.hypot(max(qx, 0.0), max(qy, 0.0))
    return min(max(qx, qy), 0.0) + out - r


def _sig(x: float) -> float:
    if x > 40:
        return 1.0
    if x < -40:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


RES = 0.5  # shadows are soft, so half-resolution textures look the same and build 4x faster


def _texture(w: float, h: float, alpha) -> Texture:
    """A white texture covering w x h screen pixels at RES, alpha from alpha(x, y) in screen pixels."""
    tw, th = max(2, int(math.ceil(w * RES))), max(2, int(math.ceil(h * RES)))
    buf = bytearray(tw * th * 4)
    i = 0
    for y in range(th):
        py = (y + 0.5) / RES
        for x in range(tw):
            a = alpha((x + 0.5) / RES, py)
            buf[i] = buf[i + 1] = buf[i + 2] = 255
            buf[i + 3] = 0 if a <= 0 else 255 if a >= 1 else int(a * 255 + 0.5)
            i += 4
    tex = Texture.create(size=(tw, th), colorfmt="rgba")
    tex.blit_buffer(bytes(buf), colorfmt="rgba", bufferfmt="ubyte")
    tex.mag_filter = tex.min_filter = "linear"
    return tex


def _outer_tex(r: int, blur: int, strength: float):
    """One outer-shadow template per radius, blur and strength: a (2r+4)-wide box plus blur room."""
    key = ("o", r, blur, round(strength, 3))
    if key not in _CACHE:
        e = int(math.ceil(blur * 1.5 + 2))
        box = 2 * r + 4
        side = box + 2 * e
        scale = max(1.0, blur) / 4.0

        def a(x, y):
            d = _sdf(x - side / 2, y - side / 2, box / 2, box / 2, r)
            return (1.0 - _sig(d / scale)) * strength

        _CACHE[key] = (_texture(side, side, a), e, side)
    return _CACHE[key]


def _inset_tex(r: int, blur: int, ox: int, oy: int):
    """One inner-shadow template per radius, blur and offset, cut to its rounded outline."""
    key = ("i", r, blur, ox, oy)
    if key not in _CACHE:
        edge = r + 2 * blur + max(abs(ox), abs(oy))
        side = 2 * edge + 4
        scale = max(1.0, blur) / 4.0
        hx = side / 2 - blur
        rr = max(0.0, r - blur)

        def a(x, y):
            px, py = x - side / 2, y - side / 2
            inside = _sdf(px, py, side / 2, side / 2, r)
            cover = min(1.0, max(0.0, 0.5 - inside))
            if cover <= 0:
                return 0.0
            d = _sdf(px - ox, py - oy, hx, hx, rr) - blur
            return _sig(d / scale) * cover

        _CACHE[key] = (_texture(side, side, a), edge + 2, side)
    return _CACHE[key]


def _nine(tex, k: float, side: float, pos, size):
    """Stretch a square template over pos/size, keeping k screen pixels of corner on each end.

    A side shorter than two corners shrinks the corners to fit (a round well is drawn from the
    same template as a card, scaled down a little).
    """
    w, h = size
    kt = k * tex.width / side  # the same border in texture pixels
    kx = min(k, w / 2)
    ky = min(k, h / 2)
    return BorderImage(texture=tex, pos=pos, size=size, border=(kt, kt, kt, kt), display_border=(ky, kx, ky, kx))


def _q(radius: float) -> int:
    """Round a corner radius to 4 px steps so nearby sizes share one texture."""
    return max(4, int(round(radius / 4.0)) * 4)


def outer(pos, size, radius, blur, offset, color):
    """Canvas instructions for an outer shadow behind a rounded box."""
    x, y = pos
    w, h = size
    r, b = _q(radius), max(1, int(round(blur)))
    tex, e, side = _outer_tex(r, b, min(1.0, 2.0 * color[3]))
    col = Color(color[0], color[1], color[2], 1.0)
    img = _nine(tex, e + r + 2, side, (x + offset[0] - e, y + offset[1] - e), (w + 2 * e, h + 2 * e))
    return col, img


def inset(pos, size, radius, blur, offset, color):
    """Canvas instructions for a shadow pressed into a rounded box."""
    w, h = size
    r, b = _q(radius), max(1, int(round(blur)))
    tex, k, side = _inset_tex(r, b, int(round(offset[0])), int(round(offset[1])))
    return Color(*color), _nine(tex, k, side, pos, size)


def cache_size() -> int:
    return len(_CACHE)


# ---- for the calibration script ------------------------------------------------------------
# Instructions made inside a "with canvas:" block are added to that canvas by Kivy itself.
def draw_outer_demo(widget, x, y, w, h, r, d):
    from kivy.graphics import RoundedRectangle
    with widget.canvas:
        outer((x, y), (w, h), r, d * 3, (d, -d), (0.64, 0.68, 0.78, 0.55))
        outer((x, y), (w, h), r, d * 3, (-d, d), (1, 1, 1, 0.95))
        Color(0.91, 0.92, 0.95, 1)
        RoundedRectangle(pos=(x, y), size=(w, h), radius=[r])


def draw_inset_demo(widget, x, y, w, h, r, d):
    from kivy.graphics import RoundedRectangle
    with widget.canvas:
        Color(0.91, 0.92, 0.95, 1)
        RoundedRectangle(pos=(x, y), size=(w, h), radius=[r])
        inset((x, y), (w, h), r, d * 2, (d * .6, -d * .6), (0.64, 0.68, 0.78, 0.55))
        inset((x, y), (w, h), r, d * 2, (-d * .6, d * .6), (1, 1, 1, 0.95))
