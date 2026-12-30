#!/usr/bin/env python3
"""Command line for the jyotish engine.

Birth profiles live in a YAML file OUTSIDE the code folder by default
(~/.astro/profiles.yaml) so birth details never travel with the code.

Examples:
  python cli.py chart --profile sample --profiles samples/sample.yaml
  python cli.py day --profile sample --profiles samples/sample.yaml --date tomorrow
  python cli.py week | month --start 2026-12-20
  python cli.py periods --months 12
  python cli.py outlook --years 10
  python cli.py dasha --depth 3
  python cli.py panchang --date 2026-12-20
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jyotish import (places, ashtakavarga, chart_svg, core, dasha, dashas_extra, forecast, journal, kp,  # noqa: E402
                     lalkitab, panchang, reading, shadbala, tradition, transits, vargas, writeup, yogas)
from jyotish.constants import SIGNS  # noqa: E402

DEFAULT_PROFILES = Path.home() / ".astro" / "profiles.yaml"


def load_profile(path: Path, name: str) -> tuple[core.Birth, core.Settings]:
    data = yaml.safe_load(path.read_text())
    p = data["profiles"][name]
    place = core.Place(p["place"], float(p["lat"]), float(p["lon"]), p.get("tz", "Asia/Kolkata"))
    birth = core.Birth(name, datetime.fromisoformat(p["birth"]), place)
    settings = core.Settings(**data.get("settings", {}))
    return birth, settings


def parse_date(s: str) -> date:
    today = date.today()
    return {"today": today, "tomorrow": today + timedelta(days=1)}.get(s) or date.fromisoformat(s)


def dump(obj, fmt: str):
    if fmt == "json":
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=120))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Vedic astrology engine")
    ap.add_argument("command", choices=["chart", "vargas", "day", "week", "month", "periods", "outlook",
                                        "dasha", "panchang", "sadesati", "ashtakavarga", "svg",
                                        "shadbala", "yogas", "lalkitab", "tradition", "prashna", "hora",
                                        "year", "years", "report", "yogini", "chara", "kp", "rp",
                                        "journal-template", "journal-compare", "writeup", "compare", "reading",
                                        "scenes", "ask", "numerology", "questions", "session",
                                        "personality", "personality-matrix"])
    ap.add_argument("--journal", type=Path, default=None)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--bphs-adjust", action="store_true")
    ap.add_argument("--what", choices=["day", "periods", "year", "dasha"], default="day")
    ap.add_argument("--topic", default="children")
    ap.add_argument("--profile", default="sample")
    ap.add_argument("--profiles", type=Path, default=DEFAULT_PROFILES)
    ap.add_argument("--date", default="tomorrow")
    ap.add_argument("--start", default=None)
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--years", type=int, default=5)
    ap.add_argument("--depth", type=int, default=3)
    ap.add_argument("--style", choices=["north", "south"], default="north")
    ap.add_argument("--varga", default="D1")
    ap.add_argument("--format", choices=["yaml", "json", "text"], default="yaml")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--year", type=int, default=None)
    ap.add_argument("--question", default=None)
    ap.add_argument("--qid", default=None, help="Guided question id (see the 'questions' command)")
    ap.add_argument("--event", default=None, help="Date that matters for the question, YYYY-MM-DD (interview, hearing ...)")
    ap.add_argument("--dob", default=None, help="Birth date YYYY-MM-DD (use with --tob and --place, or --lat/--lon/--tz)")
    ap.add_argument("--tob", default=None, help="Birth time HH:MM, 24-hour clock")
    ap.add_argument("--lat", type=float, default=None)
    ap.add_argument("--lon", type=float, default=None)
    ap.add_argument("--tz", default=None)
    ap.add_argument("--place", default=None, help="Birth town, e.g. 'Udupi' or 'Puttur, Karnataka'")
    ap.add_argument("--name", default=None, help="Name for numerology name number (optional)")
    ap.add_argument("--mulank", type=int, default=None, help="personality: mulank 1-9 (with --moon and --lagna, no chart needed)")
    ap.add_argument("--moon", default=None, help="personality: Moon sign, e.g. Leo")
    ap.add_argument("--lagna", default=None, help="personality: rising sign, e.g. Virgo")
    a = ap.parse_args(argv)
    if a.command == "questions":
        from jyotish import questions
        print(questions.menu_text())
        return
    if a.command == "personality-matrix":
        from jyotish import personality
        out = a.out or Path("personality_matrix.csv")
        n = personality.write_matrix(out)
        print(f"Wrote {n} mixes to {out}")
        return
    if a.command == "personality" and a.mulank and a.moon and a.lagna:
        from jyotish import personality
        r = personality.build(a.mulank, a.moon.capitalize(), a.lagna.capitalize())
        print(r["text"]) if a.format == "text" else dump(r, a.format)
        return
    if a.command == "session":
        from jyotish import session
        session.run()
        return

    if a.dob:
        if not a.tob:
            ap.error("--dob needs --tob")
        if a.lat is not None and a.lon is not None:
            place = core.Place(a.place or "birth place", a.lat, a.lon, a.tz or "Asia/Kolkata")
        elif a.place:
            try:
                hit, others = places.resolve(a.place)
            except LookupError as e:
                ap.error(str(e))
            place = core.Place(hit.name, hit.lat, hit.lon, a.tz or hit.tz)
            note = f"Place used: {hit.label()}"
            if others:
                note += ". Others with that name: " + "; ".join(o.label() for o in others[:3]) \
                        + ". Add the state or country after a comma to pick another."
            print(note, file=sys.stderr)
        else:
            ap.error("--dob needs --place, or --lat and --lon")
        birth = core.Birth("given", datetime.fromisoformat(f"{a.dob}T{a.tob}"), place)
        settings = core.Settings()
    else:
        birth, settings = load_profile(a.profiles, a.profile)
    chart = core.natal_chart(birth, settings)
    start = parse_date(a.start) if a.start else date.today()

    if a.command == "chart":
        dump(forecast.natal_summary(chart), a.format)
    elif a.command == "vargas":
        rows = {}
        for code in vargas.VARGAS:
            v = vargas.varga_chart(chart, code)
            rows[code] = {k: SIGNS[s] for k, s in v.items()}
        dump(rows, a.format)
    elif a.command == "day":
        f = forecast.day(chart, parse_date(a.date))
        print(f["text"]) if a.format == "text" else dump(f, a.format)
    elif a.command in ("week", "month"):
        n = 7 if a.command == "week" else 30
        rows = forecast.days(chart, start, n)
        summary = [{"date": r["date"], "tara": r["tara"], "moon": r["panchang"]["nakshatra"]["name"],
                    "chandrashtama": any(x["rule"] == "CHANDRASHTAMA" for x in r["reasons"]), **r["scores"],
                    "background": r["background"]}
                   for r in rows]
        dump(summary, a.format)
    elif a.command == "periods":
        s = datetime.combine(start, datetime.min.time(), tzinfo=ZoneInfo(birth.place.tz))
        rows = forecast.period_report(chart, s, s + timedelta(days=30.44 * a.months))
        print(forecast.render_periods_md(rows)) if a.format == "text" else dump(rows, a.format)
    elif a.command == "outlook":
        s = datetime.combine(start, datetime.min.time(), tzinfo=ZoneInfo(birth.place.tz))
        dump(forecast.long_outlook(chart, s, a.years), a.format)
    elif a.command == "dasha":
        now = datetime.combine(start, datetime.min.time(), tzinfo=ZoneInfo(birth.place.tz))
        dump([p.as_dict() for p in forecast.dasha_chain(chart, now, 5)] + [{"---": "upcoming"}] +
             [p.as_dict() for p in dasha.periods_between(chart.bodies["Moon"].lon, birth.utc, now,
                                                         now + timedelta(days=365 * 3), a.depth, settings.year_days)],
             a.format)
    elif a.command == "panchang":
        pc = panchang.panchang(parse_date(a.date), birth.place, settings)
        pc.pop("_jd")
        dump(pc, a.format)
    elif a.command == "sadesati":
        rows = transits.sade_sati(chart, 100, settings)
        for r in rows:
            r.pop("start_jd"); r.pop("end_jd")
        dump(rows, a.format)
    elif a.command == "ashtakavarga":
        b = ashtakavarga.bav(chart)
        b["SAV"] = ashtakavarga.sav(b)
        dump({k: dict(zip(SIGNS, v)) for k, v in b.items()}, a.format)
    elif a.command == "shadbala":
        dump(shadbala.shadbala(chart), a.format)
    elif a.command == "yogas":
        dump(yogas.find(chart), a.format)
    elif a.command == "lalkitab":
        dump(lalkitab.chart(chart), a.format)
    elif a.command == "tradition":
        dump(tradition.natal(chart), a.format)
    elif a.command == "prashna":
        now = core.Birth("prashna", datetime.now(ZoneInfo(birth.place.tz)).replace(tzinfo=None), birth.place)
        dump(tradition.prashna(core.natal_chart(now, settings), a.topic), a.format)
    elif a.command == "scenes":
        from jyotish import scenes
        yr = a.year or (date.today().year + 1)
        tl = scenes.timeline(chart, yr, settings)
        when = datetime(yr, 7, 1, tzinfo=ZoneInfo(birth.place.tz))
        ch = forecast.dasha_chain(chart, when, 2)
        line = (f"Running period in mid-{yr}: {ch[0].lord} major period with {ch[1].lord} sub-period"
                f" (to {ch[1].end.astimezone(ZoneInfo(birth.place.tz)):%d %b %Y}).")
        print(scenes.render_text(tl, line))
    elif a.command == "ask":
        from jyotish import questions
        if not (a.question or a.qid):
            ap.error("ask needs --question or --qid (or use the 'session' command for the menu)")
        ev = None
        if a.event:
            d = parse_date(a.event)
            ev = datetime(d.year, d.month, d.day, 12, tzinfo=ZoneInfo(birth.place.tz))
        r = questions.answer(chart, a.question, qid=a.qid, event=ev)
        print(r["text"]) if a.format == "text" else dump(r, a.format)
    elif a.command == "numerology":
        from jyotish import numerology
        r = numerology.reading(birth.local.date(), a.name)
        print(r["text"]) if a.format == "text" else dump(r, a.format)
    elif a.command == "personality":
        from jyotish import personality
        r = personality.for_chart(chart, birth.local.date())
        print(r["text"]) if a.format == "text" else dump(r, a.format)
    elif a.command == "hora":
        dump(forecast.hora_detail(chart), a.format)
    elif a.command in ("year", "years"):
        s = datetime.combine(start, datetime.min.time(), tzinfo=ZoneInfo(birth.place.tz))
        span = 365.25 if a.command == "year" else 365.25 * a.years
        rows = forecast.period_report(chart, s, s + timedelta(days=span))
        dump(forecast.aggregate(rows, "month" if a.command == "year" else "year"), a.format)
    elif a.command in ("yogini", "chara"):
        now = datetime.combine(start, datetime.min.time(), tzinfo=ZoneInfo(birth.place.tz))
        f = dashas_extra.yogini if a.command == "yogini" else dashas_extra.chara
        dump(f(chart, now, a.years) if a.command == "yogini" else f(chart, now, a.years, a.bphs_adjust), a.format)
    elif a.command == "kp":
        dump(kp.kp_chart(birth), a.format)
    elif a.command == "rp":
        dump(kp.ruling_planets(datetime.now(ZoneInfo(birth.place.tz)), birth.place), a.format)
    elif a.command == "journal-template":
        out = a.out or Path(f"journal_{a.profile}.csv")
        print(journal.template(forecast.days(chart, start, a.days), out))
    elif a.command == "journal-compare":
        dump(journal.compare(a.journal), a.format)
    elif a.command == "writeup":
        tz = ZoneInfo(birth.place.tz)
        s = datetime.combine(start, datetime.min.time(), tzinfo=tz)
        if a.what == "day":
            print(writeup.day(forecast.day(chart, parse_date(a.date))))
        elif a.what == "periods":
            rows = forecast.period_report(chart, s, s + timedelta(days=30.44 * a.months))
            print("\n\n".join(writeup.period(r) for r in rows))
        elif a.what == "year":
            rows = forecast.period_report(chart, s, s + timedelta(days=365.25))
            print(writeup.year(forecast.aggregate(rows, "month")))
        else:
            out = []
            for p in dasha.periods_between(chart.bodies["Moon"].lon, birth.utc, s, s + timedelta(days=365.25 * a.years),
                                           2, settings.year_days):
                out.append(writeup.dasha_lord(chart, p.lords[-1], p.start.astimezone(tz).date().isoformat(),
                                              p.end.astimezone(tz).date().isoformat(), {}) + f" (inside {p.lords[0]} Mahadasha)")
            print("\n\n".join(out))
    elif a.command == "reading":
        rd = reading.reading(chart)
        print(reading.render(rd)) if a.format == "text" else dump(rd, a.format)
    elif a.command == "compare":
        dump(compare_sheet(chart, birth, settings, start), a.format)
    elif a.command == "svg":
        v = None if a.varga == "D1" else vargas.varga_chart(chart, a.varga)
        svg = chart_svg.draw(chart, a.style, v, f"{a.profile} {a.varga}")
        if a.out:
            a.out.write_text(svg)
            print(a.out)
        else:
            print(svg)


def compare_sheet(chart, birth, settings, start):
    """Values worth checking against other software, with the settings to match."""
    from jyotish.constants import NAKSHATRAS
    tz = ZoneInfo(birth.place.tz)
    now = datetime.combine(start, datetime.min.time(), tzinfo=tz)
    rows = {"settings_to_match": {"ayanamsa": settings.ayanamsa, "ayanamsa_value": core.fmt_deg(chart.ayanamsa),
                                  "node": settings.node, "houses": "whole sign", "dasha_year_days": settings.year_days,
                                  "time_zone": birth.place.tz, "lat": birth.place.lat, "lon": birth.place.lon},
            "lagna": {"sign": SIGNS[chart.lagna_sign], "deg": core.fmt_deg(chart.lagna % 30),
                      "nakshatra": NAKSHATRAS[int(chart.lagna // (360 / 27))]},
            "planets": {p: {k: v for k, v in b.describe().items() if k in ("sign", "deg", "nakshatra", "pada", "retro")}
                        for p, b in chart.bodies.items()},
            "navamsa_D9": {k: SIGNS[s] for k, s in vargas.varga_chart(chart, "D9").items()},
            "vimshottari_mahadashas": [{"lord": p.lord, "start": p.start.astimezone(tz).date().isoformat(),
                                        "end": p.end.astimezone(tz).date().isoformat()}
                                       for p in dasha.mahadashas(chart.bodies["Moon"].lon, birth.utc, settings.year_days)],
            "antardashas_next_6y": [{"period": p.label, "start": p.start.astimezone(tz).date().isoformat()}
                                    for p in dasha.periods_between(chart.bodies["Moon"].lon, birth.utc, now,
                                                                   now + timedelta(days=365.25 * 6), 2, settings.year_days)],
            "shadbala_rupas": {p: {"total": v["total_rupas"], "required": v["required_rupas"], **{k: round(x / 60, 2) for k, x in v["components_virupas"].items()}} for p, v in shadbala.shadbala(chart)["planets"].items()},
            "sade_sati": [{k: v for k, v in r.items() if k not in ("start_jd", "end_jd")}
                          for r in transits.sade_sati(chart, 100, settings)]}
    return rows


if __name__ == "__main__":
    main()
