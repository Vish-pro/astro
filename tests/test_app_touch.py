"""Real taps: touches go through the window to whatever is on screen, as on a phone.

This catches what pressing controls directly cannot: a layer that sits on top and swallows taps,
or a text box that never takes focus (so the phone keyboard never opens). Made-up details only.
"""
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("kivy")
if not os.environ.get("DISPLAY"):
    pytest.skip("needs a display (run under xvfb-run)", allow_module_level=True)

os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ["ASTRO_DATA"] = __import__("tempfile").mkdtemp(prefix="astro-test-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kivy.app import App
from kivy.base import EventLoop  # noqa: E402
from kivy.core.window import Window  # noqa: E402
from kivy.tests.common import UnitTestTouch  # noqa: E402

import main  # noqa: E402


def settle(n=12):
    for _ in range(n):
        EventLoop.idle()


def tap(w):
    settle(3)
    app = App.get_running_app()
    for _ in range(200):  # a person's next tap comes after the page has opened
        if not app.taps_blocked():
            break
        settle(1)
    x, y = w.to_window(*w.center)
    assert 0 <= x <= Window.width and 0 <= y <= Window.height, f"{w} is off screen at {(x, y)}"
    t = UnitTestTouch(x, y)
    t.touch_down()
    t.touch_up()
    settle()


@pytest.fixture(scope="module")
def app():
    EventLoop.ensure_window()
    Window.size = (412, 915)
    a = main.AstroApp()
    a.sync = True
    a.root = a.build()
    Window.add_widget(a.root)
    settle(30)
    yield a
    Window.remove_widget(a.root)


def focused_after_tap(app, field):
    app.scroll.scroll_to(field, animate=False)
    settle()
    for f in (app.f_name, app.f_date.dd, app.f_date.mm, app.f_date.yy, app.f_time.hh.field, app.f_time.mi.field,
              app.f_place):
        f.input.focus = False
    tap(field.input)
    return field.input.focus


def test_every_box_takes_focus_when_tapped(app):
    boxes = {"name": app.f_name, "day": app.f_date.dd, "month": app.f_date.mm, "year": app.f_date.yy,
             "hour": app.f_time.hh.field, "minute": app.f_time.mi.field, "town": app.f_place}
    for name, f in boxes.items():
        assert focused_after_tap(app, f), f"tapping the {name} box did not focus it (no keyboard on a phone)"


def test_hints_fit_their_boxes(app):
    from kivy.core.text import Label as CoreLabel
    for width in (412, 360, 320):  # phone widths down to small ones
        Window.size = (width, 915)
        settle(20)
        for f in (app.f_date.dd, app.f_date.mm, app.f_date.yy, app.f_time.hh.field, app.f_time.mi.field):
            ti = f.input
            lab = CoreLabel(text=ti.hint_text, font_size=ti.font_size)
            lab.refresh()
            room = ti.width - ti.padding[0] - ti.padding[2]
            assert lab.texture.width <= room, f"hint {ti.hint_text!r} cut off at width {width}"
    Window.size = (412, 915)
    settle(20)


def test_taps_on_switch_steppers_and_continue(app):
    app.f_date.dd.text, app.f_date.mm.text, app.f_date.yy.text = "14", "03", "1992"
    app.f_time.hh.field.text, app.f_time.mi.field.text = "4", "20"
    app.f_place.text = "Udupi"
    app.scroll.scroll_to(app.f_time, animate=False)
    tap(app.f_time.seg.knobs["PM"])
    assert app.f_time.seg.value == "PM"
    up = [w for w in app.f_time.hh.walk() if getattr(w, "icon", "") == "chev-up"][0]
    tap(up)
    assert app.f_time.hh.field.text == "05"
    down = [w for w in app.f_time.hh.walk() if getattr(w, "icon", "") == "chev-down"][0]
    tap(down)
    assert app.f_time.hh.field.text == "04"
    cont = [w for w in app.col.walk() if getattr(w, "plain", "") == "Continue"][0]
    app.scroll.scroll_to(cont, animate=False)
    tap(cont)
    assert app.person is not None and app.person.time_hm == "16:20"
    assert app.bar_title.text == "Today"


def test_menu_opens_closes_and_navigates_by_tap(app):
    tap(app.bar_btn)
    assert app.drawer_open
    settle(30)  # let the slide-in finish
    x = app.panel.right + (Window.width - app.panel.right) / 2
    t = UnitTestTouch(x, Window.height / 2)
    t.touch_down()
    t.touch_up()
    settle(30)
    assert not app.drawer_open  # tapping the dimmed area closes it
    tap(app.bar_btn)
    settle(30)
    tile = [w for w in app.menu.walk() if getattr(w, "text", "") == "Ask a question"][0]
    tap(tile)
    assert app.bar_title.text == "Ask a question"
    settle(30)
    first = [w for w in app.col.walk() if getattr(w, "text", "") == "Job and career"][0]
    tap(first)
    assert app.bar_title.text == "Job and career"
    tap(app.bar_btn)  # back arrow
    assert app.bar_title.text == "Ask a question"


def test_double_tap_opens_one_page_only(app):
    app.home()
    settle()
    while app.taps_blocked():
        settle(1)
    app.open_root(app.show_topics)
    settle()
    while app.taps_blocked():
        settle(1)
    depth = len(app.stack)
    tile = next(w for w in app.col.children[::-1] if type(w).__name__ == "Tile")
    x, y = tile.to_window(*tile.center)
    for _ in range(3):  # three quick taps on the same spot
        t = UnitTestTouch(x, y)
        t.touch_down()
        t.touch_up()
        settle(1)
    settle(5)
    assert len(app.stack) == depth + 1, "one tap opened one page; the quick repeats were ignored"
