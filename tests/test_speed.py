"""The shortcuts that make the app fast give the same answers as working everything out live.

Made-up birth details only.
"""
import json
import pickle
import time
from datetime import date, datetime

import pytest

import appcore
import pagecache
from jyotish import ephem_table, places, report, rulefile, transits

BIRTHS = [(date(1992, 3, 14), "16:20", "Udupi"), (date(1948, 1, 5), "05:10", "Pune"),
          (date(2001, 11, 30), "23:05", "Mysuru")]


def _views(p):
    now = datetime(2026, 12, 30, 12, tzinfo=p.tz)
    appcore._TL_CACHE.clear()
    out = {"home": appcore.home_view(p, now), "y27": appcore.transit_cards(p, date(2027, 1, 1), date(2028, 1, 1)),
           "y28": appcore.year_view(p, 2028), "doshas": report.doshas(p.chart, now),
           "yogas": report.yoga_report(p.chart, now)}
    return json.loads(json.dumps(out, default=str))


@pytest.mark.parametrize("born,hm,town", BIRTHS)
def test_shipped_sky_events_give_the_same_pages(born, hm, town, monkeypatch):
    assert ephem_table._table() is not None, "data/sky_events.json.gz is missing"
    p = appcore.make_person(born, hm, appcore.find_places(town)[0][0], "Test")
    fast = _views(p)
    monkeypatch.setattr(ephem_table, "_table", lambda: None)
    assert _views(p) == fast


def test_sky_events_match_a_live_search_in_any_year():
    for y in (1905, 1987, 2026, 2033, 2099):
        jd0 = 2415020.5 + (y - 1900) * 365.25 + 40.3
        table = [(e.planet, e.kind, round(e.jd, 3)) for e in ephem_table.events(jd0, jd0 + 200, [
            p for p in ephem_table._table()["per"]])]
        orig = ephem_table._table
        try:
            ephem_table._table = lambda: None
            live = [(e.planet, e.kind, round(e.jd, 3)) for e in transits.scan(jd0, jd0 + 200)]
        finally:
            ephem_table._table = orig
        # a live search started mid-way may miss nothing and find nothing extra
        assert [x[:2] for x in live] == [x[:2] for x in table], y
        assert all(abs(a[2] - b[2]) < 0.01 for a, b in zip(live, table)), y


def test_sky_event_lookups_are_fast():
    p = appcore.make_person(date(1992, 3, 14), "16:20", appcore.find_places("Udupi")[0][0], "Test")
    t = time.perf_counter()
    appcore.transit_cards(p, date(2031, 1, 1), date(2032, 1, 1), False)
    report.doshas(p.chart, datetime(2026, 12, 30, tzinfo=p.tz))
    assert time.perf_counter() - t < 1.0  # several seconds before the table


def test_parsed_rule_copy_is_used_only_while_it_matches(tmp_path):
    src = tmp_path / "x.yaml"
    src.write_text("a: 1\n3: [x, y]\n")
    rulefile.compile_to_json(src)
    rulefile.load.cache_clear()
    assert rulefile.load(src) == {"a": 1, 3: ["x", "y"]}
    jp = tmp_path / "_parsed" / "x.pickle"
    doc = pickle.loads(jp.read_bytes())
    doc["data"] = {"a": "stale"}
    jp.write_bytes(pickle.dumps(doc))
    rulefile.load.cache_clear()
    assert rulefile.load(src) == {"a": "stale"}  # same source: the copy is trusted
    src.write_text("a: 2\n")
    rulefile.load.cache_clear()
    assert rulefile.load(src) == {"a": 2}  # source changed: the copy is ignored
    rulefile.load.cache_clear()


def test_town_lookup_from_the_database():
    hit, _ = places.resolve("Udupi")
    assert hit.country == "IN" and hit.tz == "Asia/Kolkata"
    assert places.resolve("Puttur, Karnataka")[0].admin1 == "19"
    assert "udupi" in places.suggest("Udupy")
    t = time.perf_counter()
    for town in ("Mangaluru", "Pune", "London", "Dubai", "Mysuru"):
        assert places.find(town)
    assert time.perf_counter() - t < 0.2


def test_saved_pages_keep_for_their_day_and_version(tmp_path):
    p = appcore.make_person(date(1992, 3, 14), "16:20", appcore.find_places("Udupi")[0][0], "Test")
    sig = pagecache.signature(p)
    d1, d2 = date(2026, 12, 30), date(2026, 12, 31)
    cache = {("page", "home", d1): {"x": 1}, ("year", 2027, True): [{"start": d1}], ("bad",): lambda: 0,
             ("personality", date(1992, 3, 14)): {"y": 2}}
    pagecache.save(str(tmp_path), sig, "9.9", cache, today=d1)
    keeps = {("year", 2027, True): [{"start": d1}], ("personality", date(1992, 3, 14)): {"y": 2}}
    assert pagecache.load(str(tmp_path), sig, "9.9", today=d1) == {("page", "home", d1): {"x": 1}, **keeps}
    assert pagecache.load(str(tmp_path), sig, "9.9", today=d2) == keeps
    assert pagecache.load(str(tmp_path), sig, "10.0", today=d1) == {}
    assert pagecache.load(str(tmp_path), "other", "9.9", today=d1) == {}
