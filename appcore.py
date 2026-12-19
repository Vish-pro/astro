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

__all__ = ["Person", "parse_day", "parse_time", "find_places", "make_person", "categories", "subtopics",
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
        return f"{self.born:%d %b %Y}, {self.time_hm}, {self.place.label()}"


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


def make_person(day_text: str, time_text: str, place: places.PlaceHit | None, name: str = "") -> Person:
    """Validate the typed details and build the chart. Raises ValueError with a plain message."""
    d = parse_day(day_text or "")
    if d is None:
        raise ValueError("Please type the date of birth like 21-07-1998.")
    if not (1800 <= d.year <= 2100):
        raise ValueError("Please check the year of birth.")
    t = parse_time(time_text or "")
    if t is None:
        raise ValueError("Please type the time of birth like 6:10 PM or 18:10.")
    if place is None:
        raise ValueError("Please search for the place of birth and pick it from the list.")
    local = datetime.fromisoformat(f"{d.isoformat()}T{t}")
    p = core.Place(place.name, place.lat, place.lon, place.tz)
    chart = core.natal_chart(core.Birth("app", local, p), core.Settings())
    return Person(d, t, place, (name or "").strip() or None, chart)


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


def ask(person: Person, qid: str, event_text: str = "", asked: str | None = None,
        now: datetime | None = None) -> str:
    """Answer one guided question. event_text: optional date (interview, result) to check."""
    event = None
    if event_text and event_text.strip():
        d = parse_day(event_text)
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
