"""The shared readings agree with the question answers and with each other."""
from datetime import date, datetime, timedelta

import pytest

import appcore
from jyotish import forecast, questions, report

BIRTHS = [(date(1992, 3, 14), "16:20", "Udupi"), (date(1975, 6, 9), "08:30", "Mangaluru"),
          (date(2001, 11, 30), "23:05", "Mysuru")]


@pytest.fixture(scope="module", params=BIRTHS, ids=lambda b: str(b[0]))
def person(request):
    d, t, town = request.param
    return appcore.make_person(d, t, appcore.find_places(town)[0][0], "Test")


def test_period_verdicts_match_question_answers(person):
    """Same area, same dates: the dasha page and the question's period check never disagree."""
    c = person.chart
    for k in range(0, 365 * 6, 91):
        when = datetime(2024, 1, 1, tzinfo=person.tz) + timedelta(days=k)
        lords = [p.lord for p in forecast.dasha_chain(c, when, 3)]
        pr = report.period_reading(c, lords)
        for a in pr["areas"]:
            q_score, _text, _chain = questions.dasha_check(c, report.area_topics()[a["key"]], when)
            assert a["score"] == pytest.approx(max(-1.5, min(1.5, q_score))) or \
                (a["score"] > 0) == (q_score > 0), (when, a["key"], a["score"], q_score)


def test_lagna_verdicts_match_question_promise(person):
    rep = report.lagna_report(person.chart)
    by_title = {v["title"]: v for v in rep["verdicts"]}
    s, text = questions.promise(person.chart, report.area_topics()["career"])
    assert by_title["Career"]["text"] == text
    assert by_title["Career"]["band"] == report.verdict(s)[1]


def test_house_and_sign_are_stated_once_and_agree(person):
    c = person.chart
    for p in c.bodies:
        f = report.facts(c, p)
        assert f["house"] == c.house_of(p)
        line = report.facts_line(f)
        assert f"your {report._o(f['house'])} house in {f['sign']}" in line


def test_doshas_and_yogas_have_reasons(person):
    ds = report.doshas(person.chart, datetime(2026, 12, 22, tzinfo=person.tz))
    assert [d["name"] for d in ds][:2] == ["Manglik (Kuja dosha)", "Kaal Sarp"]
    for d in ds:
        assert d["why"] and d["status"]
    for y in report.yoga_report(person.chart, datetime(2026, 12, 22, tzinfo=person.tz)):
        assert y["formed_by"] and y["strength"] and y["strengthen"]
        assert "after death" not in (y["effect"] or "")


def test_every_chart_says_what_it_is_for(person):
    for code, _ in appcore.vargas_list():
        if code == "D1":
            continue
        v = report.varga_reading(person.chart, code)
        assert v["use"] and v["lines"], code


@pytest.mark.parametrize("born,hm", [(date(2001, 11, 23), "22:45"), (date(1985, 8, 2), "07:10"),
                                     (date(1992, 3, 14), "16:20")])
def test_yogas_are_not_listed_twice_and_teaching_is_wired(born, hm):
    p = appcore.make_person(born, hm, appcore.find_places("Udupi")[0][0], "Test")
    ys = report.yoga_report(p.chart, datetime(2026, 12, 22, tzinfo=p.tz))
    names = [y["name"] for y in ys]
    # one entry per yoga: the teaching's reading replaces the classical one and keeps its source
    assert not (any(n.startswith("Guru Chandal") for n in names) and "Guru-Chandala" in names)
    for y in ys:
        if y["name"].startswith("Vipareeta"):
            assert y["planets"] and y["activation"] and "lagna lord" in " ".join(y["notes"])
            assert not any(n.startswith("Viparita Raja") and ys[names.index(n)]["planets"] == y["planets"]
                           for n in names)
        if y["name"].startswith("Neecha-bhanga ("):
            pl = y["planets"][0]
            assert not any(o["name"] == "Neecha Bhanga" and o["planets"][:1] == [pl] for o in ys)
        if y["name"].startswith("Guru Chandal"):
            assert y["strengthen"][0].startswith("Remedies as taught")
        if "V22" in y["source"] and not any("does not count" in n for n in y["notes"]):
            assert y["strengthen"][0].startswith("As taught")
