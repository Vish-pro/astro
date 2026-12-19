from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jyotish import ashtakavarga, aspects, core, dasha, panchang, shadbala, transits, vargas, yogas  # noqa: E402

PLACE = core.Place("Mangaluru", 12.9141, 74.8560, "Asia/Kolkata")
BIRTH = core.Birth("Sample", datetime(2000, 1, 1, 6, 30), PLACE)
CHART = core.natal_chart(BIRTH)


def test_utc_conversion_ist():
    assert BIRTH.utc == datetime(2000, 1, 1, 1, 0, tzinfo=timezone.utc)


def test_lahiri_ayanamsa_j2000():
    # Lahiri at 1 Jan 2000 is about 23 deg 51 min
    assert 23.84 < CHART.ayanamsa < 23.87


def test_known_positions_jan_2000():
    b = CHART.bodies
    assert core.SIGNS[b["Sun"].sign] == "Sagittarius"
    assert core.SIGNS[b["Jupiter"].sign] == "Aries"
    assert core.SIGNS[b["Saturn"].sign] == "Aries" and b["Saturn"].retro
    assert abs((b["Rahu"].lon + 180) % 360 - b["Ketu"].lon) < 1e-6


def test_sav_total_337():
    assert sum(ashtakavarga.sav(ashtakavarga.bav(CHART))) == 337


def test_navamsa_rules():
    assert vargas.d9(0.0) == 0          # 0 Aries -> Aries
    assert vargas.d9(3.5) == 1          # second navamsa of Aries -> Taurus
    assert vargas.d9(30.0) == 9         # 0 Taurus (earth) -> Capricorn
    assert vargas.d9(60.0) == 6         # 0 Gemini (air) -> Libra
    assert vargas.d9(90.0) == 3         # 0 Cancer (water) -> Cancer


def test_hora_and_drekkana():
    assert vargas.d2(5) == 4 and vargas.d2(20) == 3      # odd sign: Leo then Cancer
    assert vargas.d2(35) == 3 and vargas.d2(50) == 4     # even sign: Cancer then Leo
    assert vargas.d3(25) == 8                            # 3rd drekkana of Aries -> Sagittarius


def test_trimsamsa():
    assert vargas.d30(2) == 0 and vargas.d30(29) == 6    # Aries: Mars ... Venus (Libra)
    assert vargas.d30(32) == 1 and vargas.d30(59) == 7   # Taurus: Venus ... Mars (Scorpio)


def test_vimshottari_totals():
    mds = dasha.mahadashas(CHART.bodies["Moon"].lon, BIRTH.utc)
    span = (mds[-1].end - mds[0].start).total_seconds() / 86400 / 365.25
    assert abs(span - 120) < 1e-6
    subs = dasha.subperiods(mds[1])
    assert subs[0].lord == mds[1].lord
    assert abs((subs[-1].end - subs[0].start) - (mds[1].end - mds[1].start)) < timedelta(seconds=1)


def test_running_chain_has_5_levels():
    chain = dasha.running(CHART.bodies["Moon"].lon, BIRTH.utc, datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert len(chain) == 5
    for parent, child in zip(chain, chain[1:]):
        assert parent.start <= child.start and child.end <= parent.end + timedelta(seconds=1)


def test_special_aspects():
    assert aspects.aspect_houses("Mars") == [4, 7, 8]
    assert aspects.aspect_houses("Jupiter") == [5, 7, 9]
    assert aspects.aspect_houses("Saturn") == [3, 7, 10]
    assert aspects.aspected_signs("Saturn", 0) == [2, 6, 9]


def test_panchang_basics():
    pc = panchang.panchang(date(2026, 12, 20), PLACE)
    assert pc["vara"] == "Ravivara" and pc["day_lord"] == "Sun"
    assert len(pc["horas"]) == 24 and pc["horas"][0]["lord"] == "Sun"
    assert pc["rahu_kaal"][1] == pc["sunset"]          # Sunday: last eighth of the day
    assert 1 <= pc["tithi"]["number"] <= 30


def test_sade_sati_dates_for_libra_moon():
    assert core.SIGNS[CHART.moon_sign] == "Libra"
    rows = transits.sade_sati(CHART, 20)
    first = next(r for r in rows if r["phase"].startswith("Sade Sati phase 1"))
    assert first["start"].startswith("2009-")           # Saturn entered sidereal Virgo in Sept 2009


def test_drishti_values():
    assert shadbala.drishti_value("Sun", 180) == 60          # full 7th aspect
    assert shadbala.drishti_value("Sun", 20) == 0
    assert shadbala.drishti_value("Saturn", 60) == 60        # Saturn special 3rd
    assert shadbala.drishti_value("Jupiter", 120) == 60      # Jupiter special 5th
    assert shadbala.drishti_value("Mars", 90) == 60          # Mars special 4th


def test_shadbala_ranges():
    r = shadbala.shadbala(CHART)["planets"]
    for p, v in r.items():
        assert 2 < v["total_rupas"] < 15, p


def test_yogas_run():
    names = [y["yoga"] for y in yogas.find(CHART)]
    assert isinstance(names, list)


# ---------------------------------------------------------------- v0.3
def test_yogini_start_and_cycle():
    from jyotish import dashas_extra as dx
    # Ashwini (nak 1): (1+3) % 8 = 4 -> Bhramari; Swati (nak 15): 18 % 8 = 2 -> Pingala
    assert dx.YOGINIS[dx.yogini_start(0.5)[0]][0] == "Bhramari"
    assert dx.YOGINIS[dx.yogini_start(14 * dx.NAK_SPAN + 1)[0]][0] == "Pingala"
    # Mula (nak 19): 22 % 8 = 6 -> Ulka; Uttara Ashadha (21): 24 % 8 = 0 -> 8 Sankata
    assert dx.YOGINIS[dx.yogini_start(18 * dx.NAK_SPAN + 1)[0]][0] == "Ulka"
    assert dx.YOGINIS[dx.yogini_start(20 * dx.NAK_SPAN + 1)[0]][0] == "Sankata"
    assert sum(y for _, _, y in dx.YOGINIS) == 36


def test_chara_sample():
    from jyotish import dashas_extra as dx
    ch = CHART
    mds = dx.chara_mahadashas(ch)
    # Sagittarius lagna, 9th = Leo (apasavya) -> backward; Jupiter in Aries -> 4 years
    assert mds[0]["sign"] == 8 and not mds[0]["forward"] and mds[0]["years"] == 4
    assert all(1 <= m["years"] <= 12 for m in mds if m["cycle"] == 1)
    subs = dx.chara_sub(mds[0])
    assert len(subs) == 12 and subs[-1].lords[-1] == "Sagittarius"


def test_kp_sub_lords():
    from jyotish import kp
    # Start of Ashwini: Ketu star, Ketu sub. Just past 0°46'40" (7/120 of 13°20'): Venus sub.
    assert kp.lords(0.01)["sub_lord"] == "Ketu"
    assert kp.lords(0.78)["sub_lord"] == "Venus"
    # Each nakshatra's subs follow Vimshottari from the star lord
    assert kp.lords(13.34)["star_lord"] == "Venus" and kp.lords(13.34)["sub_lord"] == "Venus"


def test_gochar_nodes_like_sun():
    from jyotish import forecast
    g = forecast.rules()["gochar"]["planets"]
    assert g["Rahu"]["good"] == g["Sun"]["good"] and g["Ketu"]["vedha"] == g["Sun"]["vedha"]


def test_journal_compare(tmp_path):
    from jyotish import journal
    p = tmp_path / "j.csv"
    cols = ["date"] + [f"{a}_{w}" for a in journal.AREAS for w in ("engine", "you")] + ["notes"]
    rows = [[f"2026-12-{d:02d}"] + [x for _ in journal.AREAS for x in (5 + d % 3, 5 + d % 3)] + [""] for d in range(1, 6)]
    p.write_text("\n".join(",".join(map(str, r)) for r in [cols] + rows))
    out = journal.compare(p)
    assert out["work"]["mean_gap"] == 0 and out["work"]["correlation"] == 1.0


def test_reading_degree_states():
    from jyotish import reading
    # Aries (odd) 4 deg: teaching child 25%, classical Bala; Pisces (even) 4 deg: classical Mrita
    assert reading.degree_state(0, 4)["classical"].startswith("Bala")
    assert reading.degree_state(11, 4)["classical"].startswith("Mrita")
    assert reading.degree_state(11, 4)["teaching"].startswith("child")
    assert reading.degree_state(2, 15)["teaching_share"] == 1.0
    rows = reading.houses(CHART)
    assert len(rows) == 12 and rows[0]["sign"] == "Sagittarius"


def test_teaching_aspects_and_saturn_class():
    from jyotish.reading import aspected_houses, saturn_sign_class, method
    assert aspected_houses("Saturn", 1) == [3, 7, 10]
    assert aspected_houses("Saturn", 7) == [9, 1, 4]       # V7 3:44-4:04
    assert aspected_houses("Saturn", 12) == [2, 6, 9]      # V7 19:23, 20:38
    assert saturn_sign_class(0) == "hard"      # Aries
    assert saturn_sign_class(9) == "good"      # Capricorn
    assert saturn_sign_class(2) == "neutral"   # Gemini
    rules = {r["id"]: r for r in method()["rules"]}
    for rid in ("TM_RAHU_HOUSES", "TM_KETU_HOUSES", "TM_SATURN_HOUSES"):
        assert sorted(rules[rid]["houses"]) == list(range(1, 13))
        assert rules[rid]["label"] == "teaching" and rules[rid]["classical"]


def test_jupiter_teaching_houses():
    from jyotish.reading import method, aspected_houses
    rules = {r["id"]: r for r in method()["rules"]}
    assert set(rules["TM_JUPITER_HOUSES"]["houses"]) == {1, 4, 6, 7, 8, 9, 10, 11, 12}
    assert aspected_houses("Jupiter", 10) == [2, 4, 6]   # V8 4:04-4:21
    assert aspected_houses("Jupiter", 11) == [3, 5, 7]   # V8 15:09


def test_sun_teaching_houses_and_enemy_check():
    from jyotish.reading import _rule, sun_troubled_by

    class _C:
        def __init__(self, hs): self.hs = hs
        def house_of(self, p): return self.hs[p]

    r = _rule("TM_SUN_HOUSES")
    assert set(r["houses"]) == set(range(1, 13)) and r["label"] == "teaching" and r["classical"]
    assert sun_troubled_by(_C({"Sun": 8, "Rahu": 9, "Saturn": 5})) == ["Rahu"]
    assert sun_troubled_by(_C({"Sun": 8, "Rahu": 2, "Saturn": 2})) == ["Rahu", "Saturn"]
    assert sun_troubled_by(_C({"Sun": 1, "Rahu": 12, "Saturn": 6})) == ["Rahu"]
    assert sun_troubled_by(_C({"Sun": 1, "Rahu": 4, "Saturn": 10})) == []


def test_mars_teaching_and_manglik():
    from types import SimpleNamespace as NS
    from jyotish.reading import _rule, manglik

    class _C:
        def __init__(self, hs, msign):
            self.hs = hs
            self.bodies = {"Mars": NS(sign=msign)}
        def house_of(self, p): return self.hs[p]

    assert set(_rule("TM_MARS_HOUSES")["houses"]) == set(range(1, 13))
    m = manglik(_C({"Mars": 7, "Jupiter": 4}, 3))
    assert m["manglik"] and m["cancellations"] == []
    m = manglik(_C({"Mars": 7, "Jupiter": 11}, 0))   # Jupiter in 11 aspects 3,5,7; Mars in Aries
    assert m["manglik"] and len(m["cancellations"]) == 2
    assert not manglik(_C({"Mars": 10, "Jupiter": 1}, 9))["manglik"]


def test_moon_teaching_rules():
    from jyotish.reading import _rule
    assert set(_rule("TM_MOON_HOUSES")["houses"]) == set(range(1, 13))
    assert set(_rule("TM_MOON_COMBOS")["with"]) == {"Rahu", "Ketu", "Jupiter", "Saturn", "Sun", "Mercury", "Mars", "Venus"}
    assert _rule("TM_MOON_REMEDIES")["label"] == "teaching"


def test_venus_teaching_rules():
    from jyotish.reading import _rule
    assert set(_rule("TM_VENUS_HOUSES")["houses"]) == set(range(1, 13))
    assert set(_rule("TM_VENUS_COMBOS")["with"]) == {"Sun", "Moon", "Mars", "Mercury", "Saturn", "Rahu", "Ketu"}


def test_mercury_teaching_rules():
    from jyotish.reading import _rule, PLANET_HOUSE_RULES
    assert set(_rule("TM_MERCURY_HOUSES")["houses"]) == set(range(1, 13))
    assert set(PLANET_HOUSE_RULES) == {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"}


def test_lord8_teaching():
    from jyotish.reading import _rule, lord_teaching

    class _C:
        def __init__(self, lagna_sign, hs):
            self.lagna_sign, self.hs, self.bodies = lagna_sign, hs, {p: None for p in hs}
        def house_of(self, p): return self.hs[p]

    assert set(_rule("TM_LORD8_HOUSES")["houses"]) == set(range(1, 13))
    assert _rule("TM_LORD_IN_HOUSE_METHOD")["label"] == "teaching"
    hs = {"Sun": 8, "Moon": 7, "Mars": 7, "Ketu": 3, "Jupiter": 4, "Mercury": 9}
    lt = [t for t in lord_teaching(_C(8, hs)) if t["house"] == 8]   # Sagittarius lagna: 8th is Cancer, Moon rules it
    assert [(t["lord"], t["lord_in_house"], t["co_lord"]) for t in lt] == [("Moon", 7, False)]
    lt = [t for t in lord_teaching(_C(0, {"Mars": 6, "Ketu": 12, "Jupiter": 3, "Venus": 5})) if t["house"] == 8]   # Aries: 8th is Scorpio
    assert [(t["lord"], t["co_lord"]) for t in lt] == [("Mars", False), ("Ketu", True)]


def test_lord12_and_planets_in_12():
    from jyotish.reading import _rule, lord_teaching, planets_in_12

    class _C:
        def __init__(self, lagna_sign, hs):
            self.lagna_sign, self.hs, self.bodies = lagna_sign, hs, {p: None for p in hs}
        def house_of(self, p): return self.hs[p]

    assert set(_rule("TM_LORD12_HOUSES")["houses"]) == set(range(1, 13))
    assert set(_rule("TM_PLANETS_IN_12")["planets"]) == {"Sun", "Moon", "Mercury", "Jupiter", "Mars", "Venus", "Saturn", "Rahu", "Ketu"}
    # Sagittarius lagna: 12th is Scorpio, so Mars plus Ketu as co-lord
    lt = [t for t in lord_teaching(_C(8, {"Sun": 8, "Moon": 7, "Mars": 7, "Ketu": 3, "Mercury": 9})) if t["house"] == 12]
    assert [(t["lord"], t["lord_in_house"], t["co_lord"]) for t in lt] == [("Mars", 7, False), ("Ketu", 3, True)]
    assert [t["planet"] for t in planets_in_12(_C(0, {"Saturn": 12, "Sun": 1}))] == ["Saturn"]


def test_lord7_and_planets_in_7():
    from jyotish.reading import _rule, lord_teaching, planets_in_houses

    class _C:
        def __init__(self, lagna_sign, hs):
            self.lagna_sign, self.hs, self.bodies = lagna_sign, hs, {p: None for p in hs}
        def house_of(self, p): return self.hs[p]

    assert set(_rule("TM_LORD7_HOUSES")["houses"]) == set(range(1, 13))
    assert len(_rule("TM_PLANETS_IN_7")["planets"]) == 9
    ch = _C(8, {"Sun": 8, "Moon": 7, "Mars": 7, "Venus": 7, "Ketu": 3, "Mercury": 9})   # Sagittarius: 7th Gemini, Mercury
    seven = [t for t in lord_teaching(ch) if t["house"] == 7]
    assert [(t["lord"], t["lord_in_house"]) for t in seven] == [("Mercury", 9)]
    occ = {(t["house"], t["planet"]) for t in planets_in_houses(ch)}
    assert occ == {(7, "Moon"), (7, "Mars"), (7, "Venus")}


def test_lord9_teaching():
    from jyotish.reading import _rule, lord_teaching

    class _C:
        def __init__(self, lagna_sign, hs):
            self.lagna_sign, self.hs, self.bodies = lagna_sign, hs, {p: None for p in hs}
        def house_of(self, p): return self.hs[p]

    r = _rule("TM_LORD9_HOUSES")
    assert set(r["houses"]) == set(range(1, 13)) and r["label"] == "teaching"
    ch = _C(8, {"Sun": 8, "Moon": 7, "Mars": 7, "Ketu": 3, "Mercury": 9})   # Sagittarius: 9th Leo, Sun
    nine = [t for t in lord_teaching(ch) if t["house"] == 9]
    assert [(t["lord"], t["lord_in_house"]) for t in nine] == [("Sun", 8)]
    assert nine[0]["text"] == r["houses"][8]


def test_papa_kartari_on_lord():
    from jyotish.reading import lord_teaching

    class _C:
        def __init__(self, lagna_sign, hs):
            self.lagna_sign, self.hs, self.bodies = lagna_sign, hs, {p: None for p in hs}
        def house_of(self, p): return self.hs[p]

    hs = {"Sun": 8, "Moon": 7, "Mars": 7, "Rahu": 9, "Ketu": 3, "Mercury": 9, "Saturn": 5, "Jupiter": 4}
    nine = [t for t in lord_teaching(_C(8, hs)) if t["house"] == 9][0]
    assert nine["hemmed_by"] == {"before": (7, ["Mars"]), "after": (9, ["Rahu"])}
    hs["Mars"] = 6
    nine = [t for t in lord_teaching(_C(8, hs)) if t["house"] == 9][0]
    assert nine["hemmed_by"] is None


def test_dasha_teaching_and_transit_contacts():
    from datetime import timezone
    from jyotish import dasha
    from jyotish.reading import _rule, dasha_teaching, transit_contacts

    r = _rule("TM_DASHA_METHOD")
    assert set(r["keywords"]) == {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"}
    when = datetime(2026, 6, 1, tzinfo=timezone.utc)
    d = dasha_teaching(CHART, when)
    chain = dasha.running(CHART.bodies["Moon"].lon, CHART.birth.utc, when, 2, CHART.settings.year_days)
    assert [p["planet"] for p in d["periods"]] == [c.lord for c in chain]
    for p in d["periods"]:
        assert p["house"] == CHART.house_of(p["planet"]) and p["house"] not in p["aspects"]
    for t in transit_contacts(CHART, when):
        assert t["text"] and t["transit"] in ("Saturn", "Rahu")


def test_retro_teaching_support_and_clash():
    from types import SimpleNamespace as NS
    from jyotish.reading import retro_teaching

    class _C:
        lagna_sign = 0
        def __init__(self, hs, retro):
            self.hs = hs
            self.bodies = {p: NS(retro=p in retro) for p in hs}
        def house_of(self, p): return self.hs[p]

    hs = {"Sun": 1, "Moon": 2, "Mars": 10, "Mercury": 3, "Jupiter": 4, "Venus": 5, "Saturn": 4, "Rahu": 6, "Ketu": 12}
    out = {t["planet"]: t for t in retro_teaching(_C(hs, {"Jupiter", "Saturn"}))}
    assert set(out) == {"Jupiter", "Saturn"}
    assert out["Jupiter"]["also_house"] == 3
    assert "Saturn" in out["Jupiter"]["clashes_with"] and "Mars" in out["Jupiter"]["supported_by"]  # Mars in 10 aspects 4 (7th)
    assert out["Saturn"]["supported_by"] == ["Mars"] and out["Saturn"]["clashes_with"] == ["Jupiter"]


def test_combust_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import combust_teaching

    class _C:
        lagna_sign = 0   # Aries: Venus rules 2 and 7
        def __init__(self, lons):
            self.bodies = {p: NS(lon=l, retro=False) for p, l in lons.items()}

    c = _C({"Sun": 100.0, "Moon": 200.0, "Mercury": 130.0, "Venus": 105.0, "Mars": 10.0, "Jupiter": 300.0, "Saturn": 92.0})
    out = {t["planet"]: t for t in combust_teaching(c)}
    assert set(out) == {"Venus", "Saturn"}
    assert out["Venus"]["rules_houses"] == [2, 7] and out["Saturn"]["rules_houses"] == [10, 11]


def test_vipreet_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import vipreet_teaching

    class _C:
        def __init__(self, lagna_sign, hs, signs=None):
            self.lagna_sign, self.hs = lagna_sign, hs
            self.bodies = {p: NS(sign=(signs or {}).get(p, (lagna_sign + h - 1) % 12)) for p, h in hs.items()}
        def house_of(self, p): return self.hs[p]

    # Aries lagna: 6th Virgo (Mercury), 8th Scorpio (Mars), 12th Pisces (Jupiter)
    hs = {"Sun": 1, "Moon": 4, "Mars": 1, "Mercury": 12, "Jupiter": 8, "Venus": 5, "Saturn": 12, "Rahu": 3, "Ketu": 9}
    out = {t["type"]: t for t in vipreet_teaching(_C(0, hs))}
    assert set(out) == {"Harsha", "Vimala"}            # Mercury (6th) in 12; Jupiter (12th) in 8
    assert "Saturn" in out["Harsha"]["intensified_by"]  # Saturn sits with Mercury in 12
    assert out["Harsha"]["lagna_lord_strong"]           # Mars in house 1
    assert "Sarala" not in out


def test_raj_yoga_teaching(monkeypatch):
    from types import SimpleNamespace as NS
    import jyotish.forecast as fc
    from jyotish.reading import raj_yoga_teaching

    lons = {"Sun": 13, "Mercury": 23, "Jupiter": 100, "Moon": 125, "Venus": 200, "Saturn": 290,
            "Mars": 160, "Rahu": 250, "Ketu": 70}

    class _C:
        lagna_sign = 0  # Aries
        bodies = {p: NS(lon=l, sign=int(l // 30)) for p, l in lons.items()}
        def house_of(self, p): return self.bodies[p].sign - self.lagna_sign + 1

    monkeypatch.setattr(fc, "dasha_chain", lambda c, w, depth=2: [NS(lord="Jupiter"), NS(lord="Saturn")])
    out = raj_yoga_teaching(_C())
    by = {t["name"]: t for t in out["found"]}
    assert set(by) >= {"Budhaditya", "Hamsa", "Malavya", "Shasha", "Parivartan"}
    assert "Gajakesari" not in by and "Dhana" not in by and "Karmadhipati" not in by
    assert by["Budhaditya"]["note"] == "10.0 degrees apart."
    assert set(by["Budhaditya"]["spoiled_by"]) == {"Rahu", "Mars"}  # Ketu in 3 aspects 7, 9, 11
    assert by["Hamsa"]["spoiled_by"] == ["Saturn"] and by["Hamsa"]["running_now"] == ["Jupiter"]
    assert by["Shasha"]["spoiled_by"] == [] and by["Shasha"]["running_now"] == ["Saturn"]
    assert set(by["Parivartan"]["planets"]) == {"Mars", "Mercury"}
    # Sun and Mercury 21 degrees apart in one sign: not counted
    _C.bodies["Mercury"] = NS(lon=29, sign=0); _C.bodies["Sun"] = NS(lon=8, sign=0)
    out = raj_yoga_teaching(_C())
    assert "Budhaditya" not in {t["name"] for t in out["found"]}
    assert any(n.startswith("Budhaditya") for n in out["near"])


def test_bad_yoga_teaching(monkeypatch):
    from types import SimpleNamespace as NS
    import jyotish.forecast as fc
    from jyotish.reading import bad_yoga_teaching

    def make(lons, lagna=0):
        class _C:
            lagna_sign = lagna
            bodies = {p: NS(lon=float(l), sign=int(l // 30)) for p, l in lons.items()}
            def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1
        return _C()

    monkeypatch.setattr(fc, "dasha_chain", lambda c, w, depth=2: [NS(lord="Jupiter"), NS(lord="Moon")])
    # Aries lagna. Moon alone in Leo (5); Jupiter in Sagittarius (9) hemmed by Ketu (8) and Saturn (10);
    # Sun with Rahu 4 deg apart in Gemini (3); Venus (2nd lord) in Pisces (12) -> Daridra (house-2 form)
    lons = {"Moon": 130, "Jupiter": 250, "Ketu": 220, "Saturn": 280, "Sun": 70, "Rahu": 74,
            "Mars": 10, "Mercury": 80, "Venus": 340}
    out = {t["name"]: t for t in bad_yoga_teaching(make(lons))["found"]}
    assert "Kemadruma" in out and out["Kemadruma"]["eased"].startswith("Jupiter aspects")  # Jupiter 9 aspects 5
    assert out["Papa kartari"]["planets"] == ["Jupiter"] and out["Papa kartari"]["running_now"] == ["Jupiter"]
    assert "Grahan" in out and "Daridra" in out and "house-2" in out["Daridra"]["how"]
    assert "Vish" not in out and "Amavasya" not in out
    # same-house sandwich by degree, and Vish with Saturn ahead
    lons2 = {"Rahu": 3, "Mercury": 6, "Saturn": 17, "Moon": 14, "Jupiter": 100, "Sun": 200, "Ketu": 183,
             "Mars": 300, "Venus": 330}
    out2 = {t["name"]: t for t in bad_yoga_teaching(make(lons2))["found"]}
    assert "below it" in out2["Papa kartari"]["how"]
    assert "Saturn ahead" in out2["Vish"]["how"]


def test_guru_chandal_teaching(monkeypatch):
    from types import SimpleNamespace as NS
    import jyotish.forecast as fc
    from jyotish.reading import guru_chandal_teaching

    def make(lons):
        class _C:
            lagna_sign = 0
            bodies = {p: NS(lon=float(l), sign=int(l // 30)) for p, l in lons.items()}
            def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1
        return _C()

    monkeypatch.setattr(fc, "dasha_chain", lambda c, w, depth=2: [NS(lord="Jupiter"), NS(lord="Rahu")])
    # together in house 5
    out = guru_chandal_teaching(make({"Jupiter": 125, "Rahu": 130, "Ketu": 310, "Sun": 0, "Moon": 245}))
    assert out["formed"].startswith("Jupiter and Rahu together in house 5") and out["peak"]
    assert out["house_text"].startswith("Studies disturbed")
    assert ("Moon", "mother", "receives Jupiter's aspect in house 9") in out["links"]  # Jupiter 5 aspects 9
    # mutual aspect: Jupiter in 1, Rahu in 5 (Jupiter's 5th, Rahu's 9th)
    out = guru_chandal_teaching(make({"Jupiter": 10, "Rahu": 130, "Ketu": 310}))
    assert "aspect each other" in out["formed"]
    # one-way only: Jupiter in 1, Rahu in 6: no
    assert guru_chandal_teaching(make({"Jupiter": 10, "Rahu": 160, "Ketu": 340}))["formed"] is None


def test_node_combo_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import node_combo_teaching
    from datetime import datetime, timezone
    lons = {"Rahu": 125, "Ketu": 305, "Mercury": 130, "Moon": 310, "Sun": 0, "Mars": 60, "Venus": 245,
            "Jupiter": 200, "Saturn": 20}

    class _C:
        lagna_sign = 0
        birth = NS(utc=datetime(2000, 1, 1, tzinfo=timezone.utc))
        bodies = {p: NS(lon=float(l), sign=int(l // 30)) for p, l in lons.items()}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = node_combo_teaching(_C())
    got = {(c["planet"], c["node"], c["how"]) for c in out["combos"]}
    assert ("Mercury", "Rahu", "together") in got and ("Moon", "Ketu", "together") in got
    assert ("Mercury", "Ketu", "facing") in got and ("Moon", "Rahu", "facing") in got
    assert out["rahu_next"] == 6 and out["ketu_prev"] == 10   # Rahu in 5, Ketu in 11
    assert out["ages"]["Rahu"][0] == (36, 2036) and out["ages"]["Ketu"][0] == (34, 2034)


def test_saturn_combo_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import saturn_combo_teaching
    lons = {"Saturn": 15, "Venus": 20, "Moon": 195, "Sun": 250, "Mars": 100, "Mercury": 105, "Jupiter": 110,
            "Rahu": 108, "Ketu": 288}

    class _C:
        lagna_sign = 0
        bodies = {p: NS(lon=float(l), sign=int(l // 30)) for p, l in lons.items()}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = saturn_combo_teaching(_C())
    got = {c["planet"]: c["how"] for c in out["combos"]}
    assert got["Venus"].startswith("together in house 1, 5.0 degrees") and got["Moon"].startswith("opposite")
    assert "Sun" not in got
    assert out["crowded"] == {4: ["Mars", "Mercury", "Jupiter", "Rahu"]}


def test_saturn_drishti_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import saturn_drishti_teaching

    def chart(lagna, lons):
        class _C:
            lagna_sign = lagna
            bodies = {p: NS(lon=float(l), sign=int(l // 30)) for p, l in lons.items()}
            def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1
        return _C()

    # Sagittarius lagna, Saturn in Aries (house 5, harsh), Moon in Gemini (house 7)
    out = saturn_drishti_teaching(chart(8, {"Saturn": 10, "Moon": 70, "Sun": 100}))
    assert out["house"] == 5 and out["tone"] == "harsh"
    assert [a["house"] for a in out["aspects"]] == [7, 11, 2]
    assert out["aspects"][0]["planets"] == ["Moon"]
    assert "hardest" in out["text"]
    # Aries in house 6 counts as good
    out6 = saturn_drishti_teaching(chart(7, {"Saturn": 10, "Sun": 100}))
    assert out6["house"] == 6 and out6["tone"] == "calm"
    # Saturn in house 9 is outside what the video covers
    out9 = saturn_drishti_teaching(chart(1, {"Saturn": 280, "Sun": 100}))
    assert out9["house"] == 9 and "not covered" in out9["text"]


def test_kaal_sarp_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import kaal_sarp_teaching

    def chart(lons, lagna=0):
        class _C:
            lagna_sign = lagna
            bodies = {p: NS(lon=float(l), sign=int(l // 30)) for p, l in lons.items()}
            def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1
        return _C()

    base = {"Rahu": 45, "Ketu": 225, "Sun": 60, "Moon": 80, "Mars": 100, "Mercury": 120,
            "Jupiter": 150, "Venus": 170, "Saturn": 200}
    full = kaal_sarp_teaching(chart(base))
    assert full["form"] == "full" and full["type"] == "Kulik" and full["blessing"]
    part = kaal_sarp_teaching(chart({**base, "Saturn": 300}))
    assert part["form"] == "partial" and part["outside"] == ["Saturn"]
    none = kaal_sarp_teaching(chart({**base, "Saturn": 300, "Venus": 310, "Jupiter": 320}))
    assert none["form"] is None
    # a planet in Rahu's sign but behind Rahu by degree counts as outside
    edge = kaal_sarp_teaching(chart({**base, "Sun": 40}))
    assert edge["form"] == "partial" and edge["outside"] == ["Sun"]


def test_nakshatra_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import nakshatra_teaching

    class _C:
        lagna_sign = 8
        lagna = 245.0
        bodies = {"Moon": NS(lon=68.0, sign=2), "Sun": NS(lon=100.0, sign=3)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = nakshatra_teaching(_C())
    assert out["moon"]["nakshatra"] == "Ardra" and out["moon"]["pada"] == 1 and out["moon"]["lord"] == "Rahu"
    assert out["lagna"]["nakshatra"] == "Mula" and "V29" in out["moon"]["text"]
    assert "V30" in out["moon"]["deep"]["general"]


def test_tithi_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import tithi_teaching

    def chart(sun, moon):
        return NS(bodies={"Sun": NS(lon=sun), "Moon": NS(lon=moon)})

    t = tithi_teaching(chart(100.0, 100.0 + 340.0))  # gap 340 -> tithi 29
    assert t["number"] == 29 and t["paksha"] == "Krishna" and t["name"] == "Chaturdashi"
    t = tithi_teaching(chart(300.0, 300.0 + 335.0))  # gap 335 -> tithi 28, Krishna Trayodashi
    assert t["name"] == "Trayodashi" and "Rudra" in t["deity"] and t["remedy"]
    assert tithi_teaching(chart(10.0, 10.0 + 170.0))["name"] == "Purnima"
    assert tithi_teaching(chart(10.0, 10.0 + 350.0))["name"] == "Amavasya"
    assert tithi_teaching(chart(10.0, 15.0))["name"] == "Pratipada"


def test_moon_chart_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import moon_chart_teaching

    class _C:
        lagna_sign = 8  # Sagittarius
        bodies = {"Moon": NS(sign=2), "Sun": NS(sign=3), "Mercury": NS(sign=3), "Venus": NS(sign=1),
                  "Mars": NS(sign=2), "Jupiter": NS(sign=0), "Saturn": NS(sign=0), "Rahu": NS(sign=4), "Ketu": NS(sign=10)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = moon_chart_teaching(_C())
    assert out["self_view"]["sign"] == "Gemini" and out["self_view"]["lord"] == "Mercury"
    assert [p for p, _ in out["support"]["sunapha"]] == ["Mercury"]  # Sun in Cancer is not counted
    assert [p for p, _ in out["support"]["anapha"]] == ["Venus"]
    sc = out["security"]
    assert sc["sign"] == "Aquarius" and sc["lord"] == "Saturn" and sc["occupants"] == ["Ketu"]
    assert any("Jupiter in the 11th" in t and "mixed" in t for t in out["fulfilment"])  # Jupiter with Saturn in Aries
    assert out["career_sign"] == "Pisces" and out["career"][0]["planet"] == "Jupiter"
    assert out["career"][0]["role"] == "lord" and out["career"][0]["delay"] == ["Saturn"]


def test_arudha_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import arudha_teaching

    class _C:
        lagna_sign = 8  # Sagittarius; Jupiter in Pisces = house 4 -> count lands on 7 -> AL = 4th
        bodies = {"Jupiter": NS(sign=11), "Sun": NS(sign=3), "Moon": NS(sign=2), "Saturn": NS(sign=0)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = arudha_teaching(_C())
    assert out["count_landed"] == 7 and out["house"] == 4 and out["sign"] == "Pisces"
    assert out["planets"][0]["planet"] == "Jupiter" and "sits in AL" in out["planets"][0]["how"]

    class _D(_C):
        bodies = {"Jupiter": NS(sign=8), "Sun": NS(sign=3)}  # lord in lagna -> count lands on 1 -> AL = 10th (Virgo)
    out = arudha_teaching(_D())
    assert out["count_landed"] == 1 and out["house"] == 10 and out["sign"] == "Virgo"
    assert any(p["planet"] == "Mercury" and "rules AL" in p["how"] for p in out["planets"])


def test_upapada_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import upapada_teaching

    class _C:
        lagna_sign = 8  # Sagittarius; 12th Scorpio, lord Mars in Gemini (house 7) -> UL house 2, Capricorn
        bodies = {"Mars": NS(sign=2)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = upapada_teaching(_C())
    assert out["house"] == 2 and out["sign"] == "Capricorn" and "V35" in out["text"]
    assert "V36" in out["house_text"] and out["malefics"] == ["Mars"]  # Mars in 7th aspects 10, 1, 2

    class _D(_C):
        bodies = {"Mars": NS(sign=7)}  # 12th lord in the 12th -> count lands on 12 -> UL 9th
    out = upapada_teaching(_D())
    assert out["count_landed"] == 12 and out["house"] == 9 and out["sign"] == "Leo" and "V35 22:19" in out["text"]

    class _E(_C):
        lagna_sign = 0  # Aries; 12th Pisces, lord Jupiter in house 1 -> UL 2nd
        bodies = {"Jupiter": NS(sign=0)}
    assert upapada_teaching(_E())["house"] == 2


def test_neech_bhang_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import neech_bhang_teaching

    class _C:
        lagna_sign = 8  # Sagittarius
        # Saturn in Aries (house 5), Mars in Gemini (house 7), Venus in Gemini, Moon in Gemini
        bodies = {"Saturn": NS(sign=0), "Mars": NS(sign=2), "Venus": NS(sign=2), "Moon": NS(sign=2), "Sun": NS(sign=3)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = neech_bhang_teaching(_C())
    assert [x["planet"] for x in out] == ["Saturn"]
    s = out[0]
    assert s["house"] == 5 and s["cancelled"] and len(s["met"]) == 1 and s["met"][0].startswith("3:")
    assert "V37" in s["text"] and "servant" in s["text"]
    assert "Mars in a kendra from Lagna" in s["classical"] and "Venus in a kendra from the Moon" in s["classical"]

    class _D(_C):
        bodies = {"Saturn": NS(sign=0), "Mars": NS(sign=4), "Venus": NS(sign=6), "Moon": NS(sign=5), "Sun": NS(sign=3)}
        # Mars in Leo (house 9) aspects 12, 3, 4 -> no; Venus in Libra (house 11) aspects 5 -> condition 2
    s = neech_bhang_teaching(_D())[0]
    assert len(s["met"]) == 1 and s["met"][0].startswith("2:") and "aspects it" in s["met"][0]


def test_fourth_lord_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import fourth_lord_teaching

    class _C:
        lagna_sign = 8  # Sagittarius; 4th Pisces, lord Jupiter in Pisces (house 4)
        bodies = {"Jupiter": NS(sign=11), "Saturn": NS(sign=0), "Mars": NS(sign=2), "Sun": NS(sign=3)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = fourth_lord_teaching(_C())
    assert out["lord"] == "Jupiter" and out["house"] == 4 and "V38" in out["text"]
    assert out["malefics_on_4th"] == [] and out["malefic_note"] is None

    class _D(_C):
        bodies = {"Jupiter": NS(sign=11), "Saturn": NS(sign=11), "Mars": NS(sign=2), "Sun": NS(sign=3)}
    out = fourth_lord_teaching(_D())
    assert out["malefics_on_4th"] == ["Saturn"] and "V38" in out["malefic_note"]

    class _E(_C):
        bodies = {"Jupiter": NS(sign=4)}  # lord in house 9, not read yet
    assert fourth_lord_teaching(_E())["text"] is None


def test_eleventh_lord_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import eleventh_lord_teaching

    class _C:
        lagna_sign = 8  # Sagittarius; 11th Libra, lord Venus in Gemini (house 7)
        bodies = {"Venus": NS(sign=2)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = eleventh_lord_teaching(_C())
    assert out["lord"] == "Venus" and out["house"] == 7 and "V39" in out["text"]

    class _D(_C):
        bodies = {"Venus": NS(sign=11)}  # house 4, not read yet
    assert eleventh_lord_teaching(_D())["text"] is None


def test_second_lord_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import second_lord_teaching

    class _C:
        lagna_sign = 8  # Sagittarius; 2nd Capricorn, lord Saturn in Aries (house 5)
        bodies = {"Saturn": NS(sign=0)}
        def house_of(self, p): return (self.bodies[p].sign - self.lagna_sign) % 12 + 1

    out = second_lord_teaching(_C())
    assert out["lord"] == "Saturn" and out["house"] == 5 and "V40" in out["text"]
    assert out["ninth_spoilers"] == []

    class _D(_C):
        bodies = {"Saturn": NS(sign=4), "Mars": NS(sign=1)}  # Saturn in 9th; Mars in 6th aspects 9, 12, 1
    out = second_lord_teaching(_D())
    assert out["house"] == 9 and out["ninth_spoilers"] == ["Mars"]


def test_panchang_yoga_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import panchang_yoga_teaching

    class _C:
        lagna_sign = 0
        bodies = {"Sun": NS(sign=0, lon=100.0), "Moon": NS(sign=0, lon=65.0)}  # 165 deg -> yoga 13 Vyaghata
        def house_of(self, p): return 1

    out = panchang_yoga_teaching(_C())
    assert out["number"] == 13 and out["name"] == "Vyaghata" and "V42" in out["text"] and out["muhurta_caution"]
    _C.bodies = {"Sun": NS(sign=0, lon=0.0), "Moon": NS(sign=0, lon=1.0)}
    out = panchang_yoga_teaching(_C())
    assert out["name"] == "Vishkambha" and out["deity"] == "Yama"


def test_vara_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import vara_teaching

    class _C:
        lagna_sign = 0
        day_lord = "Mars"
        bodies = {"Sun": NS(sign=3, lon=95.0, retro=False), "Moon": NS(sign=6, lon=185.0, retro=False),
                  "Mars": NS(sign=3, lon=100.0, retro=False), "Saturn": NS(sign=6, lon=190.0, retro=False),
                  "Rahu": NS(sign=9, lon=275.0, retro=True)}
        def house_of(self, p): return self.bodies[p].sign + 1

    out = vara_teaching(_C())
    assert out["vara"] == "Mangalavara" and out["dignity"] == "debilitated" and out["state"] == "weak"
    assert "V44 13:54" in out["text"] and "Saturn" in out["hit_by"] and "engineering" in out["work_check"]
    assert out["classical_enemies"] == ["Mercury"]
    _C.day_lord = "Moon"
    out = vara_teaching(_C())
    assert out["teaching_enemies"] == ["Saturn", "Rahu", "Ketu", "Mercury"] and out["classical_enemies"] == []


def test_karana_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import karana_teaching
    from jyotish.forecast import _karana_line

    class _C:
        lagna_sign = 0
        bodies = {"Sun": NS(sign=0, lon=0.0), "Moon": NS(sign=0, lon=333.0)}  # gap 333 -> k 55 Vanija
        def house_of(self, p): return 1

    out = karana_teaching(_C())
    assert out["name"] == "Vanija" and out["lord"] == "Venus" and "V45 26:21" in out["text"]
    _C.bodies = {"Sun": NS(sign=0, lon=0.0), "Moon": NS(sign=0, lon=3.0)}
    assert karana_teaching(_C())["name"] == "Kimstughna"
    assert "Bhadra" in _karana_line({"karana": {"name": "Vishti", "ends": "2026-12-20 08:10"}})


def test_d10_career_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import d10_career_teaching

    class _C:
        lagna_sign = 0
        lagna = 1.0
        bodies = {p: NS(sign=0, lon=1.0) for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Rahu", "Ketu")}
        def house_of(self, p): return self.bodies[p].sign + 1

    _C.bodies = dict(_C.bodies)
    _C.bodies["Saturn"] = NS(sign=8, lon=245.0)      # D1 house 9; Aries is 5th from Sagittarius
    _C.bodies["Rahu"] = NS(sign=9, lon=275.0)        # 2nd from Saturn
    out = d10_career_teaching(_C())
    assert out["d1_saturn"]["house"] == 9 and "Sun" in out["d1_saturn"]["trine"] and out["d1_saturn"]["second"] == ["Rahu"]
    assert out["d10_lagna"] and "V46" in out["d10_lagna"][0]["text"]
    assert any(p == "Rahu" and "technology" in w for p, w in out["work_signature"])


def test_d9_marriage_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import d9_marriage_teaching

    class _C:
        lagna_sign = 0
        lagna = 1.0                                   # D9 lagna Aries
        bodies = {"Sun": NS(sign=0, lon=1.5), "Moon": NS(sign=3, lon=95.0), "Mars": NS(sign=3, lon=100.0),
                  "Mercury": NS(sign=4, lon=125.0), "Jupiter": NS(sign=5, lon=155.0), "Venus": NS(sign=6, lon=185.0),
                  "Saturn": NS(sign=8, lon=245.0), "Rahu": NS(sign=9, lon=275.0), "Ketu": NS(sign=3, lon=95.5)}
        def house_of(self, p): return self.bodies[p].sign + 1

    out = d9_marriage_teaching(_C())
    assert out["d9_lagna_sign"] == "Aries" and out["d9_lagna"][0]["planet"] == "Sun" and "V47" in out["d9_lagna"][0]["text"]
    assert out["d9_lagna_lord"]["planet"] == "Mars" and "not verdicts" in out["care"]


def test_lalkitab_class_teaching():
    from types import SimpleNamespace as NS
    from jyotish.reading import lalkitab_class_teaching

    class _C:
        lagna_sign = 0
        lagna = 10.0
        bodies = {"Sun": NS(sign=0, lon=5.0), "Saturn": NS(sign=7, lon=215.0), "Moon": NS(sign=0, lon=29.0)}
        def house_of(self, p): return self.bodies[p].sign + 1

    out = lalkitab_class_teaching(_C())
    assert out["king"] == "Sun" and out["planning"][8] == [("Saturn", "enemy")] and out["notes"]
    assert {"planet": "Moon", "lagna_house": 1, "chalit_house": 2} in out["chalit_shifts"]


def test_scenes_match_teaching_dates():
    """V49: for a Gemini Moon, Mars in the 2nd (dental, money arguments) runs 10 Mar - 26 Apr 2027."""
    from datetime import datetime as _dt
    from types import SimpleNamespace
    from jyotish import scenes
    chart = SimpleNamespace(bodies={"Moon": SimpleNamespace(sign=2)},
                            birth=SimpleNamespace(place=SimpleNamespace(tz="Asia/Kolkata")))
    t = scenes.timeline(chart, 2027)
    mars2 = [r for r in t["items"] if r["planet"] == "Mars" and r["house"] == 2]
    assert mars2 and mars2[0]["start"].month == 3 and mars2[0]["end"].month == 4
    assert any("dental" in s.lower() for s in mars2[0]["scenes"])
    gold = [r for r in t["items"] if r.get("golden")]
    assert gold and gold[0]["start"].month == 6 and gold[0]["end"].month == 10
    assert any(r["planet"] == "Ketu" and r["house"] == 2 for r in t["all_year"])
    txt = scenes.render_text(t)
    assert "likely" in txt and "Gemini" not in txt


def test_question_topic_match():
    from jyotish import questions
    assert questions.match_topic("I have applied for a job, will I get it?") == "applied_job"
    assert questions.match_topic("When will I buy a flat?") == "when_house"
    assert questions.match_topic("Will my visa come through?") == "visa"
    assert questions.match_topic("Will my expected salary be approved?") == "salary_approved"
    assert questions.match_topic("I got an interview, will I be selected?") == "selected"
    assert questions.match_topic("Will my son get married?") == "child_marriage"
    assert questions.match_topic("Will I get married?") == "marry_this_year"
    assert questions.match_topic("hello there") is None
    assert questions.left_out("Will I get pregnant?") and not questions.left_out("Good time to start a diet?")


def test_question_tree_shape():
    from jyotish import questions
    T = questions.tree()
    L = questions.leaves(T)
    assert len(T["categories"]) >= 14 and len(L) >= 100
    for leaf in L.values():   # every question has its houses, wording and keywords
        assert leaf["main"] and leaf["give"] and leaf["deny"] and leaf["y"] and leaf["n"] and leaf["w"]
        assert not set(leaf["give"]) & set(leaf["deny"]), leaf["id"]
    tp = questions.topic_of(L["spouse_career"])   # 10th from the 7th is the 4th
    assert tp["main"] == 4
    assert questions.topic_of(L["child_admission"])["main"] == 8   # 4th from the 5th


def test_question_answer_with_event_date():
    from jyotish import questions
    from zoneinfo import ZoneInfo
    chart = CHART
    tz = ZoneInfo(chart.birth.place.tz)
    r = questions.answer(chart, None, asked_at=datetime(2026, 12, 19, 10, tzinfo=tz), qid="clear_interview",
                         event=datetime(2027, 2, 10, 12, tzinfo=tz))
    assert r["topic"] == "clear_interview" and r["window"] == "around 10 Feb 2027"
    assert r["band"] in ("favourable", "mixed", "unfavourable") and "On 10 Feb 2027" in r["text"]
    w = questions.answer(chart, None, asked_at=datetime(2026, 12, 19, 10, tzinfo=tz), qid="when_marry")
    assert w["kind"] == "when" and "Likely window" in w["text"]


def test_place_lookup():
    from jyotish import places
    hit, _ = places.resolve("Udupi")
    assert hit.country == "IN" and hit.tz == "Asia/Kolkata" and abs(hit.lat - 13.34) < 0.1
    assert places.resolve("Puttur, Karnataka")[0].admin1 == "19"
    assert places.resolve("Bombay")[0].name == "Mumbai"
    try:
        places.resolve("Qzxqzx")
        assert False
    except LookupError:
        pass


def test_name_number_rules():
    from datetime import date as _d
    from jyotish import numerology
    import yaml as _y
    R = _y.safe_load(numerology.RULES_PATH.read_text(encoding="utf-8"))
    n = numerology.numbers(_d(1990, 1, 1))
    c = numerology.check_name(["KAJAL", "GUPTA"], n, R)      # Chaldean: KAJAL 8, GUPTA 22 -> 30 -> 3
    assert (c["compound"], c["full"], c["first"]) == (30, 3, 8)
    assert any("first name" in i for i in c["issues"])
    assert numerology._clean("Dr. Kajal Gupta", R) == ["KAJAL", "GUPTA"]


def test_numerology_numbers():
    from datetime import date as _d
    from jyotish import numerology
    n = numerology.numbers(_d(2001, 3, 14))
    assert n["mulank"] == 5 and n["bhagyank"] == 2 and n["has_zero"]
    assert numerology.lucky_ages(1)[:3] == [10, 19, 28]
