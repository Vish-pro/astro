"""Drives every screen of the Android app the way a phone user would, by tapping its controls.

Needs Kivy and a display (CI runs it under xvfb-run). Engine work runs inline (app.sync).
Made-up birth details only.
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
os.environ["ASTRO_DATA"] = __import__("tempfile").mkdtemp(prefix="astro-test-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kivy.uix.behaviors import ButtonBehavior  # noqa: E402
from kivy.uix.label import Label  # noqa: E402

import appcore  # noqa: E402
import main  # noqa: E402
from ui.chart import ChartView  # noqa: E402


def walk(w):
    yield w
    for c in w.children:
        yield from walk(c)


def tappables(root):
    return [w for w in walk(root) if isinstance(w, ButtonBehavior) and hasattr(w, "text")]


def label_of(w):
    return getattr(w, "plain", None) or w.text


def press(app, label, root=None):
    ws = tappables(root or app.col)
    hits = [w for w in ws if label_of(w) == label] or [w for w in ws if label_of(w).startswith(label)]
    assert hits, f"no control {label!r}; have {[label_of(w) for w in ws]}"
    hits[0].dispatch("on_press")
    hits[0].dispatch("on_release")


def title(app):
    return app.bar_title.text


def page_text(app):
    return "\n".join(w.text for w in walk(app.col) if isinstance(w, Label) and not isinstance(w, ButtonBehavior))


def find(app, cls):
    return [w for w in walk(app.col) if isinstance(w, cls)]


@pytest.fixture(scope="module")
def app():
    a = main.AstroApp()
    a.sync = True
    a.root = a.build()
    return a


def fill_birth(app, dd="14", mm="03", yy="1992", hh="4", mi="20", ampm=None, town="aurangabad"):
    app.f_date.dd.text, app.f_date.mm.text, app.f_date.yy.text = dd, mm, yy
    app.f_time.hh.field.text, app.f_time.mi.field.text = hh, mi
    seg = app.f_time.seg
    if ampm and seg.value != ampm:
        seg.choose(ampm)
    if not ampm and seg.value:
        seg.choose(seg.value)  # tapping the chosen side again clears it
    app.f_place.text = town


def test_birth_screen_inputs(app):
    assert title(app) == "Astro"
    fill_birth(app)
    assert app.f_date.echo.text == "Saturday, 14 March 1992"
    press(app, "Continue")
    assert "AM or PM" in app.birth_err.text  # 4:20 is never guessed
    fill_birth(app, dd="31", mm="02")
    press(app, "Continue")
    assert "Feb 1992 has no day 31" in app.birth_err.text
    fill_birth(app, yy="92", ampm="PM")
    press(app, "Continue")
    assert "four digits" in app.birth_err.text
    fill_birth(app, hh="16", ampm="AM")
    press(app, "Continue")
    assert "can't be AM" in app.birth_err.text
    fill_birth(app, town="", ampm="PM")
    press(app, "Continue")
    assert "town of birth" in app.birth_err.text
    app.f_date.dd.text = "123"
    assert app.f_date.dd.text == "12"  # number boxes keep at most their length


def test_time_steppers(app):
    fill_birth(app, hh="12", mi="59", ampm="PM")
    app.f_time.hh.step(1)
    assert app.f_time.hh.field.text == "01"  # 12 wraps to 1
    app.f_time.mi.step(1)
    assert app.f_time.mi.field.text == "00"
    app.f_time.mi.step(-1)
    assert app.f_time.mi.field.text == "59"
    app.f_time.seg.choose("PM")  # tapping the chosen side again clears it
    assert app.f_time.seg.value == ""


def test_continue_with_typed_town(app):
    fill_birth(app)
    press(app, "Continue")
    assert "AM or PM" in app.birth_err.text
    app.f_time.seg.choose("PM")
    assert app.birth_err.text == ""  # the old message goes once it is fixed
    assert app.f_time.echo.text == "Time of birth: 4:20 PM (16:20)"
    press(app, "Continue")  # town typed but never searched: looked up on Continue
    if app.person is None:  # several towns fit: tapping the Maharashtra one carries on
        assert "Tap the right one" in app.birth_err.text
        press(app, "Aurangabad, Maharashtra")
    p = app.person
    assert p.born == date(1992, 3, 14) and p.time_hm == "16:20" and p.place.tz == "Asia/Kolkata"
    assert title(app) == "Today"
    t = page_text(app)
    assert " day" in t and "Life areas today" in t and "went wrong" not in t
    assert app.bar_btn.icon == "menu"


def test_side_menu_reaches_every_screen(app):
    labels = [label for g, items in app.menu_items() if g != "People" for label, _, fn in items if fn is not None]
    for label in labels:
        app.open_drawer()
        assert app.drawer_open
        press(app, label, root=app.menu)
        assert not app.drawer_open
        t = page_text(app)
        assert "went wrong" not in t, (label, t[:500])
        assert app.bar_btn.icon == "menu", label  # side-menu pages show the menu button
        if label != "Home":
            assert app._on_key(None, 27) is True and title(app) == "Today"  # back goes home
    assert app._on_key(None, 27) is True  # first back on home only shows a hint
    assert app._on_key(None, 27) is False  # a second press within two seconds leaves the app


def test_every_guided_question(app):
    from jyotish import questions
    n = 0
    app.open_root(app.show_topics)
    for ck, ct in appcore.categories():
        press(app, ct)
        assert title(app) == ct and app.bar_btn.icon == "back"
        for sk, st in appcore.subtopics(ck):
            press(app, st)
            assert title(app) == st
            for q in appcore.question_list(ck, sk):
                press(app, q["q"])
                if q.get("ask") == "event":
                    assert title(app) == "One more detail"
                    press(app, "Answer")  # no date: scans the next 18 months
                    assert title(app) == "Answer", page_text(app)
                    assert "Likely window" in page_text(app)
                    assert app.back() and title(app) == "One more detail"
                    boxes = find(app, main.DateBoxes)[0]
                    boxes.dd.text, boxes.mm.text, boxes.yy.text = "15", "03", "2027"
                    press(app, "Answer")
                    assert "15 Mar 2027" in page_text(app), page_text(app)
                    assert app.back()
                    boxes = find(app, main.DateBoxes)[0]
                    assert boxes.yy.text == "2027"  # the date typed earlier is kept
                    boxes.dd.text = "32"
                    press(app, "Answer")
                    assert "no day 32" in page_text(app)
                else:
                    assert title(app) == "Answer"
                    t = page_text(app)
                    assert q["q"] in t and "Why the engine says this" in t and "went wrong" not in t
                assert app.back()
                assert title(app) == st
                n += 1
            assert app.back() and title(app) == ct
        assert app.back() and title(app) == "Ask a question"
    assert n == len(questions.leaves())
    assert app.recent  # answers are listed under Recent answers


def test_free_text_and_recent(app):
    app.open_root(app.show_free_text)
    app.f_q.text = "I applied for a job, will I get it?"
    press(app, "Find the question")
    assert title(app) == "Which one do you mean?"
    leaves, _ = appcore.match_text(app.f_q.text)
    press(app, leaves[0]["q"])
    if title(app) != "Answer":
        press(app, "Answer")
    assert "I applied for a job, will I get it?" in page_text(app)
    press(app, "Copy answer")
    app.open_root(app.show_free_text)
    app.f_q.text = ""
    press(app, "Find the question")
    assert "Please type a question" in page_text(app)
    app.open_root(app.show_recent)
    press(app, "I applied for a job")
    assert title(app) == "Answer" and "Likely window" in page_text(app)


def test_year_cards(app):
    app.open_root(lambda: app.show_year(2027))
    t = page_text(app)
    assert "card 1 of" in t and "What you can expect" in t and "Your life in this stretch" in t
    for area in ("Career", "Money from job", "Money from business", "Health", "Family", "Relationships",
                 "Property"):
        assert area in t
    big = t.count("days · card")
    press(app, "Every change")
    t2 = page_text(app)
    assert t2.count("days · card") > big
    press(app, "Big moves")
    assert page_text(app).count("days · card") == big
    app.open_root(app.show_months)
    assert "card 1 of" in page_text(app)


def test_charts_every_varga_both_styles(app):
    app.open_root(app.show_charts)
    for code, _ in appcore.vargas_list():
        for style in ("North", "South"):
            press(app, code)
            seg = find(app, main.Segmented)[0]
            if seg.value != style:
                seg.knobs[style].dispatch("on_release")
            cv = find(app, ChartView)[0]
            cv.width = 360  # lay out as on a phone
            cv.redraw()
            assert cv.data["code"] == code and cv.style == style.lower()
            labels = " ".join(w.text for w in walk(cv) if isinstance(w, Label))
            assert labels.count("Asc") == 1  # rising sign marked once
            for sh in ("Su", "Mo", "Ma", "Me", "Ju", "Ve", "Sa", "Ra", "Ke"):
                assert sh in labels, (code, style, sh)


def test_change_details_and_back_key(app):
    app.change_birth()
    assert app.f_date.dd.text == "14" and app.f_time.seg.value == "PM" and app.f_time.hh.field.text == "4"
    assert app._on_key(None, 27) is False  # back on the first screen leaves the app
    app.f_time.seg.choose("AM")  # 4:20 AM this time
    press(app, "Continue")
    assert app.person.time_hm == "04:20"
    # old timeline cards are not reused for new details: only the new home page is kept
    assert all(k[:2] == ("page", "home") for k in app.cache), list(app.cache)


def test_people_switch_keeps_the_page(app):
    from jyotish import places as pl
    import profiles
    app.store.clear()
    hit = pl.PlaceHit("Udupi", 13.34, 74.75, "Asia/Kolkata", "IN", "19", 0)
    a = app.store.add(profiles.from_person("Test A", date(1992, 3, 14), "16:20", hit))
    b = app.store.add(profiles.from_person("Test B", date(1985, 7, 1), "06:10", hit))
    app.switch_person(a)
    app.open_root(app.show_dasha)
    assert title(app) == "Dasha periods"
    before = page_text(app)
    app.open_people()
    assert app.people_sheet is not None
    app.switch_person(b)
    assert app.people_sheet is None and title(app) == "Dasha periods"
    assert app.person.born == date(1985, 7, 1) and page_text(app) != before
    assert [p.name for p in app.store.items][:2] == ["Test B", "Test A"]
    app.edit_person(a)
    assert app.f_name.text == "Test A" and app.editing == a.key
    app.f_name.text = "Test A2"
    app.submit_birth()
    names = [p.name for p in app.store.items]
    assert "Test A2" in names and "Test A" not in names and "Test B" in names


def test_new_report_pages_render(app):
    for fn, words in ((app.show_lagna_report, "Personality"), (app.show_doshas, "Manglik"),
                      (app.show_yogas, "Formed by")):
        app.open_root(fn)
        t = page_text(app)
        assert words in t and "went wrong" not in t, t[:400]
    app.open_root(app.show_dasha)
    tiles = [w for w in app.col.children[::-1] if type(w).__name__ == "Tile"]
    tiles[0].action()
    assert "Life areas in this period" in page_text(app)
    sub = [w for w in app.col.children[::-1] if type(w).__name__ == "Tile"][0]
    sub.action()
    assert "Life areas in this period" in page_text(app) and " › " in title(app)
    for code in ("D1", "D9", "D10"):
        app.show_charts(code)
        t = page_text(app)
        assert "what it's used for" in t, code


def test_personality_under_the_lagna_chart_matches_the_engine(app):
    from jyotish import personality
    app.open_root(app.show_charts)
    press(app, "D1")
    t = page_text(app)
    assert "Your personality from this chart" in t and "went wrong" not in t
    r = personality.for_chart(app.person.chart, app.person.born)
    for k, lines in r["angles"].items():
        for ln in lines:
            assert ("• " + ln["text"]) in t, (k, ln["text"])
    press(app, "D9")
    assert "Your personality from this chart" not in page_text(app)  # only under the lagna chart


def test_quick_personality_stands_alone(app):
    from jyotish import personality
    app.open_root(app.show_quick_personality)
    assert title(app) == "Quick personality" and app.bar_btn.icon == "menu"
    app.qp.update(born=None, moon=None, lagna=None, result=None)
    app.show_quick_personality()
    app.q_date.dd.text, app.q_date.mm.text, app.q_date.yy.text = "18", "03", "1990"
    press(app, "Show my traits")
    assert "Moon sign" in app.q_err.text  # nothing is guessed
    press(app, "Mithuna (Gemini)", root=app.q_pick["moon"])
    press(app, "Show my traits")
    t = page_text(app)
    assert "Mulank 9 (Mars) · Moon in Gemini" in t and "Add your rising sign" in t
    for ln in personality.quick(date(1990, 3, 18), "Gemini")["angles"]["mind"]:
        assert ("• " + ln["text"]) in t
    tiles = tappables(app.col)
    press(app, "Tula (Libra)", root=app.q_pick["lagna"])
    press(app, "Show my traits")
    t = page_text(app)
    assert "Libra rising" in t and "Add your rising sign" not in t
    want = personality.build(9, "Gemini", "Libra")
    assert ("• " + want["angles"]["core"][0]["text"]) in t
    press(app, "Don't know", root=app.q_pick["lagna"])
    press(app, "Show my traits")
    assert "Libra rising" not in page_text(app)
    assert tiles


def test_quick_personality_from_the_first_screen_needs_no_chart(app):
    app.stack = [app.show_birth]
    app.show_birth()
    press(app, "Quick personality")
    assert title(app) == "Quick personality" and app.bar_btn.icon == "back"
    assert app._on_key(None, 27) is True and title(app) == "Astro"


def test_pages_worked_out_ahead_open_without_the_engine(app, monkeypatch):
    """What start-up works out ahead sits under the keys the pages look up, so they open at once."""
    if app.person is None:
        fill_birth(app, ampm="PM", town="Udupi")
        press(app, "Continue")
    pr = app.person
    app.cache = cache = {}
    app._fill_cache(pr, cache, main.pagecache.signature(pr))
    assert len(cache) == len(app.page_jobs(pr))
    assert any(Path(os.environ["ASTRO_DATA"], "pagecache").glob("*.pickle"))

    def boom(*a, **k):
        raise AssertionError("worked out again")
    for name in ("home_view", "day_view", "dasha_view", "transit_cards", "lagna_report_view", "doshas_view",
                 "yogas_view", "panchang_view", "numerology_view", "personality_view"):
        monkeypatch.setattr(appcore, name, boom)
    year = main.datetime.now(pr.tz).year
    for show in (app.show_home, app.show_today, app.show_dasha, app.show_months, app.show_lagna_report,
                 app.show_doshas, app.show_yogas, app.show_panchang, app.show_numerology,
                 lambda: app.show_year(year), lambda: app.show_year(year + 1), lambda: app.show_year(year + 2)
                 if main.datetime.now(pr.tz).month >= 11 else app.show_home):
        app.busy = False
        show()
        assert "worked out again" not in page_text(app) and "went wrong" not in page_text(app)
    # a fresh start reads them back from the phone
    app.start_cache()
    assert len(app.cache) == len(cache)


def test_body_tendencies_on_both_pages(app):
    from jyotish import body
    app.qp.update(born=None, moon=None, lagna=None, moon_nak=None, result=None)
    app.open_root(app.show_quick_personality)
    assert "Pick the Moon sign first." in page_text(app)
    app.q_date.dd.text, app.q_date.mm.text, app.q_date.yy.text = "18", "03", "1990"
    press(app, "Mithuna (Gemini)", root=app.q_pick["moon"])
    names = [label_of(w) for w in tappables(app.q_pick["moon_nak"])]
    assert set(names) == {"Mrigashira", "Ardra", "Punarvasu", "Don't know"}
    press(app, "Show my traits")
    assert "Body tendencies" not in page_text(app) and "Pick the Moon's nakshatra too" in page_text(app)
    press(app, "Ardra", root=app.q_pick["moon_nak"])
    press(app, "Show my traits")
    t = page_text(app)
    assert "Body tendencies" in t
    for ln in body.read("Ardra")["lines"]:
        assert ("• " + ln["text"]) in t
    press(app, "Karka (Cancer)", root=app.q_pick["moon"])  # a new Moon sign clears the old nakshatra
    assert app.qp["moon_nak"] is None
    assert {label_of(w) for w in tappables(app.q_pick["moon_nak"])} == {"Punarvasu", "Pushya", "Ashlesha", "Don't know"}
    app.open_root(app.show_charts)
    press(app, "D1")
    t = page_text(app)
    for ln in body.for_chart(app.person.chart)["lines"]:
        assert ("• " + ln["text"]) in t
