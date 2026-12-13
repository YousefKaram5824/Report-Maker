"""Load optional declarative fragments while rejecting unsafe/spec-breaking overrides."""
import json
from pathlib import Path

ALLOWED_FRAGMENTS = {"header", "footer", "continuation", "noData"}
ALLOWED_KEYS = {"x", "y", "width", "height", "textEn", "textAr"}


def load_fragment_overrides(directory=None):
    root = Path(directory) if directory else Path(__file__).with_name("fragments")
    result = {}
    for name in ALLOWED_FRAGMENTS:
        path = root / (name + ".json")
        if not path.is_file():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError("Invalid fragment override: %s" % name) from exc
        if not isinstance(value, dict) or set(value) - ALLOWED_KEYS:
            raise ValueError("Fragment override rejected: FRAGMENT_SCHEMA")
        for key in ("x", "y", "width", "height"):
            if key in value and (not isinstance(value[key], int) or value[key] < 0 or value[key] > 10000):
                raise ValueError("Fragment override rejected: FRAGMENT_BOUNDS")
        if "width" in value and value["width"] == 0:
            raise ValueError("Fragment override rejected: FRAGMENT_BOUNDS")
        result[name] = value
    return result
