"""Guided question session: type birth details once, then pick questions from the menu.

Everything is built behind the scenes; the person only sees questions and answers.
No AI: the menu, matching and answers all come from rules files and templates.
"""
from __future__ import annotations

import re
import sys
from datetime import date, datetime
from typing import Callable
from zoneinfo import ZoneInfo

from . import core, places, questions


def parse_day(s: str) -> date | None:
    s = s.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %m %Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def parse_time(s: str) -> str | None:
    """'18:10', '6:10 pm', '6.10 PM', '0610' -> 'HH:MM' (24-hour)."""
    m = re.fullmatch(r"\s*(\d{1,2})[:. ]?(\d{2})\s*(am|pm)?\s*", s.lower())
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3)
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None


def _ask(inp: Callable[[str], str], prompt: str, parse, err: str):
    while True:
        v = parse(inp(prompt))
        if v is not None:
            return v
        print(err)


def run(inp: Callable[[str], str] = input, out=sys.stdout, asked_at: datetime | None = None) -> None:
    say = lambda s="": print(s, file=out)  # noqa: E731
    say("Birth details (used only for this session).")
    d = _ask(inp, "Date of birth (DD-MM-YYYY): ", parse_day, "Please type a date like 21-07-1998.")
    t = _ask(inp, "Time of birth (e.g. 6:10 PM or 18:10): ", parse_time, "Please type a time like 6:10 PM.")
    while True:
        try:
            hit, others = places.resolve(inp("Place of birth (town, or 'town, state'): "))
            break
        except LookupError as e:
            say(str(e))
    say(f"Place used: {hit.label()}" + (". Others with that name: " + "; ".join(o.label() for o in others[:3])
                                         + ". Type 'town, state' next time to pick another." if others else "."))
    place = core.Place(hit.name, hit.lat, hit.lon, hit.tz)
    chart = core.natal_chart(core.Birth("session", datetime.fromisoformat(f"{d.isoformat()}T{t}"), place),
                             core.Settings())
    T = questions.tree()
    cats = list(T["categories"].values())
    while True:
        say()
        say("Main topics:")
        for i, c in enumerate(cats, 1):
            say(f"  {i}. {c['title']}")
        pick = inp("Pick a topic number, or type your question (q to quit): ").strip()
        if pick.lower() in ("q", "quit", "exit"):
            return
        leaf = None
        if pick.isdigit() and 1 <= int(pick) <= len(cats):
            cat = cats[int(pick) - 1]
            subs = list(cat["subs"].values())
            say(f"{cat['title']}:")
            for i, sb in enumerate(subs, 1):
                say(f"  {i}. {sb['title']}")
            p2 = inp("Pick a subtopic number: ").strip()
            if not (p2.isdigit() and 1 <= int(p2) <= len(subs)):
                continue
            sub = subs[int(p2) - 1]
            for i, q in enumerate(sub["questions"], 1):
                say(f"  {i}. {q['q']}")
            p3 = inp("Pick a question number: ").strip()
            if not (p3.isdigit() and 1 <= int(p3) <= len(sub["questions"])):
                continue
            qid = sub["questions"][int(p3) - 1]["id"]
            leaf = questions.leaves(T)[qid]
            text = None
        else:
            text = pick
            if msg := questions.left_out(text, T):
                say(msg)
                continue
            ranked = questions.match(text, T)
            if not ranked:
                say("I could not match that. Please pick from the topics.")
                continue
            leaf = ranked[0][1]
            say(f"I read this as: {leaf['cat_title']} > {leaf['sub_title']} > {leaf['q']}")
            if inp("Is that right? (y/n): ").strip().lower().startswith("n"):
                alts = [lf for _, lf in ranked[1:4]]
                if not alts:
                    say("Please pick from the topics instead.")
                    continue
                for i, lf in enumerate(alts, 1):
                    say(f"  {i}. {lf['q']}")
                p4 = inp("Pick one, or Enter to go back: ").strip()
                if not (p4.isdigit() and 1 <= int(p4) <= len(alts)):
                    continue
                leaf = alts[int(p4) - 1]
        event = None
        if leaf.get("ask") == "event":
            raw = inp(leaf.get("ask_text", "Date that matters (or leave blank): ")).strip()
            dd = parse_day(raw) if raw else None
            if dd:
                event = datetime(dd.year, dd.month, dd.day, 12, tzinfo=ZoneInfo(place.tz))
        r = questions.answer(chart, text, asked_at=asked_at, qid=leaf["id"], event=event)
        say()
        say(r["text"])
        if not inp("\nAnother question? (Enter for yes, q to quit): ").strip().lower() in ("", "y", "yes"):
            return
