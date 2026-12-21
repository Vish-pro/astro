"""Astro: the Android app around the Vedic astrology engine.

Enter date, time and place of birth; the charts are built behind the scenes.
Then ask questions from the guided menu or read dated situations. No AI, no
internet: every answer comes from the rules files in rules/.
"""
from __future__ import annotations

import threading
import traceback
from datetime import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.utils import escape_markup, get_color_from_hex as hexc

import appcore

APP_VERSION = "0.16"
BG = hexc("#12141c")
CARD = hexc("#232838")
ACCENT = hexc("#e08a2c")
TEXT = hexc("#eef0f5")
MUTED = hexc("#9aa1b5")
ERROR = hexc("#ff7b6b")


# ---- small widgets --------------------------------------------------------

class Text(Label):
    """Wrapping label that grows to fit its text."""

    def __init__(self, text="", size=16, color=TEXT, bold=False, markup=False, **kw):
        super().__init__(text=text, font_size=sp(size), color=color, bold=bold, markup=markup,
                         size_hint_y=None, height=0, halign="left", valign="top", **kw)
        self.bind(width=lambda *_: setattr(self, "text_size", (self.width, None)),
                  texture_size=lambda *_: setattr(self, "height", self.texture_size[1] + dp(4)))


def button(text, on_press, primary=False, height=52):
    b = Button(text=text, size_hint_y=None, height=dp(height), font_size=sp(16),
               background_normal="", background_down="",
               background_color=ACCENT if primary else CARD, color=TEXT,
               halign="center", valign="middle")
    b.bind(width=lambda *_: setattr(b, "text_size", (b.width - dp(24), None)))
    b.bind(on_release=lambda *_: on_press())
    return b


def field(hint, input_type="text"):
    return TextInput(hint_text=hint, multiline=False, size_hint_y=None, height=dp(48), font_size=sp(17),
                     background_color=CARD, foreground_color=TEXT, hint_text_color=MUTED,
                     cursor_color=ACCENT, padding=(dp(12), dp(12)), input_type=input_type,
                     write_tab=False)


def digits(hint, maxlen, width):
    """A digits-only box that opens the number pad, keeps at most maxlen digits."""
    f = TextInput(hint_text=hint, multiline=False, size_hint=(width, None), height=dp(52), font_size=sp(19),
                  background_color=CARD, foreground_color=TEXT, hint_text_color=MUTED, cursor_color=ACCENT,
                  padding=(dp(8), dp(13)), halign="center", input_type="number", input_filter="int",
                  write_tab=False)
    f.maxlen = maxlen
    f.next_box = None

    def _limit(inst, val):
        if len(val) > inst.maxlen:
            inst.text = val[:inst.maxlen]
        elif len(val) == inst.maxlen and inst.next_box is not None and inst.focus:
            inst.next_box.focus = True  # jump to the next box like a phone form

    f.bind(text=_limit)
    return f


def row(*widgets, height=52):
    r = BoxLayout(size_hint_y=None, height=dp(height), spacing=dp(8))
    for w in widgets:
        r.add_widget(w)
    return r


class DateBoxes(BoxLayout):
    """Day, month and year boxes on the number pad, with a line that reads the date back."""

    def __init__(self, what, years=(1800, 2100), **kw):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(56), spacing=dp(4), **kw)
        self.what, self.years = what, years
        self.on_change = None
        self.dd, self.mm, self.yy = digits("DD", 2, 0.27), digits("MM", 2, 0.27), digits("YYYY", 4, 0.46)
        self.dd.next_box, self.mm.next_box = self.mm, self.yy
        self.add_widget(row(self.dd, self.mm, self.yy))
        self.echo = Text("", size=14, color=MUTED)
        self.add_widget(self.echo)
        self.bind(minimum_height=self.setter("height"))
        for f in (self.dd, self.mm, self.yy):
            f.bind(text=lambda *_: self._echo())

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
            self.echo.text, self.echo.color = "", MUTED
            return
        try:
            self.echo.text, self.echo.color = f"{self.value():%A, %d %B %Y}", ACCENT
        except ValueError as e:
            self.echo.text, self.echo.color = str(e), ERROR


class TimeBoxes(BoxLayout):
    """Hour and minute on the number pad plus AM/PM buttons; reads the time back."""

    def __init__(self, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(56), spacing=dp(4), **kw)
        self.hh, self.mi = digits("HH", 2, 0.24), digits("MM", 2, 0.24)
        self.hh.next_box = self.mi
        self.on_change = None
        self.am, self.pm = (ToggleButton(text=t, group=f"ampm{id(self)}", size_hint=(0.26, None),
                                         height=dp(52), font_size=sp(17), background_normal="",
                                         background_down="", background_color=CARD, color=TEXT,
                                         allow_no_selection=True) for t in ("AM", "PM"))
        for t in (self.am, self.pm):
            t.bind(state=lambda inst, st: (setattr(inst, "background_color", ACCENT if st == "down" else CARD),
                                           self._echo()))
        self.add_widget(row(self.hh, self.mi, self.am, self.pm))
        self.echo = Text("", size=14, color=MUTED)
        self.add_widget(self.echo)
        self.bind(minimum_height=self.setter("height"))
        for f in (self.hh, self.mi):
            f.bind(text=lambda *_: self._echo())

    def ampm(self):
        return "AM" if self.am.state == "down" else "PM" if self.pm.state == "down" else None

    def value(self) -> str:
        return appcore.build_time(self.hh.text, self.mi.text, self.ampm())

    def set(self, hm: str):
        h, m = map(int, hm.split(":"))
        self.hh.text, self.mi.text = str((h % 12) or 12), f"{m:02d}"
        (self.pm if h >= 12 else self.am).state = "down"

    def _echo(self):
        if self.on_change:
            self.on_change()
        if not self.hh.text:
            self.echo.text = "Tap AM or PM, or type 24-hour time like 16:20."
            self.echo.color = MUTED
            return
        try:
            v = self.value()
            self.echo.text, self.echo.color = f"Time of birth: {appcore.show_time(v)} ({v})", ACCENT
        except ValueError as e:
            self.echo.text, self.echo.color = str(e), ERROR


class Page(BoxLayout):
    """A scrolling column: title, then whatever the screen adds."""

    def __init__(self, **kw):
        super().__init__(orientation="vertical", **kw)
        self.scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(10),
                             padding=(dp(16), dp(16), dp(16), dp(24)))
        self.col.bind(minimum_height=self.col.setter("height"))
        self.scroll.add_widget(self.col)
        self.add_widget(self.scroll)

    def clear(self):
        self.col.clear_widgets()
        self.scroll.scroll_y = 1

    def add(self, w):
        self.col.add_widget(w)
        return w


# ---- the app --------------------------------------------------------------

class AstroApp(App):
    title = "Astro"

    def build(self):
        Window.clearcolor = BG
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self._on_key)
        self.person: appcore.Person | None = None
        self.picked_place = None
        self.busy = False
        self.sync = getattr(self, "sync", False)  # tests run engine work inline
        self.event_dates: dict = {}
        self.stack: list = []
        self.page = Page()
        # Load the town list in the background; it takes a few seconds on a phone.
        threading.Thread(target=appcore.warm_up, daemon=True).start()
        self.go(self.show_birth)
        return self.page

    # navigation
    def go(self, render):
        self.stack.append(render)
        render()

    def back(self) -> bool:
        if self.busy or len(self.stack) <= 1:
            return False
        self.stack.pop()
        self.stack[-1]()
        return True

    def home(self):
        self.stack = [self.show_birth, self.show_home]
        self.show_home()

    def _on_key(self, _win, key, *_):
        if key != 27:  # Android back key
            return False
        return True if self.busy else self.back()  # while working, ignore it instead of closing the app

    def bg(self, work, done):
        """Run work() off the main thread and pass its result to done() on the main thread."""
        if self.sync:
            done(work())
            return

        def job():
            res = work()
            Clock.schedule_once(lambda *_: done(res))

        threading.Thread(target=job, daemon=True).start()

    def header(self, title, sub=None):
        p = self.page
        p.clear()
        p.add(Text(escape_markup(title), size=22, bold=True, markup=True))
        if sub:
            p.add(Text(sub, size=14, color=MUTED))

    def nav(self, home=True):
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(10))
        if len(self.stack) > 1:
            row.add_widget(button("Back", self.back))
        if home and self.person:
            row.add_widget(button("Home", self.home))
        self.page.add(row)

    def run_bg(self, title, work):
        """Run engine work off the main thread, then show its text as a result page."""
        if self.busy:
            return
        self.busy = True
        self.header(title)
        self.page.add(Text("Working it out…", color=MUTED))

        def job():
            try:
                return work(), None
            except ValueError as e:
                return None, str(e)
            except Exception:  # keep the app alive and show what went wrong
                return None, "Something went wrong in the engine:\n" + traceback.format_exc(limit=3)

        self.bg(job, lambda r: self._done(title, *r))

    def _done(self, title, text, err):
        self.busy = False
        if err:
            self.stack.pop()  # drop the failed page; go back to where the person was
            self.stack[-1]()
            self.page.col.add_widget(Text(err, color=ERROR), index=len(self.page.col.children) - 1)
            self.page.scroll.scroll_y = 1
            return
        self.stack[-1] = lambda: self.show_result(title, text)
        self.show_result(title, text)

    # screens
    def show_birth(self):
        self.header("Birth details", "Used only while the app is open. Nothing is saved or sent anywhere.")
        p = self.page
        self.f_name = p.add(field("Name (optional, for numerology)"))
        p.add(Text("Date of birth (day, month, year)", size=14, color=MUTED))
        self.f_date = p.add(DateBoxes("date of birth"))
        p.add(Text("Time of birth", size=14, color=MUTED))
        self.f_time = p.add(TimeBoxes())
        p.add(Text("Town of birth", size=14, color=MUTED))
        self.f_place = p.add(field("e.g. Udupi, or Mangaluru, Karnataka"))
        if self.person:
            self.f_name.text = self.person.name or ""
            self.f_date.set(self.person.born)
            self.f_time.set(self.person.time_hm)
            self.f_place.text = self.person.place.name
        self.f_time._echo()
        self._after_pick = None
        clear = lambda: setattr(self.birth_err, "text", "") if hasattr(self, "birth_err") else None  # noqa: E731
        self.f_date.on_change = self.f_time.on_change = clear
        self.f_place.bind(on_text_validate=lambda *_: self.search_place())
        self.f_place.bind(text=lambda *_: self._place_edited())
        p.add(button("Find town", self.search_place))
        self.place_box = p.add(BoxLayout(orientation="vertical", size_hint_y=None, height=0, spacing=dp(8)))
        self.place_box.bind(minimum_height=self.place_box.setter("height"))
        if self.picked_place:
            self._show_picked()
        self.birth_err = p.add(Text("", color=ERROR))
        self.f_place.bind(text=lambda *_: clear())
        p.add(button("Continue", self.submit_birth, primary=True))
        p.add(Text(f"Astro {APP_VERSION}. Likelihoods from classical chart rules, not certainties. "
                   "No AI and no internet are used.", size=12, color=MUTED))

    def _place_edited(self):
        # Typing a different town drops the earlier pick, so an old town is never used by mistake.
        if self.picked_place and self.f_place.text.strip() != self.picked_place.name:
            self.picked_place = None
            self.place_box.clear_widgets()

    def search_place(self, then=None):
        self._after_pick = None
        self.picked_place = None
        self.place_box.clear_widgets()
        self.place_box.add_widget(Text("Looking up…", color=MUTED))
        text = self.f_place.text
        self.bg(lambda: appcore.find_places(text), lambda r: self._place_results(*r, then=then))

    def _place_results(self, hits, msg, then=None):
        self.place_box.clear_widgets()
        if msg:
            self.place_box.add_widget(Text(msg, color=ERROR))
            self._show_err(msg)
            return
        if len(hits) == 1:
            self._pick(hits[0])
            if then:
                then()
            return
        self.place_box.add_widget(Text("Tap the right town:", size=14, color=MUTED))
        for h in hits[:6]:
            self.place_box.add_widget(button(h.label(), lambda h=h: self._pick(h), height=60))
        if then:
            self._after_pick = then  # tapping a town carries on to the next page
            self._show_err("Several towns have that name. Tap the right one.")

    def _pick(self, hit):
        self.picked_place = hit
        self.f_place.text = hit.name
        self.picked_place = hit  # setting the text above must not drop the pick
        self.place_box.clear_widgets()
        self._show_picked()
        self.birth_err.text = ""
        then, self._after_pick = self._after_pick, None
        if then:
            then()

    def _show_picked(self):
        self.place_box.add_widget(Text("Place: " + self.picked_place.label(), color=ACCENT))

    def _show_err(self, msg):
        self.birth_err.text = msg
        self.page.scroll.scroll_to(self.birth_err, padding=dp(80), animate=False)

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
            self.search_place(then=self.submit_birth)  # look it up for them; continues if only one town fits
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
        self.go(self.show_home)

    def show_home(self):
        pr = self.person
        self.header("What would you like to know?", pr.summary())
        now = datetime.now(pr.tz)
        year = now.year + (1 if now.month >= 11 else 0)  # late in the year, show next year first
        p = self.page
        p.add(button("Ask a question (guided menu)", lambda: self.go(self.show_topics), primary=True))
        p.add(button("Type your own question", lambda: self.go(self.show_free_text)))
        p.add(button("Today", lambda: self.go(lambda: self.run_bg("Today", lambda: appcore.today(pr)))))
        p.add(button("Next 3 months, period by period",
                     lambda: self.go(lambda: self.run_bg("Next 3 months", lambda: appcore.next_months(pr, 3)))))
        for y in (year, year + 1):
            p.add(button(f"{y}: likely situations, window by window",
                         lambda y=y: self.go(lambda: self.run_bg(f"{y} situations",
                                                                 lambda: appcore.year_situations(pr, y)))))
        p.add(button("Numerology", lambda: self.go(lambda: self.run_bg("Numerology",
                                                                       lambda: appcore.numerology_text(pr)))))
        p.add(button("Change birth details", self.change_birth))

    def change_birth(self):
        self.stack = [self.show_birth]
        self.show_birth()

    def show_list(self, title, items, sub=None):
        self.header(title, sub)
        for label, action in items:
            self.page.add(button(label, action, height=56))
        self.nav()

    def show_topics(self):
        self.show_list("Pick a topic", [(t, lambda k=k, t=t: self.go(lambda: self.show_subs(k, t)))
                                        for k, t in appcore.categories()])

    def show_subs(self, cat, cat_title):
        self.show_list(cat_title, [(t, lambda k=k, t=t: self.go(lambda: self.show_questions(cat, k, t)))
                                   for k, t in appcore.subtopics(cat)])

    def show_questions(self, cat, sub, sub_title):
        self.show_list(sub_title, [(q["q"], lambda q=q: self.open_question(q))
                                   for q in appcore.question_list(cat, sub)])

    def open_question(self, leaf, asked=None):
        if leaf.get("ask") == "event":
            self.go(lambda: self.show_event(leaf, asked))
        else:
            self.go(lambda: self.run_bg("Answer", lambda: appcore.ask(self.person, leaf["id"], asked=asked)))

    def show_event(self, leaf, asked):
        self.header(leaf["q"], "A date makes the answer sharper. Leave it empty to scan the next 18 months.")
        p = self.page
        p.add(Text(leaf.get("ask_text", "Date that matters:"), color=MUTED, size=15))
        boxes = p.add(DateBoxes("date", years=(1900, 2200)))
        if leaf["id"] in self.event_dates:
            boxes.set(self.event_dates[leaf["id"]])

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
            self.go(lambda: self.run_bg("Answer", lambda: appcore.ask(self.person, leaf["id"], ev, asked=asked)))

        err = p.add(Text("", color=ERROR))
        p.add(button("Answer", answer, primary=True))
        self.nav()

    def show_free_text(self):
        self.header("Type your question", "Example: I applied for a job, will I get it?")
        p = self.page
        self.f_q = p.add(TextInput(hint_text="Your question", size_hint_y=None, height=dp(110),
                                   font_size=sp(17), background_color=CARD, foreground_color=TEXT,
                                   hint_text_color=MUTED, cursor_color=ACCENT, padding=(dp(12), dp(12))))
        self.q_err = p.add(Text("", color=ERROR))
        p.add(button("Find the question", self.match_free_text, primary=True))
        self.nav()

    def match_free_text(self):
        text = self.f_q.text.strip()
        leaves, msg = appcore.match_text(text)
        if msg:
            self.q_err.text = msg
            return
        self.go(lambda: self.show_list(
            "Which one do you mean?",
            [(f"{lf['q']}\n({lf['cat_title']} > {lf['sub_title']})", lambda lf=lf: self.open_question(lf, text))
             for lf in leaves],
            "Pick the closest question."))

    def show_result(self, title, text):
        self.header(title)
        lines = text.split("\n")
        body = []
        for ln in lines:
            e = escape_markup(ln)
            if ln.startswith(("Verdict:", "Answer:", "Likely window:")) or ln.endswith(":") and len(ln) < 40:
                e = f"[b]{e}[/b]"
            body.append(e)
        self.page.add(Text("\n".join(body), size=16, markup=True))
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(10))
        row.add_widget(button("Copy text", lambda: Clipboard.copy(text)))
        self.page.add(row)
        self.nav()


if __name__ == "__main__":
    AstroApp().run()
