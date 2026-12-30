"""Write data/places.sqlite from data/places.tsv.gz (run by the build; see jyotish/places.py)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jyotish import places  # noqa: E402

t = time.time()
places.build_db(places.DB)
print(places.DB, places.DB.stat().st_size, f"{time.time() - t:.1f}s")
