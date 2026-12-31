"""Astro: the Android app around the Vedic astrology engine.

Enter date, time and place of birth; the charts are built behind the scenes. A side menu
leads to the home dashboard, questions, the transit timeline, charts, dasha periods,
panchang and numerology. No AI, no internet: every answer comes from the rules in rules/.
"""
from __future__ import annotations
import re

import os
import threading
import time
import traceback
from datetime import date, datetime

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.logger import Logger
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.stacklayout import StackLayout
from kivy.uix.widget import Widget

import appcore
import pagecache
import profiles
from jyotish import places as _places
from ui import theme as T
from ui.chart import ChartView
from ui.widgets import (Bar, Card, CheckRow, Cell, Chip, Col, Dot, Field, Icon, IconTap, Pill, Ring, Row, Segmented,
                        Stepper, Tile, Txt, Well)

APP_VERSION = "0.24"
TOPIC_ICON = {"career": "briefcase-outline", "business": "chart-timeline", "money": "cash", "property": "pin",
              "marriage": "heart-outline", "relationship": "heart-outline", "children": "cake",
              "education": "report", "travel": "airplane", "legal": "shield", "family": "home",
              "wellbeing": "lightning-bolt", "spiritual": "sparkle", "general": "compass"}
BAND_WORD = {"favourable": "Favourable", "mixed": "Mixed", "unfavourable": "Unfavourable"}
BAND_ICON = {"good": "check-circle", "mixed": "alert-circle", "hard": "close-circle"}


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("[", "&bl;").replace("]", "&br;")


def hexc(rgba) -> str:
    return "#" + "".join(f"{int(round(c * 255)):02x}" for c in rgba[:3])


def chips(items):
    """A wrapping row of chips."""
    box = StackLayout(size_hint_y=None, spacing=dp(8), padding=(dp(2), dp(4)))
    box.bind(minimum_height=box.setter("height"))
    for w in items:
        box.add_widget(w)
    return box


def info_chip(text, dot=None):
    return Chip(text, None, dot=dot)


def centered(w):
    """Centre a widget vertically in a row; a fixed-width widget keeps its width."""
    if w.size_hint_y is None:
        # A widget with its own height: centre it with pos_hint, so the row still counts that height
        # (a wrapping box with no height would let the row shrink and the text spill out of its card).
        w.pos_hint = {"center_y": 0.5}
        return w
    box = BoxLayout(orientation="vertical")
    if w.size_hint_x is None:
        box.size_hint_x, box.width = None, w.width
    box.add_widget(Widget())
    box.add_widget(w)
    box.add_widget(Widget())
    return box


def source_name(src: str) -> str:
    """Turn the rule file's short citation into words a reader understands."""
    src = (src or "").strip()
    if src in ("CL", "gochar"):
        return "classical transit rules (Phaladeepika, ch. 26)"
    if src.startswith("BPHS"):
        return "Brihat Parashara Hora Shastra" + src[4:].replace(" ", ", ch. ", 1)
    m = re.match(r"V(\d+)\s+(.+)", src)
    if m:
        return f"teaching video {m.group(1)}, at {m.group(2)}"
    return src


class Root(FloatLayout):
    """The app's top layer. Logs where each tap lands and whether something took it."""

    def on_touch_down(self, touch):
        app = App.get_running_app()
        if app is not None and getattr(app, "taps_blocked", lambda: False)():
            # A page is opening or loading: swallow the tap so a quick second tap cannot open the
            # page after this one.
            Logger.info(f"Astro: tap ignored while a page opens ({touch.x:.0f}, {touch.y:.0f})")
            return True
        took = super().on_touch_down(touch)
        Logger.info(f"Astro: tap at ({touch.x:.0f}, {touch.y:.0f}) of {self.width:.0f}x{self.height:.0f}, "
                    f"handled={bool(took)}")
        return took


class Scrim(ButtonBehavior, Widget):
    """The dimmed layer behind the side menu. It only catches taps while the menu is open."""
    active = False

    def on_touch_down(self, touch):
        if not self.active:
            return False  # let the tap reach the page underneath
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        return super().on_touch_move(touch) if self.active else False

    def on_touch_up(self, touch):
        return super().on_touch_up(touch) if self.active else False


class DateBoxes(Col):
    """Day, month and year boxes on the number pad, with a line that reads the date back."""

    def __init__(self, what, years=(1800, 2100), **kw):
        super().__init__(spacing=dp(6), **kw)
        self.what, self.years, self.on_change = what, years, None
        self.dd, self.mm, self.yy = (Field(h, digits=n, center=True, size=19) for h, n in
                                     (("DD", 2), ("MM", 2), ("YYYY", 4)))
        self.dd.size_hint_x, self.mm.size_hint_x, self.yy.size_hint_x = 0.28, 0.28, 0.44
        self.dd.input.next_box, self.mm.input.next_box = self.mm.input, self.yy.input
        self.add_widget(Row(self.dd, self.mm, self.yy, height=dp(52)))
        self.echo = Txt("", size=13, color=T.MUTED)
        self.add_widget(self.echo)
        for f in (self.dd, self.mm, self.yy):
            f.input.bind(text=lambda *_: self._echo())

    def empty(self) -> bool:
        return not (self.dd.text or self.mm.text or self.yy.text)

    def value(self):
        return appcore.build_date(self.dd.text, self.mm.text, self.yy.text, self.what, self.years)

    def set(self, d):
        self.dd.text, self.mm.text, self.yy.text = f"{d.day:02d}", f"{d.month:02d}", str(d.year)

    def _echo(self):
        if self.on_change:
            self.on_change()
        if len(self.yy.text) < 4 or not (self.dd.text and self.mm.text):
            self.echo.text, self.echo.color = "", T.MUTED
            return
        try:
            self.echo.text, self.echo.color = f"{self.value():%A, %d %B %Y}", T.ACCENT
        except ValueError as e:
            self.echo.text, self.echo.color = str(e), T.TONE["hard"]


class TimeBoxes(Col):
    """Hour and minute with soft up/down chevrons, plus an AM/PM switch; reads the time back."""

    def __init__(self, **kw):
        super().__init__(spacing=dp(6), **kw)
        self.on_change = None
        self.hh = Stepper("HH", 1, 12, on_change=self._echo)
        self.mi = Stepper("MM", 0, 59, on_change=self._echo)
        self.hh.field.input.next_box = self.mi.field.input
        self.seg = Segmented(["AM", "PM"], on_change=self._echo, height=56)
        self.hh.size_hint_x, self.mi.size_hint_x, self.seg.size_hint_x = 0.33, 0.33, 0.34
        self.add_widget(Row(self.hh, self.mi, self.seg, height=dp(56), spacing=dp(8)))
        self.echo = Txt("", size=13, color=T.MUTED)
        self.add_widget(self.echo)
        for f in (self.hh.field, self.mi.field):
            f.input.bind(text=lambda *_: self._echo())

    def ampm(self):
        return self.seg.value or None

    def value(self) -> str:
        return appcore.build_time(self.hh.field.text, self.mi.field.text, self.ampm())

    def set(self, hm: str):
        h, m = map(int, hm.split(":"))
        self.hh.field.text, self.mi.field.text = str((h % 12) or 12), f"{m:02d}"
        want = "PM" if h >= 12 else "AM"
        if self.seg.value != want:
            self.seg.choose(want)

    def _echo(self):
        if self.on_change:
            self.on_change()
        if not self.hh.field.text:
            self.echo.text, self.echo.color = "Pick AM or PM, or type 24-hour time like 16:20.", T.MUTED
            return
        try:
            v = self.value()
            self.echo.text, self.echo.color = f"Time of birth: {appcore.show_time(v)} ({v})", T.ACCENT
        except ValueError as e:
            self.echo.text, self.echo.color = str(e), T.TONE["hard"]


class AstroApp(App):
    title = "Astro"

    # ---------------------------------------------------------------- frame
    def build(self):
        Window.clearcolor = T.BG
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._on_key)
        self.person: appcore.Person | None = None
        self.picked_place = None
        self.busy = False
        self.is_root = False
        self.sync = getattr(self, "sync", False)  # tests run engine work inline
        self.event_dates: dict = {}
        self.recent: list[dict] = []
        self.stack: list = []
        self.cache: dict = {}
        self.store = profiles.Store(os.environ.get("ASTRO_DATA") or self.user_data_dir)
        self.editing = None
        self.people_sheet = None
        Clock.schedule_once(lambda *_: self._send_queued(), 3)
        self.root_widget = Root()
        main = BoxLayout(orientation="vertical")
        self.bar = BoxLayout(size_hint_y=None, height=dp(64), padding=(dp(12), dp(8)), spacing=dp(10))
        self.bar_btn = IconTap("menu", self.bar_press, size=28)
        self.bar_btn.size_hint_x, self.bar_btn.width = None, dp(44)
        self.bar_title = Label(text="Astro", bold=True, font_size=sp(21), color=T.INK, halign="left",
                               valign="middle", shorten=True)
        self.bar_title.bind(size=lambda *_: setattr(self.bar_title, "text_size", self.bar_title.size))
        self.bar.add_widget(self.bar_btn)
        self.bar.add_widget(self.bar_title)
        self.bar_person = IconTap("account", self.open_people, size=26)
        self.bar_person.size_hint_x, self.bar_person.width = None, dp(44)
        self.bar_person.opacity = 0
        self.bar.add_widget(self.bar_person)
        main.add_widget(self.bar)
        # A finger that moves 8 dp starts a scroll even on top of a tappable card; the bar can be dragged.
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(6), bar_color=T.rgba(T.ACCENT, 0.55),
                                 bar_inactive_color=T.rgba(T.ACCENT, 0.25), scroll_type=["content", "bars"],
                                 scroll_distance=dp(8), scroll_timeout=200)
        self.col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(16),
                             padding=(dp(18), dp(10), dp(18), dp(36)))
        self.col.bind(minimum_height=self.col.setter("height"))
        self.scroll.add_widget(self.col)
        main.add_widget(self.scroll)
        self.root_widget.add_widget(main)
        self._build_drawer()
        if not self.sync:
            threading.Thread(target=self._prepare_last_person, daemon=True).start()
        self.go(self.show_birth)
        return self.root_widget

    # ---------------------------------------------------------------- pages worked out ahead
    @property
    def data_dir(self):
        return os.environ.get("ASTRO_DATA") or self.user_data_dir

    def page_jobs(self, pr):
        """Every page's engine work for one person, under the same keys the pages look up."""
        d = date.today()
        now = datetime.now(pr.tz)
        first = now.year + (1 if now.month >= 11 else 0)  # the years the menu and home page offer
        years = sorted({now.year, first, first + 1})
        jobs = [(("page", "home", d), lambda: appcore.home_view(pr)),
                (("page", "today", d), lambda: appcore.day_view(pr)),
                (("page", "dasha", d), lambda: appcore.dasha_view(pr)),
                (("page", "months", d), lambda: self._months_work(pr))]
        jobs += [(("year", y, True), lambda y=y: appcore.transit_cards(pr, date(y, 1, 1), date(y + 1, 1, 1), True))
                 for y in years]
        jobs += [(("page", "lagna", d), lambda: appcore.lagna_report_view(pr)),
                 (("personality+body", pr.born, pr.time_hm, pr.place.name), lambda: appcore.personality_view(pr)),
                 (("page", "doshas", d), lambda: appcore.doshas_view(pr)),
                 (("page", "yogas", d), lambda: appcore.yogas_view(pr)),
                 (("page", "panchang", d), lambda: appcore.panchang_view(pr)),
                 (("page", "numerology", d), lambda: appcore.numerology_view(pr))]
        return jobs

    def start_cache(self):
        """Read this person's saved pages, then work out the missing ones in the background and save
        them, so later taps open at once (the pages a person has seen before open at once next time too)."""
        pr = self.person
        self.cache = {}
        if pr is None:
            return
        sig = pagecache.signature(pr)
        self.cache = cache = pagecache.load(self.data_dir, sig, APP_VERSION)
        if self.sync:
            return
        threading.Thread(target=self._fill_cache, args=(pr, cache, sig), daemon=True).start()

    def _fill_cache(self, pr, cache, sig):
        t0, done = time.monotonic(), 0
        for key, work in self.page_jobs(pr):
            if self.person is not pr or self.cache is not cache:
                return  # someone else was picked meanwhile
            if key in cache:
                continue
            try:
                cache.setdefault(key, work())
                done += 1
            except Exception:
                Logger.warning("Astro: could not work out a page ahead:\n" + traceback.format_exc(limit=2))
            time.sleep(0.01)  # let the screen draw between pages
        pagecache.save(self.data_dir, sig, APP_VERSION, cache)
        Logger.info(f"Astro: pages ready ahead ({done} worked out) in {time.monotonic() - t0:.2f} s")

    def _prepare_last_person(self):
        """At start-up, work out the pages of the person used last, so picking them opens at once."""
        appcore.warm_up()
        if not self.store.items or self.person is not None:
            return
        p = self.store.items[0]
        try:
            hit = _places.PlaceHit(p.place, p.lat, p.lon, p.tz, p.country, p.admin1, 0)
            pr = appcore.make_person(date.fromisoformat(p.born), p.time_hm, hit, p.name)
        except Exception:
            return
        sig = pagecache.signature(pr)
        cache = pagecache.load(self.data_dir, sig, APP_VERSION)
        t0, done = time.monotonic(), 0
        for key, work in self.page_jobs(pr):
            if self.person is not None:
                break  # they picked someone; start_cache takes over
            if key not in cache:
                try:
                    cache[key] = work()
                    done += 1
                except Exception:
                    pass
                time.sleep(0.01)
        pagecache.save(self.data_dir, sig, APP_VERSION, cache)
        Logger.info(f"Astro: last person's pages ready ({done} worked out) in {time.monotonic() - t0:.2f} s")

    @property
    def page(self):  # app.page.col is the page column
        return self

    def add(self, w):
        self.col.add_widget(w)
        return w

    def header(self, title, root=False, sub=None):
        self.gen = getattr(self, "gen", 0) + 1   # pages drawn in steps stop when a new page opens
        self.col.clear_widgets()
        self.to_top()
        self.bar_title.text = title
        self.is_root = root
        can_back = len(self.stack) > 1 and not root
        self.bar_btn.icon = "back" if can_back else "menu"
        self.bar_btn.text = T.ICONS[self.bar_btn.icon]
        self.bar_btn.opacity = 1 if (self.person or can_back) else 0
        self.bar_person.opacity = 1 if self.person else 0
        self.bar_person.disabled = not self.person
        if sub:
            self.add(Txt(sub, size=14, color=T.MUTED))

    def to_top(self, *_):
        """Show a new page from its top. Kivy can keep an old scroll offset once the content
        changes height, so set it now and again after the page has been laid out."""
        sc = self.scroll
        if sc.effect_y is not None:
            # Kivy keeps the top of the page at effect_y.max (min is the bottom), so park it there.
            sc.effect_y.velocity = 0
            sc.effect_y.value = sc.effect_y.max
        sc.scroll_y = 1
        if not _:
            Clock.schedule_once(self.to_top, 0)
            Clock.schedule_once(self.to_top, 0.15)

    def bar_press(self):
        Logger.info(f"Astro: bar button ({self.bar_btn.icon}) on {self.bar_title.text!r}")
        if self.bar_btn.icon == "back":
            self.back()
        elif self.person:
            self.open_drawer()

    def section(self, text, icon=None):
        r = Row(height=dp(30), spacing=dp(6))
        if icon:
            r.add_widget(Icon(icon, size=18, color=T.ACCENT, box=dp(24)))
        lab = Label(text=text, bold=True, font_size=sp(17), color=T.INK, halign="left", valign="middle")
        lab.bind(size=lambda *_: setattr(lab, "text_size", lab.size))
        r.add_widget(lab)
        self.add(r)

    # ---------------------------------------------------------------- navigation
    def taps_blocked(self) -> bool:
        return self.busy or time.monotonic() < getattr(self, "lock_until", 0.0)

    def hold_taps(self, seconds: float = 0.8):
        """Ignore taps for a moment after a page change (double taps)."""
        self.lock_until = time.monotonic() + seconds

    def go(self, render):
        self.hold_taps()
        self.stack.append(render)
        render()
        Logger.info(f"Astro: page {self.bar_title.text!r}, depth {len(self.stack)}")

    def back(self) -> bool:
        if self.busy or len(self.stack) <= 1:
            return False
        self.hold_taps()
        self.stack.pop()
        self.stack[-1]()
        return True

    def home(self):
        self.hold_taps()
        self.close_drawer(animate=False)
        self.stack = [self.show_birth, self.show_home]
        self.show_home()

    def open_root(self, render):
        """A destination from the side menu: Back from there goes home."""
        self.close_drawer(animate=False)
        if render == self.show_home:
            return self.home()
        self.stack = [self.show_birth, self.show_home]
        self.go(render)

    def _on_key(self, _win, key, *_):
        if key != 27:  # Android back key
            return False
        if self.drawer_open:
            self.close_drawer()
            return True
        if self.busy:
            return True  # ignore while working, instead of closing the app
        if self.person and len(self.stack) == 2 and getattr(self.stack[-1], "origin", self.stack[-1]) == self.show_home:
            # On home: a second press within two seconds leaves the app, so one stray press doesn't.
            now = Clock.get_time()
            if now - getattr(self, "_last_back", -10) < 2:
                return False
            self._last_back = now
            self.toast("Press back again to close Astro")
            return True
        return self.back()

    def toast(self, text, seconds=2):
        lab = Label(text=text, font_size=sp(14), color=T.WHITE, size_hint=(None, None), bold=True)
        lab.texture_update()
        lab.size = (lab.texture_size[0] + dp(32), lab.texture_size[1] + dp(18))
        lab.pos = ((Window.width - lab.width) / 2, dp(48))
        with lab.canvas.before:
            Color(*T.INK[:3], 0.9)
            from kivy.graphics import RoundedRectangle
            RoundedRectangle(pos=lab.pos, size=lab.size, radius=[lab.height / 2])
        self.root_widget.add_widget(lab)
        Clock.schedule_once(lambda *_: self.root_widget.remove_widget(lab), seconds)

    def bg(self, work, done):
        """Run work() off the main thread and pass its result to done() on the main thread."""
        if self.sync:
            done(work())
            return

        def job():
            res = work()
            Clock.schedule_once(lambda *_: done(res))

        threading.Thread(target=job, daemon=True).start()

    def run_bg(self, title, work, render, root=False, key=None):
        """Show a loading card, run engine work, then render(result) under the title.

        With a key the result is kept for the day (per person), so going back to a page shows it
        at once instead of working it out again."""
        if self.busy:
            return
        if key is not None:
            ck = ("page", key, date.today())
            if ck in self.cache:
                data = self.cache[ck]

                def page():
                    self.header(title, root=root)
                    render(data)

                if self.stack:
                    page.origin = getattr(self.stack[-1], "origin", self.stack[-1])
                    self.stack[-1] = page
                page()
                Logger.info(f"Astro: '{title}' ready (worked out earlier)")
                return
            raw = work

            def work():
                return self.cache.setdefault(ck, raw())
        self.busy = True
        self.header(title, root=root)
        load = self.add(Card())
        load.add_widget(Row(Well(icon="shimmer", size=44, mode="inset"),
                            centered(Txt("Reading the sky for you…", size=16, color=T.MUTED)), height=dp(50)))

        def job():
            try:
                return work(), None
            except ValueError as e:
                return None, str(e)
            except Exception:  # keep the app alive and show what went wrong
                return None, "Something went wrong in the engine:\n" + traceback.format_exc(limit=3)

        def done(res):
            self.busy = False
            data, err = res
            if err:
                self.stack.pop()
                self.stack[-1]()
                self.col.add_widget(self.err_card(err), index=len(self.col.children))
                self.to_top()
                return

            Logger.info(f"Astro: {title!r} ready")

            def page():
                self.header(title, root=root)
                render(data)

            page.origin = getattr(self.stack[-1], "origin", self.stack[-1])
            self.stack[-1] = page
            page()

        self.bg(job, done)

    def err_card(self, msg):
        c = Card(fill=T.TONE_SOFT["hard"])
        c.add_widget(Row(Icon("alert-circle", color=T.TONE["hard"]), Txt(msg, color=T.TONE["hard"])))
        return c

    # ---------------------------------------------------------------- side menu
    def _build_drawer(self):
        self.drawer_open = False
        self.scrim = Scrim(opacity=0)
        with self.scrim.canvas:
            Color(0.1, 0.12, 0.2, 0.35)
            self._scrim_rect = Rectangle()
        self.scrim.bind(pos=lambda *_: setattr(self._scrim_rect, "pos", self.scrim.pos),
                        size=lambda *_: setattr(self._scrim_rect, "size", self.scrim.size),
                        on_release=lambda *_: self.close_drawer())
        self.root_widget.add_widget(self.scrim)
        self.panel = BoxLayout(orientation="vertical", size_hint=(None, 1), width=min(dp(330), Window.width * 0.86))
        with self.panel.canvas.before:
            Color(*T.BG)
            self._panel_rect = Rectangle()
        self.panel.bind(pos=lambda *_: setattr(self._panel_rect, "pos", self.panel.pos),
                        size=lambda *_: setattr(self._panel_rect, "size", self.panel.size))
        self.panel.x = -self.panel.width - dp(20)
        sv = ScrollView(do_scroll_x=False, scroll_distance=dp(8), scroll_timeout=200, bar_width=dp(4))
        self.menu = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(12),
                              padding=(dp(16), dp(22), dp(16), dp(24)))
        self.menu.bind(minimum_height=self.menu.setter("height"))
        sv.add_widget(self.menu)
        self.panel.add_widget(sv)
        self.root_widget.add_widget(self.panel)

    def menu_items(self):
        pr = self.person
        now = datetime.now(pr.tz)
        y = now.year + (1 if now.month >= 11 else 0)
        return [
            ("For you", [("Home", "home", self.show_home), ("Ask a question", "chat", self.show_topics),
                         ("Type your own question", "pencil", self.show_free_text),
                         ("Recent answers", "history", self.show_recent),
                         ("Quick personality (no chart)", "sparkle", self.show_quick_personality)]),
            ("Timeline", [(f"{y}: card by card", "calendar-star", lambda: self.show_year(y)),
                          (f"{y + 1}: card by card", "calendar-star", lambda: self.show_year(y + 1)),
                          ("Next 3 months", "calendar-range", self.show_months),
                          ("Today in detail", "sunny", self.show_today)]),
            ("Charts and reports", [("Birth charts (D1, D9…)", "grid", self.show_charts),
                                    ("Your nature (lagna report)", "account", self.show_lagna_report),
                                    ("Dosha check", "shield", self.show_doshas),
                                    ("Yogas in your chart", "shooting-star", self.show_yogas),
                                    ("Planet positions", "orbit", self.show_planets),
                                    ("Dasha periods", "progress", self.show_dasha),
                                    ("Panchang today", "moon", self.show_panchang),
                                    ("Numerology", "numeric", self.show_numerology)]),
            ("People", [("Switch person", "account", self.open_people), ("Add a person", "account-edit", "add")]),
            ("Settings", [("Change birth details", "account-edit", None),
                          ("About Astro", "info", self.show_about)]),
        ]

    def _fill_menu(self):
        m, pr = self.menu, self.person
        m.clear_widgets()
        head = Card(fill=T.ACCENT)
        head.add_widget(Txt(pr.name or "Your chart", size=19, bold=True, color=T.WHITE))
        head.add_widget(Txt(f"{pr.born:%d %b %Y} · {appcore.show_time(pr.time_hm)}\n{pr.place.name}", size=13,
                            color=T.rgba(T.WHITE, 0.85)))
        m.add_widget(head)
        for gname, items in self.menu_items():
            m.add_widget(Txt(gname.upper(), size=12, bold=True, color=T.FAINT))
            for label, icon, fn in items:
                badge = len(self.recent) if label == "Recent answers" and self.recent else None
                act = (self.change_birth if fn is None else self.add_person if fn == "add" else
                       (lambda: (self.close_drawer(animate=False), self.open_people())) if fn == self.open_people
                       else (lambda fn=fn: self.open_root(fn)))
                m.add_widget(Tile(label, act, icon=icon, badge=badge, chevron=False, height=dp(56)))

    def open_drawer(self):
        Logger.info("Astro: open side menu")
        if not self.person:
            return
        self._fill_menu()
        self.drawer_open = True
        self.scrim.active = True
        Animation(opacity=1, d=0.2).start(self.scrim)
        Animation(x=0, d=0.25, t="out_cubic").start(self.panel)

    def close_drawer(self, animate=True):
        self.drawer_open = False
        self.scrim.active = False
        Animation.cancel_all(self.scrim)
        Animation.cancel_all(self.panel)
        if animate:
            Animation(opacity=0, d=0.2).start(self.scrim)
            Animation(x=-self.panel.width - dp(20), d=0.22, t="in_cubic").start(self.panel)
        else:
            self.scrim.opacity = 0
            self.panel.x = -self.panel.width - dp(20)

    # ---------------------------------------------------------------- birth details
    def show_birth(self):
        self.header("Astro")
        hero = self.add(Card(fill=T.ACCENT))
        hero.add_widget(Txt("Your birth details", size=24, bold=True, color=T.WHITE))
        hero.add_widget(Txt("Kept on this phone so you can pick them next time. Nothing is sent anywhere "
                            "unless you tick the box below." if profiles.SHEET_URL else
                            "Kept on this phone so you can pick them next time. Nothing is sent anywhere.",
                            size=14, color=T.rgba(T.WHITE, 0.85)))
        self.add(Tile("Quick personality", lambda: self.go(self.show_quick_personality), icon="sparkle",
                      sub="From date of birth and Moon sign. No birth time or town needed."))
        if self.store.items:
            self.section("Saved people", "account")
            for p in self.store.items[:8]:
                self.add(Tile(p.label(), lambda p=p: self._use_profile(p), icon="account", sub=p.detail(),
                              chevron=False))
            self.add(Pill("Forget everyone saved on this phone", self._forget_all, icon="delete", height=42, size=14))
            self.section("Or type new details", "pencil")
        card = self.add(Card(spacing=dp(10)))
        self.f_name = Field("Name (used to save this person and for numerology)")
        card.add_widget(self.f_name)
        card.add_widget(Txt("Date of birth", size=14, bold=True, color=T.MUTED))
        self.f_date = DateBoxes("date of birth")
        card.add_widget(self.f_date)
        card.add_widget(Txt("Time of birth", size=14, bold=True, color=T.MUTED))
        self.f_time = TimeBoxes()
        card.add_widget(self.f_time)
        card.add_widget(Txt("Town of birth", size=14, bold=True, color=T.MUTED))
        self.f_place = Field("e.g. Udupi, or Mangaluru, Karnataka")
        card.add_widget(self.f_place)
        card.add_widget(Pill("Find town", self.search_place, icon="search", height=46, size=15))
        self.place_box = Col(spacing=dp(10))
        card.add_widget(self.place_box)
        self.birth_err = Txt("", color=T.TONE["hard"])
        if self.person:
            self.f_name.text = self.person.name or ""
            self.f_date.set(self.person.born)
            self.f_time.set(self.person.time_hm)
            self.f_place.text = self.person.place.name
        self.f_time._echo()
        self._after_pick = None
        clear = lambda: setattr(self.birth_err, "text", "")  # noqa: E731
        self.f_date.on_change = self.f_time.on_change = clear
        self.f_place.input.bind(on_text_validate=lambda *_: self.search_place(),
                                text=lambda *_: (self._place_edited(), clear()))
        if self.picked_place:
            self._show_picked()
        self.f_consent = None
        if profiles.SHEET_URL:
            self.f_consent = CheckRow("Save these birth details to Astro's records. This sends the name, date, "
                                      "time and town of birth to a private Google Sheet kept by the app's maker, "
                                      "so the chart can be looked at again later. Leave it unticked to keep "
                                      "them only on this phone.")
            card.add_widget(self.f_consent)
        card.add_widget(self.birth_err)
        card.add_widget(Pill("Continue", self.submit_birth, primary=True))
        self.add(Txt(f"Astro {APP_VERSION}. Likelihoods from classical chart rules, not certainties. No AI is used"
                     + ("; the internet is used only to send details you tick the box for." if profiles.SHEET_URL
                        else ", and nothing is sent over the internet."), size=12, color=T.FAINT))

    def _use_profile(self, p):
        hit = _places.PlaceHit(p.place, p.lat, p.lon, p.tz, p.country, p.admin1, 0)
        self.f_name.text = p.name
        self.f_date.set(date.fromisoformat(p.born))
        self.f_time.set(p.time_hm)
        self.f_time._echo()
        self._pick(hit)
        Logger.info(f"Astro: saved profile used ({p.born})")
        self.scroll.scroll_to(self.birth_err, padding=dp(120), animate=False)

    def _forget_all(self):
        self.store.clear()
        self.show_birth()

    def _send_queued(self):
        todo = [p for p in self.store.items if p.queued and not p.sent]
        if not todo or not profiles.SHEET_URL:
            return

        def work():
            return [(p, profiles.send(p, APP_VERSION)) for p in todo]

        def done(results):
            for p, (ok, msg) in results:
                Logger.info(f"Astro: sheet send {'ok' if ok else 'failed'}: {msg}")
                if ok:
                    p.sent, p.queued = True, False
            self.store.save()

        self.bg(work, done)

    def _place_edited(self):
        if self.picked_place and self.f_place.text.strip() != self.picked_place.name:
            self.picked_place = None
            self.place_box.clear_widgets()

    def search_place(self, then=None):
        self._after_pick = None
        self.picked_place = None
        self.place_box.clear_widgets()
        self.place_box.add_widget(Txt("Looking up…", color=T.MUTED))
        text = self.f_place.text
        self.bg(lambda: appcore.find_places(text), lambda r: self._place_results(*r, then=then))

    def _place_results(self, hits, msg, then=None):
        self.place_box.clear_widgets()
        if msg:
            self._show_err(msg)
            return
        if len(hits) == 1:
            self._pick(hits[0])
            if then:
                then()
            return
        self.place_box.add_widget(Txt("Tap the right town:", size=13, color=T.MUTED))
        for h in hits[:6]:
            self.place_box.add_widget(Tile(h.label(), lambda h=h: self._pick(h), icon="pin", chevron=False))
        if then:
            self._after_pick = then
            self._show_err("Several towns have that name. Tap the right one.")

    def _pick(self, hit):
        self.picked_place = hit
        self.f_place.text = hit.name
        self.picked_place = hit
        self.place_box.clear_widgets()
        self._show_picked()
        self.birth_err.text = ""
        then, self._after_pick = self._after_pick, None
        if then:
            then()

    def _show_picked(self):
        self.place_box.add_widget(Row(Icon("check-circle", color=T.TONE["good"]),
                                      centered(Txt(self.picked_place.label(), size=14, color=T.TONE["good"],
                                                   bold=True)), height=dp(44)))

    def _show_err(self, msg):
        self.birth_err.text = msg
        self.scroll.scroll_to(self.birth_err, padding=dp(80), animate=False)

    def submit_birth(self):
        try:
            born = self.f_date.value()
            hm = self.f_time.value()
        except ValueError as e:
            self._show_err(str(e))
            return
        if self.picked_place is None:
            if not self.f_place.text.strip():
                self._show_err("Please type the town of birth.")
                return
            self.search_place(then=self.submit_birth)
            return
        try:
            self.person = appcore.make_person(born, hm, self.picked_place, self.f_name.text)
        except ValueError as e:
            self._show_err(str(e))
            return
        except Exception:
            self._show_err("Could not build the chart:\n" + traceback.format_exc(limit=2))
            return
        self.event_dates = {}
        self.start_cache()
        try:
            if getattr(self, "editing", None):
                old = next((x for x in self.store.items if x.key == self.editing), None)
                if old is not None:
                    self.store.remove(old)
                self.editing = None
            prof = self.store.add(profiles.from_person(self.f_name.text, self.person.born, self.person.time_hm,
                                                       self.picked_place))
            if self.f_consent is not None and self.f_consent.checked and not prof.sent:
                prof.queued = True
                self.store.save()
                if not self.sync:
                    self._send_queued()
        except Exception:
            Logger.warning("Astro: could not keep the profile:\n" + traceback.format_exc(limit=2))
        self.go(self.show_home)

    def change_birth(self):
        self.close_drawer(animate=False)
        self.editing = None
        self.stack = [self.show_birth]
        self.show_birth()

    def add_person(self):
        """A blank birth details screen for someone new."""
        self.close_people()
        self.close_drawer(animate=False)
        self.editing, self.picked_place = None, None
        keep, self.person = self.person, None
        self.stack = [self.show_birth]
        self.show_birth()
        self.person = keep
        self.bar_btn.opacity = 1 if keep else 0
        self.bar_person.opacity = 1 if keep else 0

    def edit_person(self, p):
        self.close_people()
        self.close_drawer(animate=False)
        keep, self.person = self.person, None
        self.stack = [self.show_birth]
        self.show_birth()
        self.person = keep
        self._use_profile(p)
        self.editing = p.key

    def switch_person(self, p):
        """Make p the active person and show the same page for them."""
        try:
            hit = _places.PlaceHit(p.place, p.lat, p.lon, p.tz, p.country, p.admin1, 0)
            self.person = appcore.make_person(date.fromisoformat(p.born), p.time_hm, hit, p.name)
        except Exception as e:  # a damaged saved entry should not close the app
            Logger.warning(f"Astro: could not switch person: {e}")
            return
        self.picked_place = hit
        self.store.add(p)
        self.event_dates = {}
        self.start_cache()
        self.close_people()
        self.close_drawer(animate=False)
        Logger.info("Astro: switched person")
        if len(self.stack) < 2:
            return self.home()
        top = self.stack[-1]
        fn = getattr(top, "origin", top)
        self.stack[-1] = fn
        self.hold_taps()
        fn()

    # ---------------------------------------------------------------- people sheet
    def open_people(self):
        if not self.person or self.busy:
            return
        from kivy.uix.modalview import ModalView
        self.close_people()
        mv = ModalView(size_hint=(0.94, None), height=Window.height * 0.78, auto_dismiss=True,
                       background_color=(0.1, 0.12, 0.2, 0.35))
        panel = Card(spacing=dp(10), padding=(dp(14), dp(16)))
        panel.size_hint_y = 1
        panel.unbind(minimum_height=panel.setter("height"))
        panel.add_widget(Row(Txt("People", size=20, bold=True), height=dp(34)))
        panel.add_widget(Txt("Tap a person to see this page for them. Saved only on this phone.", size=13,
                             color=T.MUTED))
        sv = ScrollView(do_scroll_x=False, scroll_distance=dp(8), scroll_timeout=200, bar_width=dp(4))
        lst = Col(spacing=dp(10), padding=(dp(2), dp(4)))
        sv.add_widget(lst)
        cur = profiles.from_person(self.person.name, self.person.born, self.person.time_hm,
                                   self.person.place).key if self.person else None
        for p in self.store.items:
            row = Row(spacing=dp(6))
            now = p.key == cur
            row.add_widget(Tile(p.label() + ("  · showing" if now else ""), lambda p=p: self.switch_person(p),
                                icon="account", sub=p.detail(), chevron=False,
                                icon_color=T.TONE["good"] if now else T.ACCENT))
            pen = IconTap("pencil", lambda p=p: self.edit_person(p), size=24)
            pen.size_hint, pen.size = (None, None), (dp(40), dp(48))
            row.add_widget(centered(pen))
            row.add_widget(centered(self._delete_button(p)))
            lst.add_widget(row)
        if not self.store.items:
            lst.add_widget(Txt("No one saved yet. People you enter are saved here.", size=13, color=T.MUTED))
        panel.add_widget(sv)
        panel.add_widget(Pill("Add a person", self.add_person, icon="account-edit", primary=True, height=48))
        mv.add_widget(panel)
        self.people_sheet = mv
        mv.open()

    def _delete_button(self, p):
        """First tap arms it, second tap deletes, so one stray tap never loses a person."""
        b = IconTap("delete", lambda: None, size=24, color=T.TONE["hard"])
        b.size_hint, b.size = (None, None), (dp(40), dp(48))

        def act():
            if b.icon == "delete":
                b.icon, b.text = "alert", T.ICONS["alert"]
                return
            self.store.remove(p)
            self.open_people()

        b.action = act
        return b

    def close_people(self):
        mv = getattr(self, "people_sheet", None)
        if mv is not None:
            self.people_sheet = None
            mv.dismiss(animation=False)

    # ---------------------------------------------------------------- home
    def show_home(self):
        pr = self.person
        self.run_bg("Today", lambda: appcore.home_view(pr), self._render_home, root=True, key="home")

    def _hero_day(self, d, ring=96):
        tone = d["tone"]
        hero = self.add(Card(orientation="horizontal", spacing=dp(14), padding=(dp(18), dp(18))))
        hero.add_widget(Ring(d["overall"] / 10, T.TONE[tone], f"{d['overall']:.1f}", size=ring))
        hc = Col(spacing=dp(3))
        hc.add_widget(Txt(f"{d['date']:%A, %d %B}", size=13, color=T.MUTED))
        hc.add_widget(Txt(f"A {d['band']} day", size=23, bold=True, color=T.TONE[tone]))
        hc.add_widget(Txt(f"Moon in {d['nakshatra']} · {d['paksha']} {d['tithi']}", size=13, color=T.MUTED))
        hc.add_widget(Txt(f"{d['tara']} tara from your birth star", size=13, color=T.MUTED))
        hero.add_widget(centered(hc))
        return hero

    def _render_home(self, hv):
        d = hv["day"]
        self._hero_day(d)
        self.section("Life areas today", "sparkle")
        card = self.add(Card(spacing=dp(12)))
        for a in d["areas"]:
            self._area_bar(card, a["label"], a["icon"], a["score"], a["tone"], a["band"])
        card.add_widget(Pill("See why", lambda: self.go(self.show_today), icon="bulb", height=42, size=14))
        self.section("Hours today", "clock")
        self.add(chips([info_chip(self._hour(h), dot=T.TONE["good"]) for h in d["best_hours"][:4]]
                       + [info_chip(self._hour(h), dot=T.TONE["hard"]) for h in d["caution_hours"][:2]]))
        self.section("Your running period", "progress")
        card = self.add(Card(spacing=dp(10)))
        for r in hv["dasha"]:
            self._dasha_row(card, r)
        if hv.get("now"):
            self.section("Running now", "orbit")
            for it in hv["now"]:
                self.add(self._scene_card(it))
        if hv["coming"]:
            self.section("Coming up", "calendar-star")
            for it in hv["coming"]:
                self.add(self._scene_card(it))
        self.section("Explore", "compass")
        today = date.today()
        y = today.year + (1 if today.month >= 11 else 0)
        for label, icon, fn in (("Ask a question", "chat", self.show_topics),
                                (f"{y}, card by card", "calendar-star", lambda: self.show_year(y)),
                                ("Birth charts", "grid", self.show_charts),
                                ("Numerology", "numeric", self.show_numerology)):
            self.add(Tile(label, lambda fn=fn: self.open_root(fn), icon=icon))

    @staticmethod
    def _hour(h):
        t, _, who = h.partition(" (")
        return f"{t}  {who.rstrip(')').replace(' hora', '')}"

    def _area_bar(self, parent, label, icon, score, tone, band):
        r = Row(height=dp(40), spacing=dp(10))
        r.add_widget(centered(Well(icon=icon, size=36, color=T.TONE[tone], mode="inset")))
        c = Col(spacing=dp(4))
        top = Row(height=dp(18))
        lab = Label(text=label, bold=True, font_size=sp(14), color=T.INK, halign="left", valign="middle")
        lab.bind(size=lambda *_: setattr(lab, "text_size", lab.size))
        top.add_widget(lab)
        top.add_widget(Label(text=band, font_size=sp(13), color=T.TONE[tone], halign="right", valign="middle",
                             size_hint_x=None, width=dp(64), text_size=(dp(64), None)))
        c.add_widget(top)
        c.add_widget(Bar(score / 10, T.TONE[tone], height=10))
        r.add_widget(centered(c))
        parent.add_widget(r)

    def _dasha_row(self, parent, r):
        row = Row(height=dp(56), spacing=dp(12))
        row.add_widget(centered(Well(planet=r["lord"], size=44)))
        c = Col(spacing=dp(4))
        c.add_widget(Txt(f"{r['lord']} {r['level'].lower()}", size=15, bold=True))
        c.add_widget(Txt(f"{r['start']:%b %Y} – {r['end']:%d %b %Y}", size=12, color=T.MUTED))
        c.add_widget(Bar(r["progress"], T.PLANET.get(r["lord"], ("", T.ACCENT))[1], height=8))
        row.add_widget(centered(c))
        parent.add_widget(row)

    # ---------------------------------------------------------------- questions
    def show_topics(self):
        self.header("Ask a question", root=True,
                    sub="Pick a topic. Each answer weighs your birth chart, running period, transits and the "
                        "moment you ask.")
        for k, t in appcore.categories():
            n = len(appcore.subtopics(k))
            self.add(Tile(t, lambda k=k, t=t: self.go(lambda: self.show_subs(k, t)),
                          icon=TOPIC_ICON.get(k, "sparkle"), sub=f"{n} {'topic' if n == 1 else 'topics'}"))

    def show_subs(self, cat, cat_title):
        self.header(cat_title)
        for k, t in appcore.subtopics(cat):
            qs = appcore.question_list(cat, k)
            self.add(Tile(t, lambda k=k, t=t: self.go(lambda: self.show_questions(cat, k, t)),
                          icon=TOPIC_ICON.get(cat, "sparkle"), sub=f"{len(qs)} questions"))

    def show_questions(self, cat, sub, sub_title):
        self.header(sub_title)
        for q in appcore.question_list(cat, sub):
            self.add(Tile(q["q"], lambda q=q: self.open_question(q), icon="chat",
                          sub="Asks for a date" if q.get("ask") == "event" else None))

    def open_question(self, leaf, asked=None):
        if leaf.get("ask") == "event":
            self.go(lambda: self.show_event(leaf, asked))
        else:
            self.go(lambda: self.run_bg("Answer", lambda: appcore.ask_view(self.person, leaf["id"], asked=asked),
                                        self._render_answer))

    def show_event(self, leaf, asked):
        self.header("One more detail")
        card = self.add(Card(spacing=dp(10)))
        card.add_widget(Txt(leaf["q"], size=19, bold=True))
        card.add_widget(Txt(leaf.get("ask_text", "Date that matters:"), size=14, color=T.MUTED))
        boxes = DateBoxes("date", years=(1900, 2200))
        card.add_widget(boxes)
        if leaf["id"] in self.event_dates:
            boxes.set(self.event_dates[leaf["id"]])
        err = Txt("", color=T.TONE["hard"])
        card.add_widget(err)
        card.add_widget(Txt("A date makes the answer sharper. Leave it empty to scan the next 18 months.", size=13,
                            color=T.FAINT))

        def answer():
            if boxes.empty():
                ev = None
            else:
                try:
                    ev = boxes.value()
                except ValueError as e:
                    err.text = str(e)
                    return
                self.event_dates[leaf["id"]] = ev
            self.go(lambda: self.run_bg("Answer", lambda: appcore.ask_view(self.person, leaf["id"], ev,
                                                                           asked=asked), self._render_answer))

        card.add_widget(Pill("Answer", answer, primary=True))

    def _render_answer(self, a, remember=True):
        if a.get("plain_only"):
            self.add(Card()).add_widget(Txt(a["text"]))
            return
        if remember and (not self.recent or self.recent[0] is not a):
            self.recent.insert(0, a)
            del self.recent[20:]
        tone = T.BAND_TONE[a["band"]]
        q = self.add(Card(spacing=dp(6)))
        q.add_widget(Txt(a["path"], size=12, color=T.MUTED, bold=True))
        q.add_widget(Txt(a["question"], size=19, bold=True))
        if a.get("event"):
            q.add_widget(Txt(f"Date checked: {a['event']:%d %b %Y}", size=13, color=T.ACCENT))
        v = self.add(Card(fill=T.TONE_SOFT[tone], orientation="horizontal", spacing=dp(14)))
        v.add_widget(centered(Well(icon=BAND_ICON[tone], size=52, color=T.TONE[tone])))
        vc = Col(spacing=dp(4))
        vc.add_widget(Txt(BAND_WORD[a["band"]], size=22, bold=True, color=T.TONE[tone]))
        vc.add_widget(Txt(a["say"] + ".", size=15))
        v.add_widget(vc)
        w = self.add(Card(orientation="horizontal", spacing=dp(14)))
        w.add_widget(centered(Well(icon="calendar-range", size=46, mode="inset")))
        wc = Col(spacing=dp(2))
        wc.add_widget(Txt("Likely window", size=13, color=T.MUTED, bold=True))
        wc.add_widget(Txt(a["window"][:1].upper() + a["window"][1:], size=18, bold=True, color=T.ACCENT))
        w.add_widget(centered(wc))
        self.section("Why the engine says this", "bulb")
        for ch in a["checks"]:
            t = "good" if ch["score"] > 0 else "hard" if ch["score"] < 0 else "mixed"
            c = self.add(Card(orientation="horizontal", spacing=dp(12), padding=(dp(14), dp(12))))
            box = BoxLayout(orientation="vertical", size_hint=(None, 1), width=dp(14))
            box.add_widget(Dot(T.TONE[t], 12))
            box.add_widget(Widget())
            c.add_widget(box)
            cc = Col(spacing=dp(3))
            cc.add_widget(Txt(ch["label"], size=14, bold=True))
            cc.add_widget(Txt(ch["text"], size=13, color=T.MUTED))
            c.add_widget(cc)
        strength = max(0.0, min(1.0, (a["score"] + 4) / 10))
        s = self.add(Card(spacing=dp(6)))
        s.add_widget(Txt(f"Overall strength {a['score']:+.1f}", size=14, bold=True))
        s.add_widget(Bar(strength, T.TONE[tone], height=12))
        s.add_widget(Txt("Favourable needs 2.5 or more, with the chart promising it and a linked period running.",
                         size=12, color=T.FAINT))
        if a.get("note"):
            self.add(Card(fill=T.ACCENT_SOFT)).add_widget(Txt(a["note"], size=13))
        self.add(Txt("A likelihood from chart rules, not a certainty.", size=12, color=T.FAINT, halign="center"))
        copy = Pill("Copy answer", None, icon="copy", height=46, size=15)
        copy.action = lambda: (Clipboard.copy(a["text"]), copy.flash("Copied"))
        self.add(copy)
        self.add(Pill("Ask another question", lambda: self.open_root(self.show_topics), primary=True, height=48))

    def show_free_text(self):
        self.header("Type your question", root=True)
        card = self.add(Card(spacing=dp(10)))
        card.add_widget(Txt("Ask in your own words", size=18, bold=True))
        card.add_widget(Txt("Example: I applied for a job, will I get it?", size=13, color=T.MUTED))
        self.f_q = Field("Your question", height=110, multiline=True)
        card.add_widget(self.f_q)
        self.q_err = Txt("", color=T.TONE["hard"])
        card.add_widget(self.q_err)
        card.add_widget(Pill("Find the question", self.match_free_text, primary=True, icon="search"))

    def match_free_text(self):
        text = self.f_q.text.strip()
        leaves, msg = appcore.match_text(text)
        if msg:
            self.q_err.text = msg
            return

        def page():
            self.header("Which one do you mean?", sub="Pick the closest question.")
            for lf in leaves:
                self.add(Tile(lf["q"], lambda lf=lf: self.open_question(lf, text), icon="chat",
                              sub=f"{lf['cat_title']} › {lf['sub_title']}"))

        self.go(page)

    def show_recent(self):
        self.header("Recent answers", root=True, sub="Answers from this session. They go when the app closes.")
        if not self.recent:
            self.add(Card()).add_widget(Txt("No answers yet. Ask a question to see it here.", color=T.MUTED))
            return
        for a in list(self.recent):
            tone = T.BAND_TONE[a["band"]]

            def again(a=a):
                self.header("Answer")
                self._render_answer(a, remember=False)

            self.add(Tile(a["question"], lambda again=again: self.go(again), icon=BAND_ICON[tone],
                          icon_color=T.TONE[tone], sub=f"{BAND_WORD[a['band']]} · {a['window']}"))

    # ---------------------------------------------------------------- timeline cards
    def show_year(self, year, big_only=True):
        pr = self.person
        key = ("year", year, big_only)

        def work():
            if key not in self.cache:
                self.cache[key] = appcore.transit_cards(pr, date(year, 1, 1), date(year + 1, 1, 1), big_only)
            return self.cache[key]

        self.run_bg(f"{year}, card by card", work, lambda cards: self._render_cards(cards, year, big_only),
                    root=True)

    def _switch_year(self, year, big_only):
        self.stack[-1] = lambda: self.show_year(year, big_only)
        self.show_year(year, big_only)

    @staticmethod
    def _months_work(pr):
        today = datetime.now(pr.tz).date()
        m = today.month + 3
        end = date(today.year + (m - 1) // 12, (m - 1) % 12 + 1, min(today.day, 28))
        return appcore.transit_cards(pr, today, end, False)

    def show_months(self):
        pr = self.person
        self.run_bg("Next 3 months", lambda: self._months_work(pr),
                    lambda cards: self._render_cards(cards, None, False), root=True, key="months")

    def _render_cards(self, cards, year, big_only):
        intro = self.add(Card(fill=T.ACCENT_SOFT, spacing=dp(6)))
        intro.add_widget(Txt("How to read this", size=15, bold=True, color=T.ACCENT))
        intro.add_widget(Txt("Each card is one stretch of time. A new card starts when a planet moves into a new "
                             "sign. The grid shows where all nine planets stand for you, and the life areas show "
                             "what they do together in that stretch.", size=13))
        if year:
            self.add(chips([Chip("Big moves", lambda: self._switch_year(year, True), dot=T.ACCENT,
                                 selected=big_only),
                            Chip("Every change", lambda: self._switch_year(year, False), dot=T.TONE["mixed"],
                                 selected=not big_only)]))
            self.add(Txt("Big moves: a new card when Jupiter, Saturn, Rahu, Ketu or Mars changes sign; faster "
                         "changes are listed inside. Every change: also when the Sun, Mercury or Venus moves.",
                         size=12, color=T.FAINT))
        self.add(chips([info_chip("Supportive", T.TONE["good"]), info_chip("Mixed", T.TONE["mixed"]),
                        info_chip("Needs care", T.TONE["hard"])]))
        self.add_in_steps([lambda i=i, c=c: self._transit_card(c, i, len(cards)) for i, c in enumerate(cards)])

    def add_in_steps(self, makers, first=2):
        """Draw the first few widgets now and the rest one per frame, so the screen stays responsive."""
        for mk in makers[:first]:
            self.add(mk())
        if self.sync:
            for mk in makers[first:]:
                self.add(mk())
            return
        gen, rest = self.gen, list(makers[first:])

        def step(*_):
            if gen != self.gen or not rest:
                return
            self.add(rest.pop(0)())
            if rest:
                Clock.schedule_once(step, 0)
            else:
                Logger.info("Astro: all cards drawn")

        Clock.schedule_once(step, 0)

    def _transit_card(self, c, i, n):
        card = Card(spacing=dp(12), padding=(dp(16), dp(16)))
        top = Row(height=None, spacing=dp(12))
        if c["moved"]:
            top.add_widget(centered(Well(planet=c["moved"], size=58, glyph_size=32)))
        else:
            top.add_widget(centered(Well(icon="calendar-today", size=58)))
        tc = Col(spacing=dp(2))
        tc.add_widget(Txt(f"{c['start']:%d %b} – {c['end']:%d %b %Y}", size=17, bold=True))
        tc.add_widget(Txt(f"{c['days']:.0f} days · card {i + 1} of {n}", size=12, color=T.MUTED))
        if c["moved"]:
            frm = f" from {c['from']}" if c["from"] else ""
            back = " (moving backwards)" if c["retro"] else ""
            tc.add_widget(Txt(f"{c['moved']} moves{frm} into {c['to']}{back}", size=14, bold=True,
                              color=T.PLANET[c["moved"]][1]))
            tc.add_widget(Txt(f"Your {appcore._o(c['house'])} house from the Moon: {c['area']}", size=12,
                              color=T.MUTED))
        else:
            tc.add_widget(Txt("Where the planets stand as this view begins", size=14, bold=True, color=T.ACCENT))
        top.add_widget(tc)
        card.add_widget(top)
        if c["expect"]:
            ex = Card(mode="inset", spacing=dp(6), padding=(dp(14), dp(12)), radius=dp(16))
            ex.add_widget(Txt("What you can expect", size=13, bold=True, color=T.ACCENT))
            for s in c["expect"]:
                ex.add_widget(Txt(f"•  {s}", size=14))
            if c.get("care"):
                ex.add_widget(Txt(f"[font={T.ICON_FONT}]{T.ICONS['shield']}[/font]  {esc(c['care'])}", size=13,
                                  color=T.TONE["mixed"], markup=True))
            if c.get("note"):
                ex.add_widget(Txt(f"[font={T.ICON_FONT}]{T.ICONS['bulb']}[/font]  {esc(c['note'])}", size=13,
                                  color=T.MUTED, markup=True))
            card.add_widget(ex)
        card.add_widget(Txt("All nine planets in this stretch", size=13, bold=True, color=T.MUTED))
        grid = GridLayout(cols=3, spacing=dp(8), size_hint_y=None, row_default_height=dp(48),
                          row_force_default=True)
        grid.bind(minimum_height=grid.setter("height"))
        for g in c["grid"]:
            grid.add_widget(self._planet_cell(g))
        moon = self.person.chart.bodies["Moon"]
        from jyotish.constants import SIGNS
        grid.add_widget(self._planet_cell({"planet": "Moon", "sign": SIGNS[moon.sign], "base": True}))
        card.add_widget(grid)
        card.add_widget(Txt("Each planet shows its sign and the house it falls in, counted from your Moon sign "
                            "(the base, house 1). The Moon itself moves every two and a half days, so it is shown "
                            "in Today. R: moving backwards. Name colour: green helps, red asks for care.",
                            size=11, color=T.FAINT))
        card.add_widget(Txt("Your life in this stretch", size=13, bold=True, color=T.MUTED))
        for a in c["areas"]:
            card.add_widget(self._area_block(a))
        extra = []
        if c["together"]:
            extra.append("Together: " + "; ".join(c["together"][:4]) + ".")
        if c["inside"]:
            extra.append("Inside this stretch: " + "; ".join(c["inside"][:8]) + ".")
        extra.append(f"Running period: {c['dasha'].replace(' / ', ' › ')}.")
        for e in extra:
            card.add_widget(Txt(e, size=12, color=T.MUTED))
        if c.get("src"):
            card.add_widget(Txt(f"Source: {source_name(c['src'])}", size=11, color=T.FAINT))
        return card

    def _planet_cell(self, g):
        cell = Cell(orientation="horizontal", spacing=dp(2), padding=(dp(4), dp(4)),
                    mode="inset" if g.get("moved") else "raised")
        cell.add_widget(centered(Well(planet=g["planet"], size=28, glyph_size=16, mode="flat")))
        c = Col(spacing=0)
        if g.get("base"):
            c.add_widget(Txt(g["sign"][:3], size=13, bold=True))
            c.add_widget(Txt("Base", size=10, color=T.ACCENT, bold=True))
        else:
            c.add_widget(Txt(f"{g['sign'][:3]} {g['house']}" + (" R" if g["retro"] else ""), size=13, bold=True))
            c.add_widget(Txt(g["planet"], size=10, color=T.TONE[g["tone"]], bold=True))
        cell.add_widget(centered(c))
        return cell

    def _area_block(self, a):
        steady = a["word"] == "Steady"
        col = T.MUTED if steady else T.TONE[a["tone"]]
        blk = Card(spacing=dp(4), padding=(dp(12), dp(10)), radius=dp(16), mode="flat",
                   fill=T.SURFACE if steady else T.TONE_SOFT[a["tone"]])
        head = Row(height=dp(26), spacing=dp(8))
        head.add_widget(Icon(a["icon"], size=18, color=col, box=dp(24)))
        lab = Label(text=f"[b]{a['label']}[/b]", markup=True, font_size=sp(14), color=T.INK, halign="left",
                    valign="middle")
        lab.bind(size=lambda *_: setattr(lab, "text_size", lab.size))
        head.add_widget(lab)
        head.add_widget(Label(text=a["word"], bold=True, font_size=sp(12), color=col, size_hint_x=None,
                              width=dp(86), halign="right", valign="middle", text_size=(dp(86), None)))
        blk.add_widget(head)
        for ln in a["lines"]:
            blk.add_widget(Txt(ln["text"], size=13, color=T.INK if ln["planet"] else T.MUTED))
        return blk

    def _scene_card(self, it):
        tone = "good" if it["good"] else "mixed"
        card = Card(orientation="horizontal", spacing=dp(12), padding=(dp(14), dp(12)))
        card.add_widget(centered(Well(planet=it["planet"], size=44)))
        c = Col(spacing=dp(3))
        c.add_widget(Txt(appcore.span_text(it), size=14, bold=True))
        c.add_widget(Txt(it["scenes"][0] if it["scenes"] else "", size=13))
        c.add_widget(Txt(f"{it['planet']} in the {appcore._o(it['house'])} from your Moon · {it['area']}", size=11,
                         color=T.TONE[tone]))
        card.add_widget(c)
        return card

    # ---------------------------------------------------------------- today
    def show_today(self):
        pr = self.person
        self.run_bg("Today in detail", lambda: appcore.day_view(pr), self._render_today, root=True, key="today")

    def _render_today(self, d):
        self._hero_day(d, ring=84)
        self.add(Txt(f"Sunrise {d['sunrise'][11:16]} · Sunset {d['sunset'][11:16]}", size=13, color=T.MUTED))
        def area(a):
            c = Card(spacing=dp(8))
            self._area_bar(c, a["label"], a["icon"], a["score"], a["tone"], a["band"])
            for head, tech in a["helping"]:
                self._reason(c, head, tech, True)
            for head, tech in a["hindering"]:
                self._reason(c, head, tech, False)
            return c

        def hours():
            box = Col(spacing=dp(10))
            box.add_widget(Txt("Hours", size=17, bold=True))
            box.add_widget(chips([info_chip(self._hour(h), dot=T.TONE["good"]) for h in d["best_hours"]]
                                 + [info_chip(self._hour(h), dot=T.TONE["hard"]) for h in d["caution_hours"]]))
            return box

        self.add_in_steps([lambda a=a: area(a) for a in d["areas"]] + [hours], first=1)

    def _reason(self, parent, head, tech, good):
        r = Row(spacing=dp(8))
        r.add_widget(Icon("up" if good else "down", size=16, color=T.TONE["good" if good else "hard"], box=dp(22)))
        c = Col(spacing=0)
        c.add_widget(Txt(head, size=13))
        if tech:
            c.add_widget(Txt(tech, size=11, color=T.FAINT))
        r.add_widget(c)
        parent.add_widget(r)

    # ---------------------------------------------------------------- charts and reports
    def show_charts(self, code="D1", style="north"):
        self.header("Birth charts", root=True)
        data = appcore.chart_view(self.person, code)
        seg = Segmented(["North", "South"], height=48)
        seg.choose(style.title())
        seg.on_change = lambda: self._swap_chart(code, (seg.value or style.title()).lower())
        self.add(seg)
        sv = ScrollView(do_scroll_y=False, size_hint_y=None, height=dp(56), bar_width=0)
        row = BoxLayout(size_hint_x=None, spacing=dp(8), padding=(dp(4), dp(8)))
        row.bind(minimum_width=row.setter("width"))
        for k, _ in appcore.vargas_list():
            row.add_widget(Chip(k, lambda k=k: self._swap_chart(k, style), selected=(k == code)))
        sv.add_widget(row)
        self.add(sv)
        self.add(Txt(f"{code}: {data['title']}", size=14, bold=True, color=T.ACCENT))
        self.chart = self.add(ChartView(data, style))
        self.add(chips([info_chip(f"{T.SHORT[p]} {p}", dot=T.PLANET[p][1]) for p in T.SHORT]))
        self.add(Txt("Asc marks your rising sign. (R) means the planet was moving backwards at birth. "
                     "North style: houses stay fixed and sign numbers move. South style: signs stay fixed.",
                     size=12, color=T.FAINT))
        self._chart_reading(code)

    def _swap_chart(self, code, style):
        self.stack[-1] = lambda: self.show_charts(code, style)
        self.show_charts(code, style)

    def _chart_reading(self, code):
        """Under the chart: what this chart is used for and what this one says."""
        pr = self.person
        if code == "D1":
            card = self.add(Card(spacing=dp(8)))
            card.add_widget(Txt("D1, the lagna chart: what it's used for", size=15, bold=True))
            card.add_widget(Txt("The birth chart itself: body, nature and the whole life. Every other chart is "
                                "read together with it.", size=13, color=T.MUTED))
            card.add_widget(Pill("Read your lagna report", lambda: self.go(self.show_lagna_report), icon="account",
                                 height=44, size=14))
            card.add_widget(Pill("Dosha check (Manglik and others)", lambda: self.go(self.show_doshas),
                                 icon="shield", height=44, size=14))
            card.add_widget(Pill("Yogas in your chart", lambda: self.go(self.show_yogas), icon="shooting-star",
                                 height=44, size=14))
            key = ("personality+body", pr.born, pr.time_hm, pr.place.name)
            if key not in self.cache:
                self.cache[key] = appcore.personality_view(pr)
            self.section("Your personality from this chart", "sparkle")
            self.add(Txt("Your Mulank, Moon sign and rising sign read together, from the chart above. The same "
                         "reading as the Quick personality page.", size=12, color=T.FAINT))
            self._personality_cards(self.cache[key])
            return
        key = ("varga", code)
        if key not in self.cache:
            self.cache[key] = appcore.varga_reading_view(pr, code)
        v = self.cache[key]
        card = self.add(Card(spacing=dp(8)))
        card.add_widget(Txt(f"{code}: what it's used for", size=15, bold=True))
        card.add_widget(Txt(v["use"], size=13, color=T.MUTED))
        card.add_widget(Txt("What yours says", size=15, bold=True))
        for line in v["lines"]:
            card.add_widget(Txt("• " + line, size=13))
        card.add_widget(Txt(v["source"], size=11, color=T.FAINT))

    # ---------------------------------------------------------------- personality (Mulank x Moon x rising)
    def show_quick_personality(self):
        """Stands alone: needs only the date of birth and the Moon sign (rising sign if known)."""
        # From the side menu it is a top-level page (menu button); from the birth page, Back returns there.
        self.header("Quick personality", root=self.stack[:2] == [self.show_birth, self.show_home])
        st = self.__dict__.setdefault("qp", {"born": None, "moon": None, "lagna": None})
        st.setdefault("moon_nak", None)
        hero = self.add(Card(fill=T.ACCENT))
        hero.add_widget(Txt("Personality from three numbers", size=22, bold=True, color=T.WHITE))
        hero.add_widget(Txt("Your Mulank (from the day you were born), your Moon sign (rashi) and, if you know it, "
                            "your rising sign (the sign in the 1st house). No birth time or town is needed.",
                            size=14, color=T.rgba(T.WHITE, 0.85)))
        card = self.add(Card(spacing=dp(10)))
        card.add_widget(Txt("Date of birth", size=14, bold=True, color=T.MUTED))
        self.q_date = DateBoxes("date of birth")
        if st["born"]:
            self.q_date.set(st["born"])
        self.q_date._echo()
        card.add_widget(self.q_date)
        card.add_widget(Txt("Moon sign (rashi)", size=14, bold=True, color=T.MUTED))
        card.add_widget(self._sign_picker("moon"))
        card.add_widget(Txt("Moon's nakshatra (optional, adds body tendencies)", size=14, bold=True, color=T.MUTED))
        self.q_nak_box = Col(spacing=dp(4))
        card.add_widget(self.q_nak_box)
        self._fill_nak_picker()
        card.add_widget(Txt("Rising sign, sign in the 1st house (optional)", size=14, bold=True, color=T.MUTED))
        card.add_widget(self._sign_picker("lagna", none_label="Don't know"))
        self.q_err = Txt("", color=T.TONE["hard"])
        card.add_widget(self.q_err)
        card.add_widget(Pill("Show my traits", self._quick_personality_go, primary=True))
        self.q_out = self.add(Col(spacing=dp(16)))
        if st.get("result"):
            self._personality_cards(st["result"], into=self.q_out)

    def _sign_picker(self, which, none_label=None):
        st = self.qp
        opts = [(en, f"{sa} ({en})") for en, sa in appcore.sign_names()]
        if none_label:
            opts.append((None, none_label))
        group = []

        def pick(val):
            st[which] = val
            st["result"] = None
            for c in group:
                c.selected = c.val == val
            self.q_err.text = ""
            if which == "moon":  # the nakshatras on offer follow the Moon sign
                st["moon_nak"] = None
                self._fill_nak_picker()

        for val, text in opts:
            c = Chip(text, lambda v=val: pick(v), selected=bool(st[which] == val))
            c.val = val
            group.append(c)
        box = chips(group)
        self.__dict__.setdefault("q_pick", {})[which] = box
        return box

    def _fill_nak_picker(self):
        st, box = self.qp, self.q_nak_box
        box.clear_widgets()
        if not st["moon"]:
            box.add_widget(Txt("Pick the Moon sign first.", size=13, color=T.FAINT))
            return
        group = []

        def pick(val):
            st["moon_nak"], st["result"] = val, None
            for c in group:
                c.selected = c.val == val

        for val in appcore.nakshatras_in_sign(st["moon"]) + [None]:
            c = Chip(val or "Don't know", lambda v=val: pick(v), selected=bool(st["moon_nak"] == val))
            c.val = val
            group.append(c)
        self.__dict__.setdefault("q_pick", {})["moon_nak"] = chips(group)
        box.add_widget(self.q_pick["moon_nak"])

    def _quick_personality_go(self):
        st = self.qp
        try:
            st["born"] = self.q_date.value()
        except ValueError as e:
            self.q_err.text = str(e)
            return
        if not st["moon"]:
            self.q_err.text = "Please pick your Moon sign."
            return
        st["result"] = appcore.personality_quick_view(st["born"], st["moon"], st["lagna"], st["moon_nak"])
        self.q_out.clear_widgets()
        self._personality_cards(st["result"], into=self.q_out)
        Clock.schedule_once(lambda *_: self.scroll.scroll_to(self.q_out, padding=dp(10)), 0.15)  # show the answer
        Logger.info(f"Astro: quick personality {st['moon']} {st['lagna']}")

    def _personality_cards(self, r, into=None):
        """The reading, one card per angle; shared by the quick page and the charts page."""
        add = into.add_widget if into is not None else self.add
        i = r["inputs"]
        head = Card(fill=T.ACCENT, spacing=dp(4))
        parts = [f"Mulank {i['mulank']} ({i['mulank_planet']})", f"Moon in {i['moon_sign']}"]
        if i.get("lagna"):
            parts.append(f"{i['lagna']} rising")
        head.add_widget(Txt(" · ".join(parts), size=17, bold=True, color=T.WHITE))
        if not i.get("lagna"):
            head.add_widget(Txt("Add your rising sign for the full reading, with all three read together.",
                                size=13, color=T.rgba(T.WHITE, 0.85)))
        add(head)
        titles = appcore.personality_angles()
        icons = {"core": "account", "mind": "moon", "work": "briefcase-outline",
                 "relationships": "heart-outline", "strengths": "check-circle", "watch_outs": "alert-circle"}
        for k, lines in r["angles"].items():
            if not lines:
                continue
            c = Card(spacing=dp(8))
            c.add_widget(Row(Icon(icons.get(k, "sparkle"), size=20, color=T.ACCENT, box=dp(26)),
                             Txt(titles[k], size=17, bold=True), height=dp(30)))
            for ln in lines:
                c.add_widget(Txt("• " + ln["text"], size=14))
            add(c)
        b = r.get("body")
        if b:
            c = Card(spacing=dp(8))
            c.add_widget(Row(Icon("heart-outline", size=20, color=T.ACCENT, box=dp(26)),
                             Txt("Body tendencies", size=17, bold=True), height=dp(30)))
            for ln in b["lines"]:
                c.add_widget(Txt("• " + ln["text"], size=14))
            c.add_widget(Txt(b["note"], size=12, color=T.MUTED))
            srcs = list(dict.fromkeys(s for ln in b["lines"] for s in ln["source"]))
            c.add_widget(Txt("Sources: " + "; ".join(srcs), size=11, color=T.FAINT))
            add(c)
        elif into is not None:
            add(Txt("Pick the Moon's nakshatra too for body tendencies.", size=12, color=T.FAINT))
        add(Txt(r["note"], size=11, color=T.FAINT))

    # ---------------------------------------------------------------- lagna report, doshas, yogas
    def show_lagna_report(self):
        pr = self.person
        self.run_bg("Your nature", lambda: appcore.lagna_report_view(pr), self._render_lagna, root=True,
                    key="lagna")

    def _render_lagna(self, r):
        hero = self.add(Card(fill=T.ACCENT))
        hero.add_widget(Txt(f"{r['lagna']} rising", size=24, bold=True, color=T.WHITE))
        hero.add_widget(Txt(r["description"], size=14, color=T.rgba(T.WHITE, 0.9)))
        sections = [("Personality", "account", r["personality"]), ("Your mind (Moon)", "moon", r["mind"]),
                    ("Physical", "sparkle", r["physical"]), ("Health", "heart-outline", r["health"]),
                    ("Career", "briefcase-outline", r["career"]), ("Relationship", "message-text-outline",
                                                                     r["relationship"])]

        def sec(title, icon, lines):
            c = Card(spacing=dp(8))
            c.add_widget(Row(Icon(icon, size=20, color=T.ACCENT, box=dp(26)),
                             Txt(title, size=17, bold=True), height=dp(30)))
            for line in lines:
                c.add_widget(Txt("• " + line, size=14))
            return c

        def verdicts():
            c = Card(spacing=dp(8))
            c.add_widget(Txt("What the birth chart promises", size=17, bold=True))
            c.add_widget(Txt("The same birth-chart test your question answers use.", size=12, color=T.FAINT))
            for vd in r["verdicts"]:
                c.add_widget(Txt(f"[b]{vd['title']}[/b]   [color={hexc(T.TONE[vd['tone']])}]{vd['band']}[/color]",
                                 size=14, markup=True))
                c.add_widget(Txt(vd["text"], size=12, color=T.MUTED))
            return c

        def sources():
            box = Col(spacing=dp(4))
            for src in r["sources"]:
                box.add_widget(Txt(src, size=11, color=T.FAINT))
            return box

        self.add_in_steps([lambda t=t, i=i, ls=ls: sec(t, i, ls) for t, i, ls in sections if ls]
                          + [verdicts, sources], first=2)

    def show_doshas(self):
        pr = self.person
        self.run_bg("Dosha check", lambda: appcore.doshas_view(pr), self._render_doshas, root=True, key="doshas")

    def _render_doshas(self, ds):
        self.add(Txt("Each check says yes or no, why, and anything that softens it. A dosha is a pattern to "
                     "work with, not a fixed fate.", size=13, color=T.MUTED))
        for d in ds:
            tone = "hard" if d["present"] and not d["cancel"] else "mixed" if d["present"] else "good"
            c = self.add(Card(spacing=dp(6)))
            c.add_widget(Txt(f"[b]{d['name']}[/b]   [color={hexc(T.TONE[tone])}]{d['status']}[/color]", size=16,
                             markup=True))
            c.add_widget(Txt(d["why"], size=13))
            for x in d["cancel"]:
                c.add_widget(Txt("Softened: " + x, size=13, color=T.TONE["good"]))
            if d.get("note"):
                c.add_widget(Txt(d["note"], size=12, color=T.MUTED))
            c.add_widget(Txt(d["source"], size=11, color=T.FAINT))

    def show_yogas(self):
        pr = self.person
        self.run_bg("Yogas in your chart", lambda: appcore.yogas_view(pr), self._render_yogas, root=True,
                    key="yogas")

    def _render_yogas(self, ys):
        good = [y for y in ys if y["good"]]
        bad = [y for y in ys if not y["good"]]
        self.add(Txt(f"{len(good)} helpful and {len(bad)} difficult yogas found. Each shows what forms it, how "
                     f"strong it is, when it switches on and what is cited to strengthen it.", size=13,
                     color=T.MUTED))
        area_name = {"career": "Career", "money_job": "Money from job", "business": "Business", "health": "Health",
                     "family": "Family", "relationship": "Relationships", "property": "Property"}

        def card(y):
            tone = "good" if y["good"] else "hard"
            st_tone = {"Strong": "good", "Medium": "mixed", "Weak": "hard", "Cancelled": "hard"}.get(y["strength"],
                                                                                                    tone)
            c = Card(spacing=dp(6), fill=T.TONE_SOFT[tone] if not y["good"] else None)
            c.add_widget(Txt(f"[b]{y['name']}[/b]   [color={hexc(T.TONE[st_tone])}]{y['strength']}[/color]",
                             size=16, markup=True))
            c.add_widget(Txt("Formed by: " + y["formed_by"], size=13))
            if y["effect"]:
                c.add_widget(Txt(y["effect"], size=14))
            if y["areas"]:
                c.add_widget(Txt("Life areas: " + ", ".join(area_name.get(a, a) for a in y["areas"]), size=12,
                                 color=T.ACCENT))
            for n in y["notes"]:
                if n:
                    c.add_widget(Txt(n, size=12, color=T.MUTED))
            if y["activation"]:
                c.add_widget(Txt("When it switches on", size=14, bold=True))
                for a in y["activation"]:
                    c.add_widget(Txt("• " + a, size=12))
            c.add_widget(Txt("How to strengthen it", size=14, bold=True))
            for a in y["strengthen"]:
                c.add_widget(Txt(a, size=12))
            c.add_widget(Txt("Source: " + source_name(y["source"]) if y["source"].startswith("V") else
                             "Source: " + y["source"], size=11, color=T.FAINT))
            return c

        self.add_in_steps([lambda y=y: card(y) for y in good + bad], first=2)

    def show_planets(self):
        self.header("Planet positions", root=True)
        ns = appcore.planets_view(self.person)
        lg = self.add(Card(orientation="horizontal", spacing=dp(12)))
        lg.add_widget(centered(Well(icon="sunny", size=48)))
        c = Col(spacing=dp(2))
        c.add_widget(Txt(f"Rising sign {ns['lagna']['sign']} {ns['lagna']['deg']}", size=16, bold=True))
        c.add_widget(Txt(f"Moon sign {ns['moon_sign']} · Birth star {ns['birth_nakshatra']}", size=13,
                         color=T.MUTED))
        lg.add_widget(centered(c))
        for p in ns["planets"]:
            card = self.add(Card(orientation="horizontal", spacing=dp(12), padding=(dp(14), dp(12))))
            card.add_widget(centered(Well(planet=p["planet"], size=46)))
            cc = Col(spacing=dp(2))
            tag = f"  ·  {p['dignity']}" if p.get("dignity") else ""
            cc.add_widget(Txt(f"{p['planet']} in {p['sign']}{tag}" + ("  (R)" if p.get("retro") else ""), size=15,
                              bold=True))
            cc.add_widget(Txt(f"{p['deg']} · {p['nakshatra']} pada {p['pada']} · house {p['house']}", size=12,
                              color=T.MUTED))
            if p.get("owns"):
                cc.add_widget(Txt("Rules house " + ", ".join(str(h) for h in p["owns"]), size=12, color=T.FAINT))
            card.add_widget(cc)

    def show_dasha(self):
        pr = self.person
        self.run_bg("Dasha periods", lambda: appcore.dasha_view(pr), self._render_dasha, root=True, key="dasha")

    def _render_dasha(self, dv):
        self.add(Txt("Life runs through planet periods. The major period sets the theme and the sub-period "
                     "colours it.", size=13, color=T.MUTED))
        card = self.add(Card(spacing=dp(12)))
        for r in dv["running"]:
            self._dasha_row(card, r)
        self.section("Sub-periods in this major period", "progress")
        maha = dv["running"][0]["lord"]
        for r in dv["subs"] + [None] + dv["mahas"]:
            if r is None:
                self.section("All major periods", "timeline")
                continue
            lords = [maha, r["lord"]] if r["level"] == "Sub-period" else [r["lord"]]
            self.add(Tile(r["lord"] + ("  · now" if r["current"] else ""),
                          lambda lords=lords: self.go(lambda: self.show_period(lords)), planet=r["lord"],
                          sub=f"{r['start']:%d %b %Y} – {r['end']:%d %b %Y}",
                          icon_color=T.ACCENT))
        self.add(Txt("Tap any period to see what it means for you, and its sub-periods.", size=12, color=T.FAINT))

    def show_period(self, lords):
        pr = self.person
        name = " › ".join(lords)
        self.run_bg(name, lambda: appcore.period_view(pr, list(lords)), lambda v: self._render_period(v, lords))

    def _render_period(self, v, lords):
        head = self.add(Card(orientation="horizontal", spacing=dp(12)))
        head.add_widget(centered(Well(planet=lords[-1], size=54, glyph_size=28)))
        c = Col(spacing=dp(2))
        c.add_widget(Txt(f"{lords[-1]} {v['level'].lower()}" + ("  · now" if v["current"] else ""), size=18,
                         bold=True, color=T.ACCENT if v["current"] else T.INK))
        c.add_widget(Txt(f"{v['start']:%d %b %Y} – {v['end']:%d %b %Y}", size=13, color=T.MUTED))
        if len(lords) > 1:
            c.add_widget(Txt("Inside " + " › ".join(lords[:-1]), size=12, color=T.FAINT))
        head.add_widget(c)
        card = self.add(Card(spacing=dp(8)))
        card.add_widget(Txt("What this period is about", size=15, bold=True))
        card.add_widget(Txt(v["theme"], size=14))
        for f in v["facts"]:
            card.add_widget(Txt(appcore.report_facts_line(f), size=13, color=T.MUTED))
        if v.get("teaching"):
            card.add_widget(Txt("As taught: " + v["teaching"], size=13))
        self.section("Life areas in this period", "sparkle")
        areas = self.add(Card(spacing=dp(10)))
        for a in v["areas"]:
            row = Row(spacing=dp(10))
            row.add_widget(centered(Well(icon=a["icon"], size=36, color=T.TONE[a["tone"]], mode="inset")))
            cc = Col(spacing=dp(2))
            cc.add_widget(Txt(f"[b]{a['title']}[/b]   [color={hexc(T.TONE[a['tone']])}]{a['band']}[/color]",
                              size=14, markup=True))
            cc.add_widget(Txt("; ".join(a["reasons"]) + ".", size=12, color=T.MUTED))
            row.add_widget(cc)
            areas.add_widget(row)
        self.add(Txt("These verdicts use the same test as the period check in your question answers, so the two "
                     "agree. Day-to-day movement of the planets is shown separately on Today and the year cards.",
                     size=12, color=T.FAINT))
        if v["subs"]:
            self.section("Sub-periods inside it" if len(lords) == 1 else "Sub-sub-periods inside it", "progress")
            self.add_in_steps([lambda s=s: Tile(s["lord"] + ("  · now" if s["current"] else ""),
                                                lambda s=s: self.go(lambda: self.show_period(list(lords) + [s["lord"]])),
                                                planet=s["lord"], sub=f"{s['start']:%d %b %Y} – {s['end']:%d %b %Y}")
                               for s in v["subs"]], first=3)

    def show_panchang(self):
        pr = self.person
        self.run_bg("Panchang today", lambda: appcore.panchang_view(pr), self._render_panchang, root=True, key="panchang")

    def _render_panchang(self, pc):
        self.add(Txt(f"{date.fromisoformat(pc['date']):%A, %d %B %Y} · {pc['place']}", size=13, color=T.MUTED))
        grid = GridLayout(cols=2, spacing=dp(12), size_hint_y=None, row_default_height=dp(96),
                          row_force_default=True)
        grid.bind(minimum_height=grid.setter("height"))
        items = [("Tithi", f"{pc['tithi']['paksha']} {pc['tithi']['name']}", f"until {pc['tithi']['ends'][11:16]}",
                  "moon"),
                 ("Nakshatra", f"{pc['nakshatra']['name']} {pc['nakshatra']['pada']}",
                  f"until {pc['nakshatra']['ends'][11:16]}", "sparkle"),
                 ("Yoga", pc["yoga"]["name"], f"until {pc['yoga']['ends'][11:16]}", "orbit"),
                 ("Karana", pc["karana"]["name"], f"until {pc['karana']['ends'][11:16]}", "compass"),
                 ("Day", pc["vara"], f"lord {pc['day_lord']}", "calendar-today"),
                 ("Sun", f"{pc['sunrise'][11:16]} – {pc['sunset'][11:16]}", "rise and set", "sunny")]
        for name, val, sub, icon in items:
            c = Cell(orientation="vertical", padding=(dp(14), dp(10)), spacing=dp(2))
            c.add_widget(Row(Icon(icon, size=18, box=dp(22)), Txt(name, size=12, bold=True, color=T.MUTED),
                             height=dp(24)))
            c.add_widget(Txt(val, size=15, bold=True))
            c.add_widget(Txt(sub, size=11, color=T.FAINT))
            grid.add_widget(c)
        self.add(grid)
        self.section("Times to keep for routine work", "alert")
        self.add(chips([info_chip(f"{n} {pc[k][0][11:16]}–{pc[k][1][11:16]}", dot=T.TONE["hard"])
                        for n, k in (("Rahu kaal", "rahu_kaal"), ("Yamaganda", "yamaganda"),
                                     ("Gulika", "gulika_kaal"))]))
        self.section("Planetary hours (hora)", "clock")
        self.add(chips([info_chip(f"{h['start'][11:16]} {h['lord']}", dot=T.PLANET.get(h["lord"], ("", T.ACCENT))[1])
                        for h in pc["horas"][:24]]))

    def show_numerology(self):
        pr = self.person
        self.run_bg("Numerology", lambda: appcore.numerology_view(pr), self._render_numerology, root=True, key="numerology")

    def _render_numerology(self, nv):
        row = Row(height=dp(118), spacing=dp(12))
        nums = [("Mulank", nv["mulank"], "day number"), ("Bhagyank", nv["bhagyank"], "full date")]
        if nv.get("name"):
            nums.append(("Name", nv["name"]["full"], "name number"))
        for label, n, sub in nums:
            c = Cell(orientation="vertical", padding=(dp(8), dp(10)))
            c.add_widget(Label(text=str(n), bold=True, font_size=sp(34), color=T.ACCENT))
            c.add_widget(Label(text=label, bold=True, font_size=sp(13), color=T.INK, size_hint_y=None,
                               height=dp(18)))
            c.add_widget(Label(text=sub, font_size=sp(11), color=T.FAINT, size_hint_y=None, height=dp(16)))
            row.add_widget(c)
        self.add(row)
        self.section("Lo Shu grid", "grid")
        grid = GridLayout(cols=3, spacing=dp(10), size_hint_y=None, height=dp(3 * 64 + 20))
        counts = {int(k): v for k, v in nv["counts"].items()}
        for n in (4, 9, 2, 3, 5, 7, 8, 1, 6):
            k = counts.get(n, 0)
            c = Cell(mode="raised" if k else "inset")
            c.add_widget(Label(text=str(n) * k if k else "–", bold=True, font_size=sp(20),
                               color=T.ACCENT if k else T.FAINT))
            grid.add_widget(c)
        self.add(grid)
        tags = [info_chip(f"Missing {n}", T.TONE["hard"]) for n in nv["missing"]] + \
               [info_chip(f"Repeated {n}", T.TONE["good"]) for n in nv["repeated"]] + \
               [info_chip(f"Milestone age {a}", T.ACCENT) for a in nv["lucky_ages"]]
        if tags:
            self.add(chips(tags))
        self.section("Reading", "report")
        for ln in nv["lines"]:
            if ln.startswith(("  ", "Lo Shu")):
                continue
            self.add(Card(padding=(dp(14), dp(12)))).add_widget(Txt(ln, size=14))

    def show_about(self):
        self.header("About Astro", root=True)
        c = self.add(Card(spacing=dp(8)))
        c.add_widget(Txt(f"Astro {APP_VERSION}", size=20, bold=True))
        for t in ("Every answer comes from written rules: classical texts (BPHS, Phaladeepika, Prasna Marga) and "
                  "teaching notes kept in the app's rules files, each with its source.",
                  "No AI is used. Birth details are kept only on this phone (People in the side menu), and are sent "
                  "to the app's Google Sheet only when you tick the box on the birth details screen. Nothing else is "
                  "sent.",
                  "Planet positions: Swiss Ephemeris (AGPL). Place names: GeoNames (CC BY 4.0). Icons: Material "
                  "Design Icons (Apache 2.0).",
                  "Readings are likelihoods from chart rules, not certainties."):
            c.add_widget(Txt(t, size=14, color=T.MUTED))


if __name__ == "__main__":
    AstroApp().run()
