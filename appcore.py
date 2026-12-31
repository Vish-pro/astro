"""Glue between the Android screens and the engine.

Plain Python with no Kivy import, so it runs and is tested on a desktop too.
No AI and no network: every answer comes from the engine's rules files.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from jyotish import core, forecast, numerology, places, questions, scenes, writeup
from jyotish.session import parse_day, parse_time

__all__ = ["Person", "build_date", "build_time", "show_time", "parse_date_text", "parse_time_text", "find_places", "make_person", "categories", "subtopics",
           "question_list", "ask", "match_text", "today", "next_months", "year_situations", "numerology_text"]


@dataclass
class Person:
    """One set of birth details, held in memory only for this run of the app."""
    born: date
    time_hm: str
    place: places.PlaceHit
    name: str | None
    chart: core.Chart

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.place.tz)

    def summary(self) -> str:
        return f"{self.born:%a %d %b %Y}, {show_time(self.time_hm)}, {self.place.label()}"


def warm_up() -> None:
    """Load the town list and rules ahead of time (the town list takes a few seconds on a phone)."""
    places.find("Mangaluru")
    questions.tree()


def find_places(text: str) -> tuple[list[places.PlaceHit], str | None]:
    """Matching towns, best first, or ([], message with suggestions)."""
    text = (text or "").strip()
    if len(text) < 2:
        return [], "Type at least two letters of the town."
    try:
        hit, others = places.resolve(text)
    except LookupError as e:
        return [], str(e).replace(" You can also give --lat, --lon and --tz.", "")
    return [hit, *others], None


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def build_date(dd: str, mm: str, yyyy: str, what: str = "date of birth",
               years: tuple[int, int] = (1800, 2100)) -> date:
    """Day, month and year boxes (digits only) -> date. Raises ValueError with a plain message."""
    dd, mm, yyyy = (x.strip() for x in (dd or "", mm or "", yyyy or ""))
    if not (dd and mm and yyyy):
        raise ValueError(f"Please fill in the day, month and year of the {what}.")
    if not (dd.isdigit() and mm.isdigit() and yyyy.isdigit()):
        raise ValueError(f"Please use digits only for the {what}.")
    if len(yyyy) != 4:
        raise ValueError(f"Please type the year of the {what} with four digits, like 1990.")
    y, m, d = int(yyyy), int(mm), int(dd)
    if not 1 <= m <= 12:
        raise ValueError("The month must be from 1 to 12.")
    if not years[0] <= y <= years[1]:
        raise ValueError(f"Please check the year of the {what}.")
    try:
        return date(y, m, d)
    except ValueError:
        raise ValueError(f"{MONTHS[m - 1]} {y} has no day {d}.") from None


def build_time(hh: str, mi: str, ampm: str | None) -> str:
    """Hour and minute boxes plus AM/PM -> 'HH:MM' (24-hour).

    Hours 13 to 23 (and 0) are 24-hour time and need no AM/PM. Hours 1 to 12 must come with
    AM or PM: 4:20 is never guessed to be morning.
    """
    hh, mi = (hh or "").strip(), (mi or "").strip()
    if not hh:
        raise ValueError("Please fill in the hour of birth.")
    if not mi:
        mi = "0"
    if not (hh.isdigit() and mi.isdigit()):
        raise ValueError("Please use digits only for the time of birth.")
    h, m = int(hh), int(mi)
    if m > 59:
        raise ValueError("Minutes must be from 0 to 59.")
    ap = (ampm or "").strip().upper() or None
    if h > 23:
        raise ValueError("The hour must be from 0 to 23, or 1 to 12 with AM or PM.")
    if 1 <= h <= 12:
        if ap not in ("AM", "PM"):
            raise ValueError(f"Is {h}:{m:02d} in the morning or the evening? Please tap AM or PM.")
        if ap == "PM" and h < 12:
            h += 12
        elif ap == "AM" and h == 12:
            h = 0
    elif ap == "AM" and h >= 13:
        raise ValueError(f"{h}:{m:02d} is already 24-hour time, so it can't be AM. Tap PM or clear AM.")
    return f"{h:02d}:{m:02d}"


def show_time(hm: str) -> str:
    """'16:20' -> '4:20 PM'."""
    h, m = map(int, hm.split(":"))
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def parse_date_text(text: str) -> date | None:
    """Typed date in any common form, including bare digits like 15081990."""
    t = (text or "").strip()
    if t.isdigit() and len(t) == 8:
        try:
            return date(int(t[4:]), int(t[2:4]), int(t[:2]))
        except ValueError:
            return None
    return parse_day(t)


def parse_time_text(text: str) -> str | None:
    """Typed time; 1 to 12 without AM/PM is refused as ambiguous (returns None)."""
    import re
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:. ]?(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*", (text or "").lower())
    if not m:
        return None
    ap = m.group(3).replace(".", "").upper() if m.group(3) else None
    try:
        return build_time(m.group(1), m.group(2) or "0", ap)
    except ValueError:
        return None


def make_person(born: date | str, time_hm: str, place: places.PlaceHit | None, name: str = "") -> Person:
    """Build the chart from a checked date and 24-hour 'HH:MM' (strings are parsed strictly).

    Raises ValueError with a plain message."""
    d = born if isinstance(born, date) else parse_date_text(born)
    if d is None:
        raise ValueError("Please type the date of birth like 15-08-1990.")
    if not (1800 <= d.year <= 2100):
        raise ValueError("Please check the year of birth.")
    t = time_hm if re_hm(time_hm) else parse_time_text(time_hm)
    if t is None:
        raise ValueError("Please give the time of birth with AM or PM, like 4:20 PM, or as 16:20.")
    if place is None:
        raise ValueError("Please search for the place of birth and pick it from the list.")
    local = datetime.fromisoformat(f"{d.isoformat()}T{t}")
    p = core.Place(place.name, place.lat, place.lon, place.tz)
    chart = core.natal_chart(core.Birth("app", local, p), core.Settings())
    return Person(d, t, place, (name or "").strip() or None, chart)


def re_hm(t: str) -> bool:
    """True for an already-checked 24-hour 'HH:MM' with two-digit hour."""
    return (isinstance(t, str) and len(t) == 5 and t[2] == ":" and t[:2].isdigit() and t[3:].isdigit()
            and int(t[:2]) < 24 and int(t[3:]) < 60)


# ---- guided question menu -------------------------------------------------

def categories() -> list[tuple[str, str]]:
    return [(k, c["title"]) for k, c in questions.tree()["categories"].items()]


def subtopics(cat: str) -> list[tuple[str, str]]:
    return [(k, s["title"]) for k, s in questions.tree()["categories"][cat]["subs"].items()]


def question_list(cat: str, sub: str) -> list[dict]:
    """Each item: id, q (text), ask ('event' when a date helps) and ask_text."""
    L = questions.leaves()
    return [L[q["id"]] for q in questions.tree()["categories"][cat]["subs"][sub]["questions"]]


def match_text(text: str) -> tuple[list[dict], str | None]:
    """Guided questions closest to free text (best first), or ([], message)."""
    text = (text or "").strip()
    if not text:
        return [], "Please type a question."
    if msg := questions.left_out(text):
        return [], msg
    ranked = questions.match(text)
    if not ranked:
        return [], "I could not match that. Please pick from the topics instead."
    return [leaf for _, leaf in ranked[:4]], None


def ask(person: Person, qid: str, event_text: "str | date | None" = "", asked: str | None = None,
        now: datetime | None = None) -> str:
    """Answer one guided question. event_text: optional date (interview, result) to check."""
    event = None
    if isinstance(event_text, date):
        event = datetime(event_text.year, event_text.month, event_text.day, 12, tzinfo=person.tz)
    elif event_text and event_text.strip():
        d = parse_date_text(event_text)
        if d is None:
            raise ValueError("Please type the date like 15-01-2027, or leave it empty.")
        event = datetime(d.year, d.month, d.day, 12, tzinfo=person.tz)
    r = questions.answer(person.chart, asked, asked_at=now, qid=qid, event=event)
    return r["text"]


# ---- forecasts ------------------------------------------------------------

def today(person: Person, d: date | None = None) -> str:
    d = d or datetime.now(person.tz).date()
    return writeup.day(forecast.day(person.chart, d))


def next_months(person: Person, months: int = 3, start: date | None = None) -> str:
    s = datetime.combine(start or datetime.now(person.tz).date(), datetime.min.time(), tzinfo=person.tz)
    rows = forecast.period_report(person.chart, s, s + timedelta(days=30.44 * months))
    return "\n\n".join(writeup.period(r) for r in rows) or "No change of period found."


def year_situations(person: Person, year: int) -> str:
    tl = scenes.timeline(person.chart, year, person.chart.settings)
    when = datetime(year, 7, 1, tzinfo=person.tz)
    ch = forecast.dasha_chain(person.chart, when, 2)
    line = (f"Running period in mid-{year}: {ch[0].lord} major period with {ch[1].lord} sub-period"
            f" (to {ch[1].end.astimezone(person.tz):%d %b %Y}).")
    return scenes.render_text(tl, line)


def numerology_text(person: Person) -> str:
    return numerology.reading(person.born, person.name)["text"]


# ---- structured data for the redesigned screens ---------------------------
# Everything below only reshapes the engine's own output for display. No new predictions.

AREAS = [("work", "Work", "briefcase-outline"), ("money", "Money", "cash"),
         ("relationships", "People close to you", "heart-outline"),
         ("communication", "Talks and messages", "message-text-outline"),
         ("travel", "Travel", "airplane"), ("energy", "Your energy", "lightning-bolt")]
CHECK_LABELS = {"promise": "Birth chart promise", "kp": "Sub-lord check (KP)", "dasha": "Running period (dasha)",
                "transit": "Timing (transits)", "prashna": "Moment of asking (prashna)"}
HOUSE_MEANING = {1: "self, body and image", 2: "family money, speech and food", 3: "effort, courage and short trips",
                 4: "home, mother and comforts", 5: "children, study and romance", 6: "work, rivals and health",
                 7: "partner and deals", 8: "sudden change and hidden matters", 9: "luck, elders and long trips",
                 10: "career and status", 11: "gains and friends", 12: "expenses, rest and far places"}


def tone(score: float) -> str:
    """Score 0-10 -> good / mixed / hard, for colour."""
    return "good" if score >= 5.8 else "mixed" if score >= 4.3 else "hard"


def plain(reason: str) -> tuple[str, str]:
    """Split an engine reason into a plain headline and the technical detail behind it.

    'Sun in Sagittarius (6 from Moon, 6 from Lagna) supports gains' ->
    ('Supports gains', 'Sun in Sagittarius, 6th from your Moon').
    """
    import re
    for verb in (" supports ", " brings "):
        if verb in reason:
            head, tail = reason.split(verb, 1)
            tail = (verb.strip() + " " + tail).rstrip(".")
            m = re.search(r"\((\d+) from Moon", head)
            tech = re.sub(r"\s*\([^)]*\)", "", head).strip()
            if m:
                tech += f", {_o(int(m.group(1)))} from your Moon"
            return tail[0].upper() + tail[1:], tech
    return reason.rstrip(".")[:1].upper() + reason.rstrip(".")[1:], ""


def _o(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def day_view(person: Person, d: date | None = None) -> dict:
    d = d or datetime.now(person.tz).date()
    f = forecast.day(person.chart, d)
    sc = f["scores"]
    overall = round(sum(sc.values()) / len(sc), 1)
    areas = []
    for key, label, icon in AREAS:
        areas.append({"key": key, "label": label, "icon": icon, "score": sc[key], "band": writeup.band(sc[key]),
                      "tone": tone(sc[key]),
                      "helping": [plain(r) for r in f["helping"][key]],
                      "hindering": [plain(r) for r in f["hindering"][key]]})
    pc = f["panchang"]
    return {"date": d, "overall": overall, "band": writeup.band(overall), "tone": tone(overall),
            "areas": areas, "best_hours": f["best_hours"], "caution_hours": f["caution_hours"],
            "tara": f["tara"], "nakshatra": pc["nakshatra"]["name"], "tithi": pc["tithi"]["name"],
            "paksha": pc["tithi"]["paksha"], "vara": pc["vara"], "sunrise": pc["sunrise"], "sunset": pc["sunset"],
            "text": writeup.day(f)}


def dasha_view(person: Person, when: datetime | None = None) -> dict:
    from jyotish import dasha
    when = when or datetime.now(person.tz)
    chain = forecast.dasha_chain(person.chart, when, 3)

    def row(p, level):
        total = (p.end - p.start).total_seconds()
        done = min(1.0, max(0.0, (when - p.start).total_seconds() / total)) if total else 0
        return {"level": level, "lord": p.lord, "start": p.start.astimezone(person.tz).date(),
                "end": p.end.astimezone(person.tz).date(), "progress": done}

    running = [row(p, lv) for p, lv in zip(chain, ("Major period", "Sub-period", "Sub-sub-period"))]
    subs = [dict(row(p, "Sub-period"), current=(p.start <= when < p.end)) for p in dasha.subperiods(chain[0])]
    mahas = [dict(row(p, "Major period"), current=(p.start <= when < p.end))
             for p in dasha.mahadashas(person.chart.bodies["Moon"].lon, person.chart.birth.utc,
                                       person.chart.settings.year_days)]
    return {"running": running, "subs": subs, "mahas": mahas}


_TL_CACHE: dict = {}


def _timeline(person: Person, year: int) -> dict:
    """The transit timeline for one year, worked out once per chart and kept."""
    key = (id(person.chart), year)
    if key not in _TL_CACHE:
        if len(_TL_CACHE) > 12:
            _TL_CACHE.clear()
        _TL_CACHE[key] = scenes.timeline(person.chart, year, person.chart.settings)
    return _TL_CACHE[key]


def _local(person: Person, t) -> date:
    return t.astimezone(person.tz).date() if hasattr(t, "astimezone") else _d(str(t))


def stretches(person: Person, first: int, last: int) -> list[dict]:
    """Transit windows across several years, with their real start and end dates.

    The yearly timeline cuts every window at 1 January; windows that carry on into the next
    year are joined back together here, so a card can say 31 Oct 2026 – 2 Jun 2027.
    """
    rows = []
    for y in range(first, last + 1):
        tl = _timeline(person, y)
        for i in tl["items"] + tl["all_year"]:
            rows.append({"start": _local(person, i["start"]), "end": _local(person, i["end"]),
                         "planet": i["planet"], "house": i["house"], "area": HOUSE_MEANING.get(i["house"], ""),
                         "scenes": list(i["scenes"]), "care": i.get("care"), "note": i.get("note"),
                         "good": bool(i.get("good")), "reason": i.get("reason", ""), "src": i.get("src", "")})
    rows.sort(key=lambda r: (r["planet"], r["house"], r["start"]))
    out: list[dict] = []
    for r in rows:
        prev = out[-1] if out else None
        if (prev and prev["planet"] == r["planet"] and prev["house"] == r["house"]
                and prev["scenes"] == r["scenes"] and r["start"] <= prev["end"] + timedelta(days=1)):
            prev["end"] = max(prev["end"], r["end"])
        else:
            out.append(dict(r))
    for r in out:
        r["start_open"] = r["start"] <= date(first, 1, 1)
        r["end_open"] = r["end"] >= date(last + 1, 1, 1)
    out.sort(key=lambda r: r["start"])
    return out


def span_text(it: dict) -> str:
    """Dates for a card, always with the year; says so when a window runs past what was worked out."""
    a = f"before {it['start']:%Y}" if it.get("start_open") else f"{it['start']:%d %b %Y}"
    if it.get("end_open"):
        return f"From {a}, running past {it['end'].year - 1}"
    return f"{a[0].upper()}{a[1:]} – {it['end']:%d %b %Y}"


def home_view(person: Person, now: datetime | None = None) -> dict:
    now = now or datetime.now(person.tz)
    today = now.date()
    rows = stretches(person, now.year - 1, now.year + 1)
    running = sorted((r for r in rows if r["start"] <= today <= r["end"]), key=lambda r: r["end"])
    coming = [r for r in rows if r["start"] > today]
    return {"day": day_view(person, today), "dasha": dasha_view(person, now)["running"][:2],
            "now": running[:3], "coming": coming[:3]}


def year_view(person: Person, year: int) -> dict:
    tl = _timeline(person, year)

    def item(i):
        s, e = _local(person, i["start"]), _local(person, i["end"])
        if e > date(year, 12, 31):
            e = date(year, 12, 31)
        return {"start": s, "end": e, "planet": i["planet"], "house": i["house"],
                "area": HOUSE_MEANING.get(i["house"], ""), "scenes": list(i["scenes"]), "care": i.get("care"),
                "note": i.get("note"), "good": bool(i.get("good")), "reason": i.get("reason", ""),
                "src": i.get("src", "")}

    when = datetime(year, 7, 1, tzinfo=person.tz)
    ch = forecast.dasha_chain(person.chart, when, 2)
    return {"year": year, "all_year": [item(i) for i in tl["all_year"]], "items": [item(i) for i in tl["items"]],
            "dasha": f"{ch[0].lord} major period with {ch[1].lord} sub-period "
                     f"(to {ch[1].end.astimezone(person.tz):%d %b %Y})"}


def periods_view(person: Person, months: int = 3, start: date | None = None) -> list[dict]:
    s = datetime.combine(start or datetime.now(person.tz).date(), datetime.min.time(), tzinfo=person.tz)
    out = []
    for r in forecast.period_report(person.chart, s, s + timedelta(days=30.44 * months)):
        sc = r["scores"]
        best, worst = max(sc, key=sc.get), min(sc, key=sc.get)
        lab = {k: (l, ic) for k, l, ic in AREAS}
        opened = r.get("opened_by") or ""
        out.append({"start": _d(r["start"]), "end": _d(r["end"]), "days": r["days"],
                    "opened_by": opened.replace(" enters ", " moves into "), "dasha": r["dasha"],
                    "best": {"label": lab[best][0], "icon": lab[best][1], "score": sc[best], "tone": tone(sc[best]),
                             "reasons": [plain(x) for x in r["helping"][best]]},
                    "worst": {"label": lab[worst][0], "icon": lab[worst][1], "score": sc[worst],
                              "tone": tone(sc[worst]), "reasons": [plain(x) for x in r["hindering"][worst]]},
                    "scores": [(lab[k][0], lab[k][1], sc[k], tone(sc[k])) for k, _, _ in AREAS]})
    return out


def ask_view(person: Person, qid: str, event: "str | date | None" = None, asked: str | None = None,
             now: datetime | None = None) -> dict:
    """The answer as parts for cards: verdict, window, and each check in plain words."""
    ev = None
    if isinstance(event, date):
        ev = datetime(event.year, event.month, event.day, 12, tzinfo=person.tz)
    elif event and str(event).strip():
        d = parse_date_text(str(event))
        if d is None:
            raise ValueError("Please type the date like 15-01-2027, or leave it empty.")
        ev = datetime(d.year, d.month, d.day, 12, tzinfo=person.tz)
    r = questions.answer(person.chart, asked, asked_at=now, qid=qid, event=ev)
    if not r.get("topic"):
        return {"text": r["text"], "plain_only": True}
    leaf = questions.leaves()[qid]
    lines = r["text"].split("\n")
    verdict = next((ln.split(":", 1)[1].strip() for ln in lines if ln.startswith(("Verdict:", "Answer:"))), "")
    say = verdict.split(". ", 1)[1] if ". " in verdict and verdict.startswith(("favourable", "mixed", "unfav")) \
        else verdict
    return {"question": r["question"], "path": f"{leaf['cat_title']} › {leaf['sub_title']}", "kind": r["kind"],
            "band": r["band"], "say": say.rstrip("."), "window": r["window"], "score": r["score"],
            "checks": [{"key": k, "label": CHECK_LABELS[k], "score": v["score"], "text": v["text"]}
                       for k, v in r["checks"].items()],
            "note": leaf.get("note"), "event": ev.date() if ev else None, "text": r["text"]}


VARGA_TITLES = None


def vargas_list() -> list[tuple[str, str]]:
    from jyotish import vargas
    return [(k, v[1]) for k, v in vargas.VARGAS.items()]


def chart_view(person: Person, code: str = "D1") -> dict:
    from jyotish import vargas
    from jyotish.constants import SIGNS
    v = vargas.varga_chart(person.chart, code)
    retro = {n for n, b in person.chart.bodies.items() if b.speed < 0 and n not in ("Rahu", "Ketu")}
    return {"code": code, "title": dict(vargas_list())[code], "lagna": v.pop("Lagna"), "signs": v,
            "retro": retro, "sign_names": SIGNS}


def planets_view(person: Person) -> dict:
    return forecast.natal_summary(person.chart)


def panchang_view(person: Person, d: date | None = None) -> dict:
    from jyotish import panchang
    d = d or datetime.now(person.tz).date()
    pc = panchang.panchang(d, person.chart.birth.place, person.chart.settings)
    pc.pop("_jd", None)
    return pc


def numerology_view(person: Person) -> dict:
    r = numerology.reading(person.born, person.name)
    return {"mulank": r["mulank"], "bhagyank": r["bhagyank"], "name": r.get("name"), "missing": r.get("missing", []),
            "repeated": r.get("repeated", []), "counts": r.get("counts", {}), "lucky_ages": r.get("lucky_ages", []),
            "lines": [ln for ln in r["text"].split("\n") if ln.strip()], "text": r["text"]}


# ---- transit cards: one card per stretch between sign changes -----------------
# A card opens whenever any planet (Moon aside: it changes sign every 2.5 days) moves to a new sign.
# It shows where all nine planets stand, what the move brings, and how the whole sky together
# touches each life area. Readings come from rules/scenes.yaml (cited) and classical aspects.

LIFE_AREAS = [  # (label, icon, houses from the Moon, what the houses mean here)
    ("Career", "briefcase-outline", [10, 6], "work, role and boss"),
    ("Money from job", "cash", [10, 11, 2], "salary, increments, savings"),
    ("Money from business", "chart-timeline", [7, 11, 3], "clients, deals, own effort"),
    ("Health", "heart-outline", [1, 6, 8], "body, energy, care points"),
    ("Family", "home", [4, 2], "home, parents, family talk"),
    ("Relationships", "message-text-outline", [7, 5], "partner, love, close friends"),
    ("Property", "pin", [4, 11], "land, house, vehicle"),
]
BIG = ("Jupiter", "Saturn", "Rahu", "Ketu", "Mars")
WEIGHT = {"Saturn": 3, "Jupiter": 3, "Rahu": 2.5, "Ketu": 2.5, "Mars": 2, "Sun": 1, "Venus": 1, "Mercury": 1}
ASPECT_WORD = {"Jupiter": ("protects and supports", 0.8), "Saturn": ("adds pressure, delay and discipline", -0.8),
               "Mars": ("adds heat, speed and friction", -0.5), "Rahu": ("stirs restless wants", -0.3),
               "Ketu": ("brings detachment", -0.2)}
EVENT_WORD = {"station_retro": "turns retrograde (slows down and revisits)",
              "station_direct": "turns direct again (things move forward)",
              "combust_start": "goes close to the Sun (its results go quiet)",
              "combust_end": "comes out from the Sun (its results return)"}


def _scene_entry(planet: str, house: int) -> dict | None:
    return scenes.rules()["planets"].get(planet, {}).get(house)


_GOCHAR: dict = {}


def _gochar_text(house: int, good: bool) -> str:
    if not _GOCHAR:
        from jyotish import rulefile
        _GOCHAR.update(rulefile.load(forecast.RULES_DIR / "gochar.yaml"))
    return ("supports " + _GOCHAR["house_good"][house]) if good else ("brings " + _GOCHAR["house_hard"][house])


def _area_reading(placements: dict[str, dict], moved: str | None) -> list[dict]:
    from jyotish import aspects
    out = []
    for label, icon, houses, means in LIFE_AREAS:
        main = houses[0]
        lines, score = [], 0.0
        sitting = sorted(((p, pl) for p, pl in placements.items() if pl["from_moon"] in houses),
                         key=lambda x: (x[0] != moved, -WEIGHT.get(x[0], 1)))
        for p, pl in sitting:
            e = _scene_entry(p, pl["from_moon"])
            good = e["good"] if e else pl["gochar"] == "good"
            w = WEIGHT.get(p, 1)
            score += 0 if good == "mixed" else w if good else -w
            what = e["scenes"][0] if e else _gochar_text(pl["from_moon"], good)
            lines.append({"planet": p, "good": good,
                          "text": f"{p} in your {_o(pl['from_moon'])}: {what}",
                          "src": (e or {}).get("src", "gochar")})
        for p in ("Jupiter", "Saturn", "Mars", "Rahu", "Ketu"):
            pl = placements.get(p)
            if not pl or pl["from_moon"] in houses:
                continue
            hit = [h for h in houses if (h - pl["from_moon"]) % 12 + 1 in aspects.aspect_houses(p)]
            if main in hit:
                word, w = ASPECT_WORD[p]
                score += w * WEIGHT[p] / 2
                lines.append({"planet": p, "good": w > 0, "src": "BPHS 26",
                              "text": f"{p} looks at your {_o(main)} from your {_o(pl['from_moon'])}: {word}"})
        t = "good" if score >= 1 else "hard" if score <= -1 else "mixed"
        word = {"good": "Supportive", "mixed": "Mixed", "hard": "Needs care"}[t]
        if not lines:
            word = "Steady"
            lines.append({"planet": None, "good": True, "src": "",
                          "text": "No planet sits here or looks at it now, so this area runs as usual"})
        out.append({"label": label, "icon": icon, "means": means, "tone": t, "word": word,
                    "score": round(score, 1), "lines": lines[:3]})
    return out


def transit_cards(person: Person, start: date, end: date, big_only: bool = False) -> list[dict]:
    """Cards from start to end. big_only: open a card only when Jupiter, Saturn, Rahu, Ketu or Mars
    moves; the faster changes inside are listed on that card."""
    import re
    s = datetime.combine(start, datetime.min.time(), tzinfo=person.tz)
    e = datetime.combine(end, datetime.min.time(), tzinfo=person.tz)
    rows = forecast.period_report(person.chart, s, e)
    cards, prev = [], None
    for r in rows:
        pls = {pl["planet"]: pl for pl in r["placements"]}
        m = re.match(r"(\w+) enters (\w+)( \(retrograde\))?", r["opened_by"] or "")
        moved, to, retro = (m.group(1), m.group(2), bool(m.group(3))) if m else (None, None, False)
        frm = prev[moved]["sign"] if prev and moved and moved in prev else None
        prev = pls
        sd, ed = _d(r["start"]), _d(r["end"])
        events = [f"{ev['planet']} {EVENT_WORD.get(ev['event'], ev['event'].replace('_', ' '))} on "
                  f"{_d(ev['when']):%d %b}" for ev in r["events_inside"] if ev.get("event") in EVENT_WORD]
        if big_only and cards and (moved not in BIG):
            c = cards[-1]
            c["end"] = ed
            c["days"] = round(c["days"] + r["days"], 1)
            if moved:
                c["inside"].append(f"{moved} moves into {to} on {sd:%d %b}")
            c["inside"] += events
            continue
        entry = _scene_entry(moved, pls[moved]["from_moon"]) if moved and moved in pls else None
        grid = [{"planet": p, "sign": pl["sign"], "house": pl["from_moon"], "lagna_house": pl["from_lagna"],
                 "retro": pl["retro"], "combust": pl["combust"],
                 "tone": "good" if pl["gochar"] == "good" else "mixed" if pl["gochar"] == "blocked" else "hard",
                 "until": _d(pl["in_sign_until"]), "moved": p == moved}
                for p, pl in pls.items()]
        together = [x.replace(" with ", " and ") + " share a sign" for x in r["transit_conjunctions"]]
        start_view = []
        if not moved:
            # The opening card has no single mover: say what the slow planets are doing now.
            for p in ("Saturn", "Jupiter", "Rahu"):
                if p in pls and (se := _scene_entry(p, pls[p]["from_moon"])):
                    start_view.append(f"{p} in your {_o(pls[p]['from_moon'])}: {se['scenes'][0]}")
        cards.append({
            "start": sd, "end": ed, "days": r["days"], "moved": moved, "from": frm, "to": to, "retro": retro,
            "house": pls[moved]["from_moon"] if moved in pls else None,
            "area": HOUSE_MEANING.get(pls[moved]["from_moon"], "") if moved in pls else "",
            "expect": list(entry["scenes"]) if entry else start_view,
            "care": (entry or {}).get("care"), "note": (entry or {}).get("note"),
            "good": (entry or {}).get("good"), "src": (entry or {}).get("src", ""),
            "grid": grid, "areas": _area_reading(pls, moved), "together": together,
            "inside": events, "dasha": r["dasha"]})
    if len(cards) > 1 and cards[0]["moved"] is None and (cards[1]["start"] - cards[0]["start"]).days <= 1:
        # A planet changes sign within a day of the start: no need for a near-empty first card.
        cards[1]["start"] = cards[0]["start"]
        cards[1]["days"] = round(cards[1]["days"] + cards[0]["days"], 1)
        cards[1]["inside"] = cards[0]["inside"] + cards[1]["inside"]
        cards.pop(0)
    return cards


# ---------------------------------------------------------------- shared readings (jyotish/report.py)

def lagna_report_view(person: Person) -> dict:
    from jyotish import report
    return report.lagna_report(person.chart)


def personality_view(person: Person) -> dict:
    """Mulank x Moon sign x rising sign from this chart (same signs as the lagna report)."""
    from jyotish import personality
    return personality.for_chart(person.chart, person.born)


def personality_quick_view(born: date, moon: str, lagna: str | None = None, moon_nak: str | None = None) -> dict:
    """The quick page: date of birth and Moon sign, rising sign and Moon's nakshatra if known; no chart is built."""
    from jyotish import personality
    return personality.quick(born, moon, lagna, moon_nak=moon_nak)


def nakshatras_in_sign(sign: str) -> list[str]:
    from jyotish import body
    return body.nakshatras_in_sign(sign)


def personality_angles() -> dict[str, str]:
    from jyotish import personality
    return personality.rules()["angles"]


def sign_names() -> list[tuple[str, str]]:
    """(English, Sanskrit) for the 12 signs, in order."""
    from jyotish.constants import SIGNS, SIGNS_SA
    return list(zip(SIGNS, SIGNS_SA))


def doshas_view(person: Person) -> list[dict]:
    from jyotish import report
    return report.doshas(person.chart, datetime.now(person.tz))


def yogas_view(person: Person) -> list[dict]:
    from jyotish import report
    return report.yoga_report(person.chart, datetime.now(person.tz))


def varga_reading_view(person: Person, code: str) -> dict:
    from jyotish import report
    return report.varga_reading(person.chart, code)


def period_view(person: Person, lords: list[str], now: datetime | None = None) -> dict:
    """One period (major, sub or sub-sub) explained from this chart, with the next level down."""
    from jyotish import dasha, report
    now = now or datetime.now(person.tz)
    chain = report.chain_for(person.chart, lords)
    p = chain[-1]
    rd = report.period_reading(person.chart, lords)
    subs = []
    if len(lords) < 3:
        subs = [{"lord": s.lord, "start": s.start.astimezone(person.tz).date(),
                 "end": s.end.astimezone(person.tz).date(), "current": s.start <= now < s.end}
                for s in dasha.subperiods(p)]
    level = ("Major period", "Sub-period", "Sub-sub-period")[len(lords) - 1]
    return dict(rd, level=level, start=p.start.astimezone(person.tz).date(), end=p.end.astimezone(person.tz).date(),
                current=p.start <= now < p.end, subs=subs)


def report_facts_line(f: dict) -> str:
    from jyotish import report
    return report.facts_line(f)
