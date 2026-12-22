"""Soft raised (neumorphic) widgets with shared shadow images (ui/shadow.py): cards, pills, wells, toggles, bars."""
from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from . import shadow
from . import theme as T


# ---- the soft surface ------------------------------------------------------

class Soft:
    """Mixin: draws a raised or inset rounded surface behind the widget.

    mode: 'raised' (sits up, soft shadow down-right and light up-left), 'inset' (pressed in),
    'flat' (fill only). Change .mode to animate a press.
    """
    radius = NumericProperty(dp(18))
    mode = StringProperty("raised")
    fill = ListProperty(list(T.SURFACE))
    depth = NumericProperty(dp(5))

    def init_soft(self):
        # Redraw once per frame, after layout has settled, not on every move during layout.
        self._soft_later = Clock.create_trigger(self._soft, 0)
        self.bind(pos=self._soft_later, size=self._soft_later, mode=self._soft, fill=self._soft_later,
                  radius=self._soft_later)
        self._soft_later()

    def _soft(self, *_):
        cb = self.canvas.before
        cb.clear()
        r, d = self.radius, self.depth
        pos, size = tuple(self.pos), tuple(self.size)
        shadows = size[0] >= 4 and size[1] >= 4  # nothing to shade before layout gives a size
        with cb:
            if self.mode == "raised" and shadows:
                shadow.outer(pos, size, r, d * 3, (d, -d), T.SHADOW_DARK)
                shadow.outer(pos, size, r, d * 3, (-d, d), T.SHADOW_LIGHT)
            Color(*self.fill)
            RoundedRectangle(pos=pos, size=size, radius=[r])
            if self.mode == "inset" and shadows:
                shadow.inset(pos, size, r, d * 2, (d * 0.6, -d * 0.6), T.SHADOW_DARK)
                shadow.inset(pos, size, r, d * 2, (-d * 0.6, d * 0.6), T.SHADOW_LIGHT)


class Card(Soft, BoxLayout):
    def __init__(self, padding=None, spacing=dp(8), mode="raised", fill=None, radius=dp(22), **kw):
        super().__init__(orientation=kw.pop("orientation", "vertical"), size_hint_y=None, height=0,
                         padding=padding if padding is not None else (dp(18), dp(16)), spacing=spacing, **kw)
        self.mode, self.radius = mode, radius
        if fill:
            self.fill = list(fill)
        self.bind(minimum_height=self.setter("height"))
        self.init_soft()


class Row(BoxLayout):
    def __init__(self, *widgets, height=None, spacing=dp(10), **kw):
        super().__init__(orientation="horizontal", spacing=spacing, size_hint_y=None, height=0, **kw)
        if height is None:
            self.bind(minimum_height=self.setter("height"))
        else:
            self.height = height
        for w in widgets:
            self.add_widget(w)


class Col(BoxLayout):
    def __init__(self, *widgets, spacing=dp(4), **kw):
        super().__init__(orientation="vertical", spacing=spacing, size_hint_y=None, height=0, **kw)
        self.bind(minimum_height=self.setter("height"))
        for w in widgets:
            self.add_widget(w)


# ---- text and icons ----------------------------------------------------------

class Txt(Label):
    """Wrapping label that grows to fit its text."""

    def __init__(self, text="", size=15, color=T.INK, bold=False, markup=False, halign="left", font=None, **kw):
        if font:
            kw["font_name"] = font
        super().__init__(text=text, font_size=sp(size), color=color, bold=bold, markup=markup,
                         size_hint_y=None, height=0, halign=halign, valign="middle", **kw)
        self.bind(width=lambda *_: setattr(self, "text_size", (self.width, None)),
                  texture_size=lambda *_: setattr(self, "height", self.texture_size[1] + dp(2)))


class Icon(Label):
    def __init__(self, name, size=22, color=T.ACCENT, box=None, **kw):
        box = box or dp(size + 8)
        super().__init__(text=T.ICONS.get(name, name), font_name=T.ICON_FONT, font_size=sp(size), color=color,
                         size_hint=(None, None), size=(box, box), halign="center", valign="middle", **kw)


class Well(Soft, Label):
    """A round soft well holding an icon or a planet symbol."""

    def __init__(self, icon=None, planet=None, size=46, color=T.ACCENT, mode="raised", glyph_size=None, **kw):
        if planet:
            sym, color = T.PLANET.get(planet, ("✦", T.ACCENT))
            text, font, gs = sym, T.SYMBOL_FONT, glyph_size or size * 0.5
        else:
            text, font, gs = T.ICONS.get(icon, icon or ""), T.ICON_FONT, glyph_size or size * 0.48
        super().__init__(text=text, font_name=font, font_size=sp(gs), color=color, size_hint=(None, None),
                         size=(dp(size), dp(size)), halign="center", valign="middle", **kw)
        self.radius, self.mode, self.depth = dp(size) / 2, mode, dp(3)
        self.init_soft()


class Dot(Widget):
    def __init__(self, color, size=10, **kw):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        with self.canvas:
            Color(*color)
            self._e = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=lambda *_: setattr(self._e, "pos", self.pos))


# ---- tappable things ---------------------------------------------------------

class Pressable(ButtonBehavior):
    """Press feedback: the surface sinks in while held, springs back on release."""
    text = StringProperty("")

    def on_press(self):
        self.mode = "inset"

    def on_release(self):
        self.mode = "raised"
        if getattr(self, "action", None):
            self.action()

    def on_touch_up(self, touch):
        r = super().on_touch_up(touch)
        if self.mode == "inset" and self.state == "normal":
            self.mode = "raised"
        return r


class Tile(Pressable, Soft, BoxLayout):
    """A raised row: icon well, title, optional subtitle, optional badge, chevron."""

    def __init__(self, title, action, icon=None, planet=None, sub=None, badge=None, chevron=True,
                 icon_color=T.ACCENT, height=None, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, padding=(dp(14), dp(10)), spacing=dp(12), **kw)
        self.text, self.action = title, action
        self.radius = dp(20)
        if icon or planet:
            w = Well(icon=icon, planet=planet, size=40, color=icon_color, mode="inset")
            box = BoxLayout(size_hint=(None, 1), width=dp(42))
            box.add_widget(Widget())
            box.add_widget(w)
            box.add_widget(Widget())
            box.orientation = "vertical"
            self.add_widget(box)
        col = Col(spacing=dp(2))
        col.size_hint_y = None
        self.title = Txt(title, size=16, bold=True)
        col.add_widget(self.title)
        if sub:
            col.add_widget(Txt(sub, size=13, color=T.MUTED))
        mid = BoxLayout(orientation="vertical")
        mid.add_widget(Widget())
        mid.add_widget(col)
        mid.add_widget(Widget())
        self.add_widget(mid)
        if badge:
            b = Label(text=str(badge), bold=True, font_size=sp(13), color=T.WHITE, size_hint=(None, None),
                      size=(dp(26), dp(26)))
            with b.canvas.before:
                Color(*T.TONE["hard"])
                b._bg = Ellipse(pos=b.pos, size=b.size)
            b.bind(pos=lambda *_: setattr(b._bg, "pos", b.pos))
            wrap = BoxLayout(orientation="vertical", size_hint=(None, 1), width=dp(28))
            wrap.add_widget(Widget())
            wrap.add_widget(b)
            wrap.add_widget(Widget())
            self.add_widget(wrap)
        if chevron:
            self.add_widget(Icon("chevron-right", size=22, color=T.FAINT, box=dp(24)))
        if height:
            self.height = height
        else:
            col.bind(height=lambda *_: setattr(self, "height", max(dp(62), col.height + dp(24))))
            self.height = dp(62)
        self.init_soft()


class Pill(Pressable, Soft, Label):
    """Rounded button. primary=True: filled accent with white text."""

    def __init__(self, text, action, primary=False, icon=None, height=50, size=16, color=None, **kw):
        label = f"[font={T.ICON_FONT}]{T.ICONS[icon]}[/font]  {text}" if icon else text
        super().__init__(text=label, markup=True, bold=True, font_size=sp(size), size_hint_y=None,
                         height=dp(height), color=color or (T.WHITE if primary else T.ACCENT),
                         halign="center", valign="middle", **kw)
        self.plain = text
        self.action = action
        self.radius = dp(height) / 2
        if primary:
            self.fill = list(T.ACCENT)
        self.bind(width=lambda *_: setattr(self, "text_size", (self.width - dp(16), None)))
        self.init_soft()

    def flash(self, text, seconds=1.6):
        """Micro-interaction: show a short confirmation, then go back."""
        old = self.text
        self.text = f"[font={T.ICON_FONT}]{T.ICONS['check']}[/font]  {text}"
        from kivy.clock import Clock
        Clock.schedule_once(lambda *_: setattr(self, "text", old), seconds)


class Chip(Pressable, Soft, BoxLayout):
    """A small pill with a coloured dot; selected chips sink in."""
    selected = BooleanProperty(False)

    def __init__(self, text, action, dot=None, selected=False, **kw):
        super().__init__(orientation="horizontal", size_hint=(None, None), height=dp(38),
                         padding=(dp(12), 0), spacing=dp(6), **kw)
        self.text, self.action, self.radius, self.depth = text, action, dp(19), dp(3)
        if dot:
            w = BoxLayout(orientation="vertical", size_hint=(None, 1), width=dp(9))
            w.add_widget(Widget())
            w.add_widget(Dot(dot, 8))
            w.add_widget(Widget())
            self.add_widget(w)
        lab = Label(text=text, bold=True, font_size=sp(14), color=T.INK, size_hint=(None, 1))
        lab.bind(texture_size=lambda *_: setattr(lab, "width", lab.texture_size[0]))
        self.add_widget(lab)
        lab.bind(width=lambda *_: setattr(self, "width", lab.width + dp(24) + (dp(15) if dot else 0)))
        self.selected = selected
        self.bind(selected=lambda *_: setattr(self, "mode", "inset" if self.selected else "raised"))
        self.mode = "inset" if selected else "raised"
        self.init_soft()

    def on_release(self):
        self.mode = "inset" if self.selected else "raised"
        if self.action:
            self.action()


# ---- measures ----------------------------------------------------------------

class Bar(Soft, Widget):
    """Inset track with a coloured fill (0..1)."""
    value = NumericProperty(0)

    def __init__(self, value, color, height=12, **kw):
        super().__init__(size_hint_y=None, height=dp(height), **kw)
        self.mode, self.radius, self.depth, self.color = "inset", dp(height) / 2, dp(2), color
        self.init_soft()
        with self.canvas:
            Color(*color)
            self._fill = RoundedRectangle(radius=[dp(height) / 2])
        self.bind(pos=self._draw, size=self._draw, value=self._draw)
        self.value = 0
        Animation(value=max(0.04, min(1, value)), d=0.6, t="out_cubic").start(self)

    def _draw(self, *_):
        self._fill.pos = self.pos
        self._fill.size = (self.width * self.value, self.height)


class Ring(Widget):
    """Score ring: soft inset circle with a coloured arc (0..1) and a number in the middle."""
    value = NumericProperty(0)

    def __init__(self, value, color, label="", size=96, **kw):
        super().__init__(size_hint=(None, None), size=(dp(size), dp(size)), **kw)
        self.color, self.target = color, max(0.02, min(1, value))
        self.lab = Label(text=label, bold=True, font_size=sp(size * 0.26), color=T.INK)
        self.add_widget(self.lab)
        self.bind(pos=self._draw, size=self._draw, value=self._draw)
        Animation(value=self.target, d=0.9, t="out_cubic").start(self)

    def _draw(self, *_):
        self.canvas.before.clear()
        cx, cy, r = self.center_x, self.center_y, self.width / 2 - dp(8)
        with self.canvas.before:
            Color(*T.SHADOW_DARK)
            Line(circle=(cx, cy, r), width=dp(7))
            Color(*T.SURFACE)
            Line(circle=(cx, cy, r), width=dp(5.5))
            Color(*self.color)
            Line(circle=(cx, cy, r, 0, 360 * self.value), width=dp(5.5), cap="round")
        self.lab.center = self.center


# ---- inputs -------------------------------------------------------------------

class Field(Soft, BoxLayout):
    """Inset text box."""

    def __init__(self, hint, digits=0, height=52, multiline=False, center=False, size=17, **kw):
        super().__init__(size_hint_y=None, height=dp(height), padding=(dp(4) if center else dp(14), dp(6)), **kw)
        self.mode, self.radius, self.depth = "inset", dp(16), dp(4)
        self.input = TextInput(hint_text=hint, multiline=multiline, background_normal="", background_active="",
                               background_color=(0, 0, 0, 0), foreground_color=T.INK, hint_text_color=T.FAINT,
                               cursor_color=T.ACCENT, font_size=sp(size), write_tab=False,
                               halign="left",
                               padding=(0 if center else dp(2), max(0, (dp(height) - dp(12) - sp(size) * 1.25) / 2)))
        if digits:
            self.input.input_type, self.input.input_filter = "number", "int"
        self.input.maxlen, self.input.next_box = digits or 0, None
        self.input.bind(text=self._limit)
        self.add_widget(self.input)
        self.init_soft()
        if center:  # small boxes: shrink the text so the hint (DD, MM, YYYY, HH) always fits, then centre it
            self.base_size = sp(size)
            self.input.bind(width=self._fit, text=self._fit)

    def _fit(self, *_):
        from kivy.core.text import Label as CoreLabel
        ti = self.input
        room = ti.width - ti.padding[0] - ti.padding[2] - dp(6)
        fs = self.base_size
        sample = max(ti.hint_text, "8" * max(ti.maxlen, 2), key=len)
        while fs > sp(10):
            lab = CoreLabel(text=sample, font_size=fs)
            lab.refresh()
            if lab.texture.width <= room:
                break
            fs -= 1
        ti.font_size = fs
        # Centre by padding rather than halign: Kivy's centred hint text can be cut off on phones.
        shown = CoreLabel(text=ti.text or ti.hint_text, font_size=fs)
        shown.refresh()
        left = max(dp(2), (ti.width - shown.texture.width) / 2 - dp(1))
        ti.padding = (left, max(0, (self.height - dp(12) - fs * 1.25) / 2), dp(2), 0)

    def _limit(self, inst, val):
        if inst.maxlen and len(val) > inst.maxlen:
            inst.text = val[:inst.maxlen]
        elif inst.maxlen and len(val) == inst.maxlen and inst.next_box is not None and inst.focus:
            inst.next_box.focus = True  # jump to the next box like a phone form

    @property
    def text(self):
        return self.input.text

    @text.setter
    def text(self, v):
        self.input.text = v


class Segmented(Soft, BoxLayout):
    """Inset track with options; the chosen one rises as a soft knob (the AM/PM switch)."""
    value = StringProperty("")

    def __init__(self, options, on_change=None, height=52, **kw):
        super().__init__(size_hint_y=None, height=dp(height), padding=dp(5), spacing=dp(5), **kw)
        self.mode, self.radius, self.depth = "inset", dp(height) / 2, dp(4)
        self.on_change, self.knobs = on_change, {}
        for o in options:
            k = Knob(o, lambda o=o: self.choose(o))
            self.knobs[o] = k
            self.add_widget(k)
        self.init_soft()

    def choose(self, o):
        self.value = "" if self.value == o else o  # tap again to clear
        for name, k in self.knobs.items():
            k.on = name == self.value
        if self.on_change:
            self.on_change()


class Knob(ButtonBehavior, Soft, Label):
    on = BooleanProperty(False)

    def __init__(self, text, action, **kw):
        super().__init__(text=text, bold=True, font_size=sp(16), color=T.MUTED, **kw)
        self.action, self.radius, self.depth = action, dp(21), dp(3)
        self.fill = list(T.BG)
        self.mode = "flat"
        self.bind(on=self._look)
        self.init_soft()

    def _look(self, *_):
        self.mode = "raised" if self.on else "flat"
        self.fill = list(T.SURFACE if self.on else T.BG)
        self.color = T.ACCENT if self.on else T.MUTED

    def on_release(self):
        self.action()


class Stepper(BoxLayout):
    """A number box with soft up/down chevrons (like a time picker)."""

    def __init__(self, hint, lo, hi, digits=2, wrap=True, on_change=None, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(56), spacing=dp(2), **kw)
        self.lo, self.hi, self.wrap, self.on_change = lo, hi, wrap, on_change
        self.field = Field(hint, digits=digits, center=True, size=20, height=56)
        self.add_widget(self.field)
        btns = BoxLayout(orientation="vertical", size_hint=(None, 1), width=dp(26))
        for name, step in (("chev-up", 1), ("chev-down", -1)):
            b = IconTap(name, lambda s=step: self.step(s), size=22)
            btns.add_widget(b)
        self.add_widget(btns)

    def step(self, s):
        t = self.field.text
        v = int(t) + s if t.isdigit() else (self.lo if s > 0 else self.hi)
        if v > self.hi:
            v = self.lo if self.wrap else self.hi
        if v < self.lo:
            v = self.hi if self.wrap else self.lo
        self.field.text = f"{v:02d}" if self.field.input.maxlen == 2 else str(v)
        if self.on_change:
            self.on_change()


class IconTap(ButtonBehavior, Label):
    def __init__(self, icon, action, size=24, color=T.ACCENT, **kw):
        super().__init__(text=T.ICONS[icon], font_name=T.ICON_FONT, font_size=sp(size), color=color, **kw)
        self.action, self.icon = action, icon

    def on_press(self):
        self.opacity = 0.5

    def on_release(self):
        self.opacity = 1
        self.action()


class Cell(Soft, BoxLayout):
    """A fixed-size soft box (grid cells)."""

    def __init__(self, mode="raised", radius=dp(16), **kw):
        super().__init__(**kw)
        self.mode, self.radius, self.depth = mode, radius, dp(3)
        self.init_soft()


class CheckRow(ButtonBehavior, BoxLayout):
    """A tick box with its sentence; starts unticked unless told otherwise. The whole row is the target."""
    checked = BooleanProperty(False)

    def __init__(self, text, checked=False, **kw):
        super().__init__(orientation="horizontal", size_hint_y=None, spacing=dp(12), **kw)
        self.box = Well(icon="check", size=34, color=T.WHITE, mode="inset", glyph_size=18)
        self.box.pos_hint = {"center_y": 0.5}
        self.add_widget(self.box)
        self.label = Txt(text, size=14)
        self.label.pos_hint = {"center_y": 0.5}
        self.add_widget(self.label)
        self.label.bind(height=lambda *_: setattr(self, "height", max(dp(46), self.label.height + dp(12))))
        self.bind(checked=self._look)
        self.checked = checked
        self._look()

    def _look(self, *_):
        on = self.checked
        self.box.mode = "flat" if on else "inset"
        self.box.fill = list(T.ACCENT if on else T.SURFACE)
        self.box.color = T.WHITE if on else (0, 0, 0, 0)

    def on_release(self):
        self.checked = not self.checked
