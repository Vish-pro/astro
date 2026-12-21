"""Drives every screen of the Android app the way a phone user would, by pressing its buttons.

Needs Kivy and a display (CI runs it under xvfb-run). Engine work runs inline (app.sync).
"""
import os
import sys
from datetime import date
from pathlib import Path

import pytest

kivy = pytest.importorskip("kivy")
if not os.environ.get("DISPLAY"):
    pytest.skip("needs a display (run under xvfb-run)", allow_module_level=True)

os.environ.setdefault("KIVY_NO_ARGS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kivy.uix.button import Button  # noqa: E402
from kivy.uix.label import Label  # noqa: E402

import appcore  # noqa: E402
import main  # noqa: E402


def walk(w):
    yield w
    for c in w.children:
        yield from walk(c)


def texts(app):
    return [w.text for w in walk(app.page.col) if isinstance(w, Label) and not isinstance(w, Button)]


def title(app):
    return texts(app)[-1]  # children are listed newest first, so the page title comes last


def buttons(app):
    return [w for w in walk(app.page.col) if isinstance(w, Button) and w.__class__ is Button]


def press(app, label):
    hits = [b for b in buttons(app) if b.text == label or b.text.startswith(label)]
    assert hits, f"no button {label!r}; have {[b.text for b in buttons(app)]}"
    hits[0].dispatch("on_release")


def page_text(app):
    return "\n".join(texts(app))


@pytest.fixture(scope="module")
def app():
    a = main.AstroApp()
    a.sync = True
    a.root = a.build()
    return a


def fill_birth(app, dd="14", mm="03", yy="1992", hh="4", mi="20", ampm=None, town="aurangabad"):
    app.f_date.dd.text, app.f_date.mm.text, app.f_date.yy.text = dd, mm, yy
    app.f_time.hh.text, app.f_time.mi.text = hh, mi
    app.f_time.am.state = "down" if ampm == "AM" else "normal"
    app.f_time.pm.state = "down" if ampm == "PM" else "normal"
    app.f_place.text = town


def test_birth_screen_inputs(app):
    assert "Birth details" in title(app)
    fill_birth(app)
    assert app.f_date.echo.text == "Saturday, 14 March 1992"
    press(app, "Continue")
    assert "AM or PM" in app.birth_err.text  # 4:20 is never guessed
    assert "Birth details" in title(app)
    fill_birth(app, dd="31", mm="02")
    press(app, "Continue")
    assert "Feb 1992 has no day 31" in app.birth_err.text
    fill_birth(app, yy="92", ampm="PM")
    press(app, "Continue")
    assert "four digits" in app.birth_err.text
    fill_birth(app, hh="16", ampm="AM")
    press(app, "Continue")
    assert "can't be AM" in app.birth_err.text
    fill_birth(app, town="")
    app.f_time.pm.state = "down"
    press(app, "Continue")
    assert "town of birth" in app.birth_err.text
    # number boxes keep digits only and at most their length
    app.f_date.dd.text = "123"
    assert app.f_date.dd.text == "12"


def test_continue_with_typed_town(app):
    fill_birth(app)
    press(app, "Continue")
    assert "AM or PM" in app.birth_err.text
    app.f_time.pm.state = "down"
    assert app.birth_err.text == ""  # the old message goes once it is fixed
    assert app.f_time.echo.text == "Time of birth: 4:20 PM (16:20)"
    press(app, "Continue")  # town typed but never searched: looked up on Continue
    if app.person is None:  # several towns fit: tapping the Maharashtra one carries on
        assert "Tap the right one" in app.birth_err.text
        press(app, "Aurangabad, Maharashtra")
    p = app.person
    assert p.born == date(1992, 3, 14) and p.time_hm == "16:20" and p.place.tz == "Asia/Kolkata"
    assert "What would you like to know?" in title(app)
    assert "4:20 PM" in page_text(app)


def test_every_guided_question(app):
    n = 0
    press(app, "Ask a question")
    for ck, ct in appcore.categories():
        press(app, ct)
        assert title(app) == ct
        for sk, st in appcore.subtopics(ck):
            press(app, st)
            assert title(app) == st
            for q in appcore.question_list(ck, sk):
                press(app, q["q"])
                if q.get("ask") == "event":
                    assert title(app) == q["q"]
                    press(app, "Answer")  # no date: scans the next 18 months
                    assert title(app) == "Answer", page_text(app)
                    assert "Question:" in page_text(app)
                    assert app.back() and title(app) == q["q"]
                    boxes = [w for w in walk(app.page.col) if isinstance(w, main.DateBoxes)][0]
                    boxes.dd.text, boxes.mm.text, boxes.yy.text = "15", "03", "2027"
                    press(app, "Answer")
                    assert "15 Mar 2027" in page_text(app), page_text(app)
                    assert app.back()
                    # the date typed earlier is kept when the page comes back
                    boxes = [w for w in walk(app.page.col) if isinstance(w, main.DateBoxes)][0]
                    assert boxes.yy.text == "2027"
                    boxes.dd.text = "32"
                    press(app, "Answer")
                    assert "no day 32" in page_text(app)
                else:
                    assert title(app) == "Answer"
                    assert "Question:" in page_text(app) and "went wrong" not in page_text(app)
                assert app.back()
                assert title(app) == st
                n += 1
            assert app.back() and title(app) == ct
        assert app.back() and title(app) == "Pick a topic"
    assert n == len(questions_all())
    assert app.back() and "What would you like to know?" in title(app)


def questions_all():
    from jyotish import questions
    return questions.leaves()


def test_free_text_question(app):
    press(app, "Type your own question")
    app.f_q.text = "I applied for a job, will I get it?"
    press(app, "Find the question")
    assert title(app) == "Which one do you mean?"
    leaves, _ = appcore.match_text(app.f_q.text)
    press(app, leaves[0]["q"])
    if title(app) != "Answer":  # questions that take a date show the date page first
        press(app, "Answer")
    assert "Question: I applied for a job, will I get it?" in page_text(app)
    press(app, "Home")
    press(app, "Type your own question")
    app.f_q.text = ""
    press(app, "Find the question")
    assert "Please type a question" in page_text(app)
    press(app, "Home")


@pytest.mark.parametrize("label,expect", [("Today", "day overall"), ("Next 3 months", "Dasha"),
                                          ("Numerology", "Mulank")])
def test_forecast_pages(app, label, expect):
    press(app, label)
    assert expect in page_text(app) and "went wrong" not in page_text(app)
    press(app, "Copy text")
    press(app, "Home")


def test_year_pages(app):
    years = [b.text for b in buttons(app) if "likely situations" in b.text]
    assert len(years) == 2
    for y in years:
        press(app, y)
        assert "window by window" in page_text(app) and "went wrong" not in page_text(app)
        press(app, "Home")


def test_change_details_and_back_key(app):
    press(app, "Change birth details")
    assert app.f_date.dd.text == "14" and app.f_time.pm.state == "down" and app.f_time.hh.text == "4"
    assert app._on_key(None, 27) is False  # back on the first screen leaves the app
    app.f_time.am.state = "down"  # 4:20 AM this time
    press(app, "Continue")
    assert app.person.time_hm == "04:20"
    assert app._on_key(None, 27) is True and "Birth details" in title(app)
