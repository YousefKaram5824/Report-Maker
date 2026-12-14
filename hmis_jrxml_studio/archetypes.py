"""Field-safe report archetype loading and slot matching."""

import json
from pathlib import Path
import re

ARCHETYPE_DIR = Path(__file__).with_name("archetypes")


def list_archetypes(directory=None):
    root = Path(directory) if directory else ARCHETYPE_DIR
    result = []
    for path in sorted(root.glob("*.json")):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict) and value.get("id"):
                result.append(value)
        except (OSError, ValueError):
            continue
    return result


def apply_archetype(archetype_id, fields, current=None, directory=None, matcher=None):
    archetype = next(
        (x for x in list_archetypes(directory) if x.get("id") == archetype_id), None
    )
    if archetype is None:
        raise ValueError("Archetype not found")
    declared = [
        str(x.get("name", "")) for x in fields if isinstance(x, dict) and x.get("name")
    ]
    available = {x.casefold(): x for x in declared}
    config = dict(current or {})
    config["orientation"] = archetype.get("orientation", "Portrait")
    config["groups"] = []
    config["filters"] = []
    config["columns"] = []
    config.setdefault("parameters", [])
    matched, unmatched = {}, []
    for slot in archetype.get("slots", []):
        name = slot.get("name", "")
        patterns = slot.get("patterns", [])
        field = None
        if matcher:
            query = " ".join([name, slot.get("labelEn", ""), *patterns])
            ranked = matcher(query, {"fields": fields}, None)
            field = next(
                (
                    available[item.get("name", "").casefold()]
                    for item in ranked
                    if item.get("score", 0) > 0
                    and item.get("name", "").casefold() in available
                ),
                None,
            )
        if not field:
            field = next(
                (
                    available[key.casefold()]
                    for key in available
                    if any(re.search(pattern, key, re.I) for pattern in patterns)
                ),
                None,
            )
        if not field:
            unmatched.append(name)
            continue
        matched[name] = field
        if slot.get("kind") == "column":
            config["columns"].append(
                {
                    "field": field,
                    "headerEn": slot.get("labelEn", field),
                    "headerAr": slot.get("labelAr", slot.get("labelEn", field)),
                    "width": 80,
                    "format": slot.get("format", "text"),
                    "isNumeric": slot.get("format") in ("money", "number"),
                }
            )
        elif slot.get("kind") == "group":
            config["groups"].append(
                {
                    "name": "GRP_%d" % (len(config["groups"]) + 1),
                    "codeField": field,
                    "nameFieldEn": field,
                    "nameFieldAr": field,
                    "labelEn": slot.get("labelEn", field),
                    "labelAr": slot.get("labelAr", field),
                    "showCode": True,
                }
            )
        elif slot.get("kind") == "filter":
            config["filters"].append(
                {
                    "parameter": field,
                    "labelEn": slot.get("labelEn", field),
                    "labelAr": slot.get("labelAr", field),
                    "exprEn": "$P{%s}" % field,
                    "exprAr": "$P{%s}" % field,
                }
            )
            if not any(
                str(param.get("name", "")).casefold() == field.casefold()
                for param in config["parameters"]
            ):
                config["parameters"].append(
                    {
                        "name": field,
                        "class": "java.lang.String",
                        "defaultValueExpression": '"%"',
                    }
                )
    return {
        "archetype": archetype_id,
        "config": config,
        "matched": matched,
        "unmatched": unmatched,
        "confidenceNote": "Only declared fields were matched; unmatched slots remain empty.",
    }
