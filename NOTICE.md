# Notices

## This project

Licensed under the GNU Affero General Public License v3 (see `LICENSE`), because it
includes and links the Swiss Ephemeris under its AGPL option.

## Swiss Ephemeris

Planetary positions come from the Swiss Ephemeris by Astrodienst AG, Zurich
(https://www.astro.com/swisseph/), through pyswisseph by Stanislas Marquis
(https://github.com/astrorigin/pyswisseph). Both are used under the GNU AGPL v3.
The app uses the built-in Moshier ephemeris (no ephemeris data files).

A closed-source, paid or store release that does not publish its full source under the
AGPL would need the Swiss Ephemeris Professional License from Astrodienst instead.

## Place names

`data/places.tsv.gz` is built from GeoNames (https://www.geonames.org/), licensed under
Creative Commons Attribution 4.0, as packaged in geonamescache. Built by `tools/build_places.py`.

## Rules

The rules in `rules/` are written in the project's own words. Classical rules name their
text (for example BPHS, Phaladeepika, Prasna Marga). Rules learned from public teaching
videos by Astro Arun Pandit name the video and timestamp they come from. This project is
not affiliated with or endorsed by any of these authors.

## Icons

`assets/fonts/mdi.ttf` is the Material Design Icons font by Pictogrammers
(https://pictogrammers.com/library/mdi/), Apache License 2.0, as shipped with KivyMD.
Planet symbols use the DejaVu Sans font that ships with Kivy.

## Libraries in the app

Python (PSF licence), Kivy (MIT), PyYAML (MIT), tzdata (Apache 2.0), python-for-android (MIT).
