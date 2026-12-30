# Astro engine

A Vedic astrology calculation and forecast engine in Python. Built on the Swiss
Ephemeris (pyswisseph) under its AGPL licence; this repository is published under the
AGPL too (see NOTICE.md). A closed-source or paid release would need the Swiss Ephemeris
Professional License instead.

Every forecast line comes from a rule in `rules/`, with its source named.
Forecasts are guidance for reflection, not certainty.

## Setup

```bash
python3 -m venv ~/astro-venv
~/astro-venv/bin/pip install pyswisseph pyyaml pytest
```

Birth details go in `~/.astro/profiles.yaml` (outside this folder), in the same
shape as `samples/sample.yaml`.

## Commands

```bash
PY=~/astro-venv/bin/python
$PY cli.py chart --profile me                 # natal chart, dignity, houses owned, aspects
$PY cli.py vargas --profile me                # D1 to D60
$PY cli.py day --profile me --date tomorrow --format text
$PY cli.py week --profile me                  # daily scores for 7 days
$PY cli.py month --profile me                 # daily scores for 30 days
$PY cli.py periods --profile me --months 12 --format text   # transit periods, one ingress to the next
$PY cli.py outlook --profile me --years 10    # antardashas, Jupiter/Saturn/Rahu changes, Saturn phases
$PY cli.py dasha --profile me --depth 3       # running 5-level chain + upcoming periods
$PY cli.py panchang --profile me --date 2026-12-20
$PY cli.py sadesati --profile me
$PY cli.py ashtakavarga --profile me
$PY cli.py svg --profile me --style south --varga D9 --out chart.svg
$PY cli.py shadbala | yogas | lalkitab | tradition | hora --profile me
$PY cli.py year --profile me                  # month-by-month for 12 months
$PY cli.py years --profile me --years 5       # year-by-year
$PY cli.py prashna --profile me --topic children   # question chart for now
$PY cli.py yogini --profile me --years 10     # Yogini dasha
$PY cli.py chara --profile me [--bphs-adjust] # Jaimini Chara dasha (K.N. Rao; BPHS +1/-1 optional)
$PY cli.py kp --profile me                    # KP star/sub/sub-sub lords, Placidus cusps, significators
$PY cli.py rp --profile me                    # KP ruling planets right now
$PY cli.py writeup --profile me --what day|periods|year|dasha   # plain-language text from the engine's reasons
$PY cli.py journal-template --profile me --days 31 --out journal.csv
$PY cli.py journal-compare --journal journal.csv
$PY cli.py reading --profile me --format text   # house-by-house reading (teaching method + classical)
$PY cli.py compare --profile me               # values to check against other software
$PY cli.py personality --profile me --format text   # Mulank x Moon sign x lagna personality
$PY cli.py personality --mulank 3 --moon Leo --lagna Virgo --format text   # any mix, no chart needed
$PY cli.py personality-matrix --out personality_matrix.csv   # all 1,296 mixes for review
$PY -m pytest -q tests
```

## What is built (v0.4, 19 Dec 2026)

| Module | Contents |
| --- | --- |
| `core.py` | Sidereal positions (Lahiri default; Raman, KP, True Chitra, Yukteshwar), mean/true node, ascendant, IANA time zones |
| `vargas.py` | Shodashavarga D1, D2, D3, D4, D7, D9, D10, D12, D16, D20, D24, D27, D30, D40, D45, D60 |
| `aspects.py` | Graha drishti incl. Mars 4/8, Jupiter 5/9, Saturn 3/10, Rahu/Ketu 5/9 (switchable); Jaimini rashi drishti |
| `dasha.py` | Vimshottari to 5 levels (Maha, Antar, Pratyantar, Sookshma, Prana) |
| `panchang.py` | Sunrise/sunset, tithi, vara, nakshatra, yoga, karana with end times, Rahu kaal, Yamaganda, Gulika kaal, 24 horas |
| `ashtakavarga.py` | BAV for 7 planets and SAV (checks to 337) |
| `transits.py` | Ingress, retro/direct stations, combustion, transit periods, sign stay windows, Sade Sati and Dhaiya |
| `forecast.py` | Gochar from Moon with Vedha, Ashtakavarga strength, Tara bala, Chandrashtama, dasha-lord weighting, Sade Sati; day, week, month, period and 10-year views |
| `chart_svg.py` | North Indian and South Indian chart drawings for any varga |
| `shadbala.py` | Shadbala: Sthana, Dig, Kala, Chesta, Naisargika, Drik bala vs BPHS requirements (simplified parts listed in its output) |
| `yogas.py` | ~25 yogas: Pancha Mahapurusha, Gajakesari, lunar and solar yogas, Raja, Dhana, Viparita, Parivartana, Neecha Bhanga, Kala Sarpa (labelled modern) and more, each with source |
| `lalkitab.py` | Lal Kitab fixed-sign chart and pakka ghar check |
| `tradition.py` | Cited-rule-only module; Prasna Marga XVIII 60-61 for question charts; no birth-chart rule yet |
| `forecast.aggregate` | Year view by month and 5/10-year view by year, from transit periods |
| `dashas_extra.py` | Yogini dasha (8 yoginis, 36 years); Jaimini Chara dasha, K.N. Rao method with optional BPHS exaltation adjustment |
| `kp.py` | KP: Krishnamurti ayanamsa, Placidus cusps, true node; star, sub and sub-sub lords; 4-level significators; ruling planets |
| `writeup.py` | Plain-language write-ups that only restate the engine's computed facts and cited reasons |
| `reading.py` | House-by-house reading: sign, ruler, where the ruler sits, degree strength (teaching version and BPHS Baladi avastha), occupants. Rules in `rules/reading_method.yaml`, each with video and timestamp |
| `journal.py` | Hand-filled journal template and engine-vs-you comparison (gap, same side of 5, correlation) |

## Not built yet

- Yuddha bala, seeghrochcha chesta bala
- KP 1-249 horary numbers; Chara dasha checks against JHora
- Lal Kitab varshphal, rin, sleeping planets and remedies (need the 1952 text as source)
- Birth-chart rules for Brahma Rakshasa and Nakshatra Yakshini (no cited source found yet)
- Score tuning from the journal (needs a month of entries)
- Later teaching videos (12 houses in detail, money house) not yet read

## Verse checks

- Gochar (rules/gochar.yaml): Phaladeepika ch. 26 sl. 2 and 3-8 matched house by house on 19 Dec 2026
  against an OCR copy of the Sastri translation. All seven planets matched. Rahu and Ketu were
  corrected to the Sun's houses (3, 6, 10, 11), as sl. 2 says.

## Accuracy notes

- No ephemeris files are installed, so Swiss Ephemeris uses its built-in Moshier
  model. Astrodienst says 1200-2400 CE needs no extra files.
- A 1-minute birth-time error moves dasha dates by up to about 5 days.

## v0.13 additions (19 Dec 2026)
- `scenes --year 2027`: dated list of likely everyday situations, window by window, from transits counted from the
  natal Moon sign (rules/scenes.yaml; teaching source V49 = 2027 yearly forecast video). No charts, no sign lists.
- `ask --question "..."`: answers a question with no AI. Fixed topics (job, promotion, business, marriage, property,
  vehicle, abroad, money, education, dispute, travel) matched by keywords; verdict band, likely window and five cited
  reasons (natal promise, KP cusp sub-lord, running dasha, Saturn-Jupiter double transit, question-moment chart).
  Birth details can be typed each time: `--dob 1990-01-01 --tob 10:00 --lat 12.97 --lon 77.59 --tz Asia/Kolkata`.
- `numerology`: mulank, bhagyank, milestone ages, Lo Shu grid (rules/numerology.yaml).

## v0.14 additions (19 Dec 2026)
- **Guided questions** (`rules/question_tree.yaml`, `jyotish/questions.py`): 14 main topics, 32 subtopics,
  112 guided questions. Each question has its own houses (give / deny), karakas, follow-up and source
  (KP horary house groups or BPHS house meanings). Questions about another person count houses from
  that person's house (child 5th, spouse 7th, father 9th ...). Free text is matched to the closest
  guided question; "when" questions return a timing window.
- **Follow-up date**: give the interview, hearing or result date and the transit check looks at that
  day (Saturn-Jupiter on the house, Moon's transit from the natal Moon) instead of scanning 18 months.
- **Session menu**: `python cli.py session` asks date, time and place of birth, then shows topics >
  subtopics > questions, asks the follow-up and prints the answer. `python cli.py questions` lists all.
- **Place lookup** (`jyotish/places.py`, `data/places.tsv.gz`): about 235,000 towns from GeoNames
  (CC BY 4.0), offline, with time zone. `--place "Udupi"` or `--place "Puttur, Karnataka"`.
- **Verdict tuning**: favourable now needs a total of 2.5 or more, the chart promising it and a linked
  running period; tested on 3,000 sample questions: about 25% favourable, 46% mixed, 29% unfavourable,
  and every main topic between 19% and 31% favourable.
- **Left out on purpose**: pregnancy, serious illness, death and gambling questions get a fixed reply.
- **Numerology**: name number with his Chaldean method and name-correction rules (OG1), Lo Shu grid per
  his video (L1) with planes, and one-letter spelling options that meet all his rules.
