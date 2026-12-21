"""Glue between the Android screens and the engine.

Plain Python with no Kivy import, so it runs and is tested on a desktop too.
No AI and no network: every answer comes from the engine's rules files.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from jyotish import core, forecast, numerology, places, questions, scenes, writeup
from jyotish.session import parse_day, parse_time

__all__ = ["Person", "build_date", "build_time", "show_time", "parse_date_text", "parse_time_text", "find_places", "make_person", "categories", "subtopics",
           "question_list", "ask", "match_text", "today", "next_months", "year_situations", "numerology_text"]


@dataclass
class Person:
    """One set of birth details, held in memory only for this run of the app."""
    born: date
    time_hm: str
    place: places.PlaceHit
    name: str | None
    chart: core.Chart

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.place.tz)

    def summary(self) -> str:
        return f"{self.born:%a %d %b %Y}, {show_time(self.time_hm)}, {self.place.label()}"


def warm_up() -> None:
    """Load the town list and rules ahead of time (the town list takes a few seconds on a phone)."""
    places.find("Mangaluru")
    questions.tree()


def find_places(text: str) -> tuple[list[places.PlaceHit], str | None]:
    """Matching towns, best first, or ([], message with suggestions)."""
    text = (text or "").strip()
    if len(text) < 2:
        return [], "Type at least two letters of the town."
    try:
        hit, others = places.resolve(text)
    except LookupError as e:
        return [], str(e).replace(" You can also give --lat, --lon and --tz.", "")
    return [hit, *others], None


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def build_date(dd: str, mm: str, yyyy: str, what: str = "date of birth",
               years: tuple[int, int] = (1800, 2100)) -> date:
    """Day, month and year boxes (digits only) -> date. Raises ValueError with a plain message."""
    dd, mm, yyyy = (x.strip() for x in (dd or "", mm or "", yyyy or ""))
    if not (dd and mm and yyyy):
        raise ValueError(f"Please fill in the day, month and year of the {what}.")
    if not (dd.isdigit() and mm.isdigit() and yyyy.isdigit()):
        raise ValueError(f"Please use digits only for the {what}.")
    if len(yyyy) != 4:
        raise ValueError(f"Please type the year of the {what} with four digits, like 1990.")
    y, m, d = int(yyyy), int(mm), int(dd)
    if not 1 <= m <= 12:
        raise ValueError("The month must be from 1 to 12.")
    if not years[0] <= y <= years[1]:
        raise ValueError(f"Please check the year of the {what}.")
    try:
        return date(y, m, d)
    except ValueError:
        raise ValueError(f"{MONTHS[m - 1]} {y} has no day {d}.") from None


def build_time(hh: str, mi: str, ampm: str | None) -> str:
    """Hour and minute boxes plus AM/PM -> 'HH:MM' (24-hour).

    Hours 13 to 23 (and 0) are 24-hour time and need no AM/PM. Hours 1 to 12 must come with
    AM or PM: 4:20 is never guessed to be morning.
    """
    hh, mi = (hh or "").strip(), (mi or "").strip()
    if not hh:
        raise ValueError("Please fill in the hour of birth.")
    if not mi:
        mi = "0"
    if not (hh.isdigit() and mi.isdigit()):
        raise ValueError("Please use digits only for the time of birth.")
    h, m = int(hh), int(mi)
    if m > 59:
        raise ValueError("Minutes must be from 0 to 59.")
    ap = (ampm or "").strip().upper() or None
    if h > 23:
        raise ValueError("The hour must be from 0 to 23, or 1 to 12 with AM or PM.")
    if 1 <= h <= 12:
        if ap not in ("AM", "PM"):
            raise ValueError(f"Is {h}:{m:02d} in the morning or the evening? Please tap AM or PM.")
        if ap == "PM" and h < 12:
            h += 12
        elif ap == "AM" and h == 12:
            h = 0
    elif ap == "AM" and h >= 13:
        raise ValueError(f"{h}:{m:02d} is already 24-hour time, so it can't be AM. Tap PM or clear AM.")
    return f"{h:02d}:{m:02d}"


def show_time(hm: str) -> str:
    """'16:20' -> '4:20 PM'."""
    h, m = map(int, hm.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def parse_date_text(text: str) -> date | None:
    """Typed date in any common form, including bare digits like 15081990."""
    t = (text or "").strip()
    if t.isdigit() and len(t) == 8:
        try:
            return date(int(t[4:]), int(t[2:4]), int(t[:2]))
        except ValueError:
            return None
    return parse_day(t)


def parse_time_text(text: str) -> str | None:
    """Typed time; 1 to 12 without AM/PM is refused as ambiguous (returns None)."""
    import re
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:. ]?(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*", (text or "").lower())
    if not m:
        return None
    ap = m.group(3).replace(".", "").upper() if m.group(3) else None
    try:
        return build_time(m.group(1), m.group(2) or "0", ap)
    except ValueError:
        return None


def make_person(born: date | str, time_hm: str, place: places.PlaceHit | None, name: str = "") -> Person:
    """Build the chart from a checked date and 24-hour 'HH:MM' (strings are parsed strictly).

    Raises ValueError with a plain message."""
    d = born if isinstance(born, date) else parse_date_text(born)
    if d is None:
        raise ValueError("Please type the date of birth like 15-08-1990.")
    if not (1800 <= d.year <= 2100):
        raise ValueError("Please check the year of birth.")
    t = time_hm if re_hm(time_hm) else parse_time_text(time_hm)
    if t is None:
        raise ValueError("Please give the time of birth with AM or PM, like 4:20 PM, or as 16:20.")
    if place is None:
        raise ValueError("Please search for the place of birth and pick it from the list.")
    local = datetime.fromisoformat(f"{d.isoformat()}T{t}")
    p = core.Place(place.name, place.lat, place.lon, place.tz)
    chart = core.natal_chart(core.Birth("app", local, p), core.Settings())
    return Person(d, t, place, (name or "").strip() or None, chart)


def re_hm(t: str) -> bool:
    """True for an already-checked 24-hour 'HH:MM' with two-digit hour."""
    return (isinstance(t, str) and len(t) == 5 and t[2] == ":" and t[:2].isdigit() and t[3:].isdigit()
            and int(t[:2]) < 24 and int(t[3:]) < 60)


# ---- guided question menu -------------------------------------------------

def categories() -> list[tuple[str, str]]:
    return [(k, c["title"]) for k, c in questions.tree()["categories"].items()]


def subtopics(cat: str) -> list[tuple[str, str]]:
    return [(k, s["title"]) for k, s in questions.tree()["categories"][cat]["subs"].items()]


def question_list(cat: str, sub: str) -> list[dict]:
    """Each item: id, q (text), ask ('event' when a date helps) and ask_text."""
    L = questions.leaves()
    return [L[q["id"]] for q in questions.tree()["categories"][cat]["subs"][sub]["questions"]]


def match_text(text: str) -> tuple[list[dict], str | None]:
    """Guided questions closest to free text (best first), or ([], message)."""
    text = (text or "").strip()
    if not text:
        return [], "Please type a question."
    if msg := questions.left_out(text):
        return [], msg
    ranked = questions.match(text)
    if not ranked:
        return [], "I could not match that. Please pick from the topics instead."
    return [leaf for _, leaf in ranked[:4]], None


def ask(person: Person, qid: str, event_text: "str | date | None" = "", asked: str | None = None,
        now: datetime | None = None) -> str:
    """Answer one guided question. event_text: optional date (interview, result) to check."""
    event = None
    if isinstance(event_text, date):
        event = datetime(event_text.year, event_text.month, event_text.day, 12, tzinfo=person.tz)
    elif event_text and event_text.strip():
        d = parse_date_text(event_text)
        if d is None:
            raise ValueError("Please type the date like 15-01-2027, or leave it empty.")
        event = datetime(d.year, d.month, d.day, 12, tzinfo=person.tz)
    r = questions.answer(person.chart, asked, asked_at=now, qid=qid, event=event)
    return r["text"]


# ---- forecasts ------------------------------------------------------------

def today(person: Person, d: date | None = None) -> str:
    d = d or datetime.now(person.tz).date()
    return writeup.day(forecast.day(person.chart, d))


def next_months(person: Person, months: int = 3, start: date | None = None) -> str:
    s = datetime.combine(start or datetime.now(person.tz).date(), datetime.min.time(), tzinfo=person.tz)
    rows = forecast.period_report(person.chart, s, s + timedelta(days=30.44 * months))
    return "\n\n".join(writeup.period(r) for r in rows) or "No change of period found."


def year_situations(person: Person, year: int) -> str:
    tl = scenes.timeline(person.chart, year, person.chart.settings)
    when = datetime(year, 7, 1, tzinfo=person.tz)
    ch = forecast.dasha_chain(person.chart, when, 2)
    line = (f"Running period in mid-{year}: {ch[0].lord} major period with {ch[1].lord} sub-period"
            f" (to {ch[1].end.astimezone(person.tz):%d %b %Y}).")
    return scenes.render_text(tl, line)


def numerology_text(person: Person) -> str:
    return numerology.reading(person.born, person.name)["text"]
