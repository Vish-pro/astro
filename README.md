# Astro

A Vedic astrology app for Android, built on a rule-based engine. Type the date, time
and place of birth; the charts are built behind the scenes. Then ask a question from
the guided menu (14 topics, 112 questions) or read dated situations for the year.

- No AI and no internet: every answer comes from the rules in `rules/`, each with its source.
- Birth details stay in memory while the app is open. Nothing is saved or sent.
- Answers are likelihoods from chart rules, not certainties.

## Download

Latest APK: https://github.com/Vish-pro/astro/releases/latest/download/astro.apk

Open the link on the phone, download, and tap the file to install. Android asks once to
allow installs from your browser or file manager.

## What the app does

| Screen | What you get |
| --- | --- |
| Ask a question | Topic, then subtopic, then question; a date (interview, result) when it helps. Verdict, likely window and the reasons. |
| Type your own question | Matched to the closest guided question; you confirm which one. |
| Today | How the day reads, better hours, hours to keep for routine work. |
| Next 3 months | Period by period, from one planet's sign change to the next. |
| Year situations | Dated situations window by window, from transits counted from the Moon. |
| Numerology | Day number, full-date number and, with a name, the name number. |

## How it is built

- `jyotish/`, `rules/`, `data/`: the engine (Python, Swiss Ephemeris). See `ENGINE.md` for the desktop commands.
- `appcore.py`: plain-Python glue the screens call (tested in `tests/test_appcore.py`).
- `main.py`: the Android screens, written with Kivy.
- `buildozer.spec`, `recipes/`: Android packaging with python-for-android; `recipes/pyswisseph`
  builds the Swiss Ephemeris for the phone.
- `.github/workflows/android.yml`: runs the tests, builds the APK and publishes a release on every push to `main`.

Signing with a fixed key, so updates install over the old version: see `docs/SIGNING.md`.

## Licence and credits

See `LICENSE` (GNU AGPL v3) and `NOTICE.md`.
