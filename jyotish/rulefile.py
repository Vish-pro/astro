"""One place to read rule files, read once per run.

YAML is the source. Parsing it with the pure-Python reader takes seconds on a phone, so the
build also writes a ready-parsed copy (rules/_parsed/<name>.pickle, made by
tools/compile_rules.py at build time, never committed) that carries the SHA-1 of the YAML it came
from. Pickle keeps number keys and dates as they are, which JSON would turn into strings. The copy is used only when that hash still matches,
so an edited rule file is never shadowed by a stale copy.
"""
from __future__ import annotations

import hashlib
import pickle
from functools import lru_cache
from pathlib import Path

import yaml

try:  # the C reader where the platform has it
    _Loader = yaml.CSafeLoader
except AttributeError:  # pragma: no cover - depends on the build
    _Loader = yaml.SafeLoader


def _json_path(path: Path) -> Path:
    return path.parent / "_parsed" / (path.stem + ".pickle")


@lru_cache(maxsize=None)
def load(path: str | Path):
    """Parsed contents of a rule file. Callers must not change what they get back."""
    path = Path(path)
    raw = path.read_bytes()
    sha = hashlib.sha1(raw).hexdigest()
    jp = _json_path(path)
    if jp.exists():
        try:
            doc = pickle.loads(jp.read_bytes())
            if doc.get("sha1") == sha:
                return doc["data"]
        except Exception:  # a broken copy just means reading the YAML
            pass
    return yaml.load(raw.decode("utf-8"), Loader=_Loader)


def compile_to_json(path: Path) -> Path:
    raw = path.read_bytes()
    data = yaml.load(raw.decode("utf-8"), Loader=_Loader)
    jp = _json_path(path)
    jp.parent.mkdir(exist_ok=True)
    jp.write_bytes(pickle.dumps({"sha1": hashlib.sha1(raw).hexdigest(), "data": data}, protocol=4))
    return jp
