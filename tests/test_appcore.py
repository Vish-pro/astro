"""Tests for the Android app's glue layer (runs on a desktop, no Kivy needed)."""
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import appcore  # noqa: E402


@pytest.fixture(scope="module")
def person():
    hits, msg = appcore.find_places("Mangaluru")
    assert msg is None and hits
    return appcore.make_person("01-01-2000", "6:30 AM", hits[0], "Test Name")


def test_places_found_and_missing():
    hits, msg = appcore.find_places("Mangalore")
    assert hits and hits[0].tz == "Asia/Kolkata"
    hits, msg = appcore.find_places("Qzxqzx")
    assert not hits and msg
    assert appcore.find_places("a") == ([], "Type at least two letters of the town.")


def test_bad_inputs(person):
    with pytest.raises(ValueError):
        appcore.make_person("31-02-2000", "6:30", person.place)
    with pytest.raises(ValueError):
        appcore.make_person("01-01-2000", "25:99", person.place)
    with pytest.raises(ValueError):
        appcore.make_person("01-01-2000", "6:30", None)


def test_menu_tree_complete():
    cats = appcore.categories()
    assert len(cats) >= 10
    n = 0
    for ck, _ in cats:
        for sk, _ in appcore.subtopics(ck):
            qs = appcore.question_list(ck, sk)
            assert qs and all("id" in q and "q" in q for q in qs)
            n += len(qs)
    assert n >= 100


def test_ask_and_event(person):
    ck, _ = appcore.categories()[0]
    sk, _ = appcore.subtopics(ck)[0]
    q = appcore.question_list(ck, sk)[0]
    now = datetime(2026, 12, 19, 10, tzinfo=ZoneInfo("Asia/Kolkata"))
    txt = appcore.ask(person, q["id"], now=now)
    assert "Question:" in txt and "not a certainty" in txt
    txt2 = appcore.ask(person, q["id"], "15-03-2027", now=now)
    assert "15 Mar 2027" in txt2
    with pytest.raises(ValueError):
        appcore.ask(person, q["id"], "someday")


def test_free_text_match():
    leaves, msg = appcore.match_text("I applied for a job, will I get it?")
    assert leaves and msg is None
    assert appcore.match_text("")[0] == []


def test_forecasts(person):
    assert "day overall" in appcore.today(person, date(2026, 12, 20))
    assert appcore.next_months(person, 1, date(2026, 12, 20))
    assert "2027" in appcore.year_situations(person, 2027)
    assert "Mulank" in appcore.numerology_text(person)
