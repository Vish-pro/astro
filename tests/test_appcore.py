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


def test_date_boxes_parsing():
    assert appcore.build_date("14", "03", "1992") == date(1992, 3, 14)
    assert appcore.build_date("1", "3", "1992") == date(1992, 3, 1)
    for args, msg in [(("", "03", "1992"), "fill in"), (("31", "02", "1992"), "no day 31"),
                      (("14", "13", "1992"), "1 to 12"), (("14", "03", "92"), "four digits"),
                      (("14", "03", "1700"), "check the year")]:
        with pytest.raises(ValueError, match=msg):
            appcore.build_date(*args)


def test_time_needs_am_or_pm():
    assert appcore.build_time("4", "20", "PM") == "16:20"
    assert appcore.build_time("4", "20", "AM") == "04:20"
    assert appcore.build_time("12", "10", "AM") == "00:10"
    assert appcore.build_time("12", "10", "PM") == "12:10"
    assert appcore.build_time("16", "20", None) == "16:20"
    assert appcore.build_time("16", "20", "PM") == "16:20"
    assert appcore.build_time("0", "30", None) == "00:30"
    assert appcore.build_time("6", "", "AM") == "06:00"
    with pytest.raises(ValueError, match="AM or PM"):
        appcore.build_time("4", "20", None)  # never guessed as morning
    with pytest.raises(ValueError, match="can't be AM"):
        appcore.build_time("16", "20", "AM")
    for hh, mi in [("24", "00"), ("5", "60"), ("", "10")]:
        with pytest.raises(ValueError):
            appcore.build_time(hh, mi, "PM")
    assert appcore.show_time("16:20") == "4:20 PM" and appcore.show_time("00:10") == "12:10 AM"


def test_typed_text_forms():
    for t in ("14031992", "14-03-1992", "14/03/1992", "14.03.1992"):
        assert appcore.parse_date_text(t) == date(1992, 3, 14)
    assert appcore.parse_date_text("31021992") is None
    assert appcore.parse_time_text("4:20 pm") == "16:20"
    assert appcore.parse_time_text("4:20 p.m.") == "16:20"
    assert appcore.parse_time_text("16:20") == "16:20"
    assert appcore.parse_time_text("4:20") is None


def test_person_summary_shows_pm():
    hits, _ = appcore.find_places("Aurangabad")
    p = appcore.make_person(date(1992, 3, 14), appcore.build_time("4", "20", "PM"), hits[0])
    assert "Sat 14 Mar 1992, 4:20 PM" in p.summary()
