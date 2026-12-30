"""Personality matrix (Mulank x Moon sign x lagna): every mix builds, and nothing contradicts the
lagna report, the numerology page or itself."""
from datetime import date

import pytest
import yaml

import appcore
from jyotish import personality as P
from jyotish import report
from jyotish.constants import SIGNS

ALL = list(P.matrix())
ANGLES = list(P.rules()["angles"])


def _opposite_poles(items):
    """{axis: {pole: [texts]}} for lines that are not blends."""
    by = {}
    for it in items:
        if it["kind"] == "blend":
            continue
        for tag in it["axes"]:
            ax, pole = tag.split(".")
            by.setdefault(ax, {}).setdefault(pole, []).append(it["text"])
    return {ax: v for ax, v in by.items() if len(v) > 1}


def test_every_mix_builds_with_every_angle():
    assert len(ALL) == 9 * 12 * 12
    for key, r in ALL:
        for k in ANGLES:
            assert r["angles"][k], (key, k)
        assert all(x["text"].strip() for k in ANGLES for x in r["angles"][k])


def test_every_ref_resolves_and_every_atom_is_sourced():
    R = P.rules()
    for factor in P.FACTORS:
        for key, atoms in R[factor].items():
            for a in atoms:
                assert a["a"] in R["angles"], (factor, key, a)
                assert a["src"] in R["sources"], (factor, key, a)
                if "ref" in a:
                    assert P.resolve(a["ref"])
                for x in a.get("x", []):
                    ax, pole = x.split(".")
                    assert pole in R["axes"][ax], (factor, key, x)
    assert set(R["lagna"]) == set(SIGNS) and set(R["moon"]) == set(SIGNS) and set(R["mulank"]) == set(range(1, 10))


def test_core_leads_with_the_lagna_reports_own_line():
    rep = report.rules()["lagna"]
    for (m, mo, la), r in ALL:
        assert r["angles"]["core"][0]["text"] == rep[la]["personality"], (m, mo, la)


def test_every_mulank_uses_the_numerology_pages_words():
    num = yaml.safe_load(open(P.ROOT / "numerology.yaml", encoding="utf-8"))["mulank"]
    for m in range(1, 10):
        mine = {x["text"].rstrip(".") for x in P._atoms("mulank", m, P.rules())}
        assert set(t.rstrip(".") for t in num[m]["traits"]) <= mine, m


def test_nothing_in_core_contradicts_the_rising_sign():
    """No other line in the core angle states the opposite pole of a trait the lagna line holds."""
    R = P.rules()
    for (m, mo, la), r in ALL:
        lag_poles = {tuple(x.split(".")) for a in R["lagna"][la] if a["a"] == "core" for x in a.get("x", [])}
        for it in r["angles"]["core"]:
            if it["kind"] == "blend":
                continue
            for tag in it["axes"]:
                ax, pole = tag.split(".")
                assert not any(ax == lax and pole != lp for lax, lp in lag_poles), (m, mo, la, it["text"])


def test_opposite_traits_always_come_with_a_blend_that_joins_them():
    for key, r in ALL:
        items = [x for k in ANGLES for x in r["angles"][k]]
        blended = {b["axes"][0].split(".")[0] for b in r["blends"]}
        for ax in _opposite_poles(items):
            assert ax in blended, (key, ax)
        # and a plain line on a clashing axis is only ever the factor's own words or its home angle
        home = {f: v["home"] for f, v in P.rules()["layers"].items()}
        for k in ANGLES:
            for x in r["angles"][k]:
                if x["kind"] == "base" and {t.split(".")[0] for t in x["axes"]} & blended:
                    own = any(x["text"].rstrip(".") == P.resolve(a["ref"]).rstrip(".")
                              for f in P.FACTORS for kk, atoms in P.rules()[f].items() for a in atoms if "ref" in a)
                    assert own or k in home[x["factor"]], (key, k, x["text"])


def test_agreements_only_where_factors_really_agree():
    for (m, mo, la), r in ALL:
        for a in r["agreements"]:
            assert len(a["from"]) >= 2
            ax = a["axes"][0].split(".")[0]
            assert ax not in {b["axes"][0].split(".")[0] for b in r["blends"]}


def test_pair_rules_follow_the_tables():
    assert P.planet_relation("Sun", "Moon") == "friend" and P.planet_relation("Sun", "Saturn") == "enemy"
    assert P.number_relation(1, 8) == "enemy" and P.number_relation(3, 6) == "enemy"
    r = P.build(9, "Aries", "Scorpio")          # Mars rules all three
    assert any("All three (Mars)" in x["text"] for x in r["angles"]["core"])
    r = P.build(4, "Taurus", "Taurus")
    assert any("rising sign: the inner and outer self share one nature" in x["text"] for x in r["angles"]["mind"])


def test_from_a_chart_uses_the_same_signs_as_the_lagna_report():
    for d, t, town in [(date(1992, 3, 14), "16:20", "Udupi"), (date(2001, 11, 30), "23:05", "Mysuru")]:
        person = appcore.make_person(d, t, appcore.find_places(town)[0][0], "Test")
        rep = report.lagna_report(person.chart)
        r = P.for_chart(person.chart, person.born)
        assert r["inputs"]["lagna"] == rep["lagna"]
        assert r["inputs"]["moon_sign"] == SIGNS[person.chart.moon_sign]
        assert r["inputs"]["mulank"] == P.mulank_of(d)
        assert r["angles"]["core"][0]["text"] == rep["personality"][0]


def test_bad_inputs_are_refused():
    for args in [(0, "Leo", "Leo"), (10, "Leo", "Leo"), (1, "Lion", "Leo"), (1, "Leo", "")]:
        with pytest.raises(ValueError):
            P.build(*args)


def test_matrix_file(tmp_path):
    out = tmp_path / "m.csv"
    assert P.write_matrix(out) == 1296
    assert len(out.read_text(encoding="utf-8").splitlines()) == 1297


def test_mulank_partner_lists_never_contradict_the_number_table():
    """A video's 'get on best with' list holds no enemy, and 'careful with' holds no friend, of the table."""
    num = yaml.safe_load(open(P.ROOT / "numerology.yaml", encoding="utf-8"))
    for m in range(1, 10):
        rel, mu = num["relations"][m], num["mulank"][m]
        assert not set(mu.get("compatible", [])) & set(rel["enemy"]), m
        assert not set(mu.get("careful_with", [])) & set(rel["friend"]), m


def test_no_atom_holds_both_poles_of_one_axis():
    """Within one factor's lines no axis is claimed on both sides (that would be a self-contradiction)."""
    R = P.rules()
    for layer, keys in (("lagna", P.SIGNS), ("moon", P.SIGNS), ("mulank", range(1, 10))):
        for k in keys:
            poles = {}
            for a in R[layer][k]:
                for x in a.get("x", []):
                    ax, pole = x.split(".")
                    poles.setdefault(ax, set()).add(pole)
            assert all(len(v) == 1 for v in poles.values()), (layer, k, poles)


def test_quick_reading_without_a_rising_sign_uses_only_mulank_and_moon():
    from datetime import date
    for m in range(1, 10):
        for mo in P.SIGNS:
            r = P.build(m, mo, None)
            lines = [x for k in ANGLES for x in r["angles"][k]]
            assert lines and r["inputs"]["lagna"] is None
            assert all(x["factor"] != "lagna" and "rising" not in x["text"] for x in lines), (m, mo)
    assert P.quick(date(1990, 3, 18), "Gemini", "Libra")["angles"] == P.build(9, "Gemini", "Libra")["angles"]
