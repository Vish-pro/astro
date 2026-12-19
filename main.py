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
from kivy.utils import escape_markup, get_color_from_hex as hexc

import appcore

APP_VERSION = "0.15"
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
                         size_hint_y=None, halign="left", valign="top", **kw)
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
        return key == 27 and self.back()  # Android back key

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
                text, err = work(), None
            except ValueError as e:
                text, err = None, str(e)
            except Exception:  # keep the app alive and show what went wrong
                text, err = None, "Something went wrong in the engine:\n" + traceback.format_exc(limit=3)
            Clock.schedule_once(lambda *_: self._done(title, text, err))

        threading.Thread(target=job, daemon=True).start()

    def _done(self, title, text, err):
        self.busy = False
        if err:
            self.stack.pop()  # drop the failed page; go back to where the person was
            self.stack[-1]()
            self.page.col.add_widget(Text(err, color=ERROR), index=len(self.page.col.children))
            return
        self.stack[-1] = lambda: self.show_result(title, text)
        self.show_result(title, text)

    # screens
    def show_birth(self):
        self.header("Birth details", "Used only while the app is open. Nothing is saved or sent anywhere.")
        p = self.page
        self.f_name = p.add(field("Name (optional, for numerology)"))
        self.f_date = p.add(field("Date of birth, e.g. 21-07-1998", "datetime"))
        self.f_time = p.add(field("Time of birth, e.g. 6:10 PM"))
        self.f_place = p.add(field("Town of birth, e.g. Karkala or Mangaluru, Karnataka"))
        if self.person:
            self.f_name.text = self.person.name or ""
            self.f_date.text = f"{self.person.born:%d-%m-%Y}"
            self.f_time.text = self.person.time_hm
            self.f_place.text = self.person.place.name
        self.f_place.bind(on_text_validate=lambda *_: self.search_place())
        p.add(button("Find town", self.search_place))
        self.place_box = p.add(BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8)))
        self.place_box.bind(minimum_height=self.place_box.setter("height"))
        if self.picked_place:
            self._show_picked()
        self.birth_err = p.add(Text("", color=ERROR))
        p.add(button("Continue", self.submit_birth, primary=True))
        p.add(Text(f"Astro {APP_VERSION}. Likelihoods from classical chart rules, not certainties. "
                   "No AI and no internet are used.", size=12, color=MUTED))

    def search_place(self):
        self.picked_place = None
        self.place_box.clear_widgets()
        self.place_box.add_widget(Text("Looking up…", color=MUTED))

        def job():
            hits, msg = appcore.find_places(self.f_place.text)
            Clock.schedule_once(lambda *_: self._place_results(hits, msg))

        threading.Thread(target=job, daemon=True).start()

    def _place_results(self, hits, msg):
        self.place_box.clear_widgets()
        if msg:
            self.place_box.add_widget(Text(msg, color=ERROR))
            return
        self.place_box.add_widget(Text("Tap the right town:", size=14, color=MUTED))
        for h in hits[:6]:
            self.place_box.add_widget(button(h.label(), lambda h=h: self._pick(h), height=60))

    def _pick(self, hit):
        self.picked_place = hit
        self.place_box.clear_widgets()
        self._show_picked()

    def _show_picked(self):
        self.place_box.add_widget(Text("Place: " + self.picked_place.label(), color=ACCENT))

    def submit_birth(self):
        place = self.picked_place
        if place is None and self.person and self.f_place.text.strip() == self.person.place.name:
            place = self.person.place
        try:
            self.person = appcore.make_person(self.f_date.text, self.f_time.text, place, self.f_name.text)
        except ValueError as e:
            self.birth_err.text = str(e)
            return
        except Exception:
            self.birth_err.text = "Could not build the chart:\n" + traceback.format_exc(limit=2)
            return
        self.picked_place = place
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
        f = p.add(field("Date, e.g. 15-01-2027", "datetime"))
        p.add(button("Answer", lambda: self.go(lambda: self.run_bg(
            "Answer", lambda: appcore.ask(self.person, leaf["id"], f.text, asked=asked))), primary=True))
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
