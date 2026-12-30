"""Write the JSON copies of every rule file (run by the build; see jyotish/rulefile.py)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from jyotish import rulefile  # noqa: E402

for p in sorted((ROOT / "rules").glob("*.yaml")):
    print(rulefile.compile_to_json(p).relative_to(ROOT))
