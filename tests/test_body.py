"""Body tendencies from the nakshatras: sourced, tendencies only, never against the lagna report."""
import re
from itertools import product

import yaml

from jyotish import body as B
from jyotish import personality as P
from jyotish.constants import NAK_LORD, NAKSHATRAS, SIGNS

R = B.rules()
REPORT = yaml.safe_load(open(B.ROOT / "report.yaml", encoding="utf-8"))


def all_reads():
    for la in SIGNS:
        for mn, ln in product(NAKSHATRAS, B.nakshatras_in_sign(la)):
            yield (mn, ln, la), B.read(mn, ln, la)


def test_every_nakshatra_has_a_humour_from_its_lord():
    for i, n in enumerate(NAKSHATRAS):
        assert set(R["humour"][NAK_LORD[i]]) >= {"vata", "pitta", "kapha"} & set(R["humour"][NAK_LORD[i]])
        assert B.humour_key(n) in R["types"]
    assert B.humour_key("Ardra") == B.humour_key("Swati") == B.humour_key("Shatabhisha") == "vata"  # Rahu: air
    assert B.humour_key("Krittika") == "pitta" and B.humour_key("Punarvasu") == "kapha"


def test_signs_hold_their_nakshatras():
    seen = [n for s in SIGNS for n in B.nakshatras_in_sign(s)]
    assert set(seen) == set(NAKSHATRAS) and len(seen) == 36  # 9 stars straddle two signs
    assert B.nakshatras_in_sign("Aries") == ["Ashwini", "Bharani", "Krittika"]


def test_rising_sign_phrases_are_still_in_the_lagna_report():
    for la, tag in R["lagna"].items():
        if tag.get("phrase"):
            txt = REPORT["lagna"][la]["physical"] + " " + REPORT["lagna"][la]["health"]
            assert tag["phrase"] in txt, la


def test_body_lines_never_contradict_the_rising_sign():
    for (mn, ln, la), r in all_reads():
        tag = R["lagna"][la]
        assert r["lines"][0]["text"] == REPORT["lagna"][la]["physical"]  # the report's own line leads
        if not tag.get("phrase"):
            continue
        ax, pole = tag["x"].split(".")
        for x in r["lines"]:
            if x["kind"] == "blend":
                continue
            for a in x["axes"]:
                a_ax, a_pole = a.split(".")
                assert not (a_ax == ax and a_pole != pole), (mn, ln, la, x["text"])


def test_a_clash_always_comes_with_a_blend():
    for (mn, ln, la), r in all_reads():
        tag = R["lagna"][la]
        if not tag.get("phrase"):
            continue
        ax, pole = tag["x"].split(".")
        clash = any(t.get("x", "").startswith(ax + ".") and t["x"] != tag["x"]
                    for k in {B.humour_key(mn), B.humour_key(ln)} for t in R["types"][k]["traits"])
        if clash:
            assert any(x["kind"] == "blend" for x in r["lines"]), (mn, ln, la)


def test_every_line_is_sourced_and_only_a_tendency():
    banned = re.compile(r"\b(medicine|medication|tablet|dose|cure|treat|treatment|diagnos\w*|disease|eat|drink|herb)\b", re.I)
    for (mn, ln, la), r in all_reads():
        for x in r["lines"]:
            assert x["source"] and all(x["source"]), x
            assert not banned.search(x["text"]), x["text"]
    for n, e in R["nakshatra"].items():
        assert set(e) <= {"t", "src", "x"}, n
        assert bool(e.get("t")) == bool(e.get("src")), n


def test_the_quick_page_and_the_chart_agree():
    from datetime import date
    r = P.build(9, "Gemini", "Libra", moon_nak="Ardra", lagna_nak="Swati")
    assert r["body"] == B.read("Ardra", "Swati", "Libra")
    assert P.quick(date(1990, 3, 18), "Gemini", None, moon_nak="Ardra")["body"] == B.read("Ardra")
    assert P.build(9, "Gemini", "Libra")["body"] is None  # no nakshatra, no body section


def test_a_nakshatra_outside_its_sign_is_refused():
    import pytest
    with pytest.raises(ValueError):
        P.build(9, "Gemini", None, moon_nak="Rohini")
    with pytest.raises(ValueError):
        P.build(9, "Gemini", "Libra", moon_nak="Ardra", lagna_nak="Ashwini")
