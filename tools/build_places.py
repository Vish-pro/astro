"""Build data/places.tsv.gz, the offline birth-place gazetteer.

Source: GeoNames city list (towns of 5,000+ people worldwide) as shipped in the
geonamescache package. GeoNames data is CC BY 4.0 (geonames.org); keep this credit.
Run once: python tools/build_places.py   (needs: pip install geonamescache)
"""
import gzip, unicodedata
from pathlib import Path
import geonamescache


def ascii_fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().strip()


def main() -> None:
    gc = geonamescache.GeonamesCache(min_city_population=500)
    out = Path(__file__).resolve().parents[1] / "data" / "places.tsv.gz"
    rows = []
    for c in gc.get_cities().values():
        # Keep plain-Latin alternate spellings (Mangalore, Bombay, New York ...), skip other scripts.
        alts = {a.strip() for a in c.get("alternatenames", []) if a and a.isascii() and len(a.strip()) <= 30}
        alts = sorted(a for a in alts if a and "\t" not in a and a.lower() != ascii_fold(c["name"]).lower())
        rows.append("\t".join([c["name"], ascii_fold(c["name"]), "|".join(alts), f'{c["latitude"]:.5f}',
                               f'{c["longitude"]:.5f}', c["timezone"], c["countrycode"], c.get("admin1code") or "",
                               str(c["population"])]))
    with gzip.open(out, "wt", encoding="utf-8") as f:
        f.write("# GeoNames (geonames.org), CC BY 4.0. name\tascii\talts\tlat\tlon\ttz\tcc\tadmin1\tpop\n")
        f.write("\n".join(rows) + "\n")
    print(len(rows), out, out.stat().st_size)


if __name__ == "__main__":
    main()
