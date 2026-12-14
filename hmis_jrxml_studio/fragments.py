"""Load and validate optional declarative JRXML fragments."""

import json
from pathlib import Path
import re

ALLOWED_FRAGMENTS = {"header", "footer", "continuation", "noData"}
ELEMENT_KEYS = {
    "header": {
        "logo",
        "hospitalEn",
        "hospitalAr",
        "titleEn",
        "titleAr",
        "printedAtEn",
        "printedAtAr",
        "printedByEn",
        "printedByAr",
        "summaryEn",
        "summaryAr",
        "filterBox",
    },
    "footer": {"rule", "brand", "pageEn", "pageEnTotal", "pageAr", "pageArTotal"},
    "continuation": {"titleEn", "titleAr", "hospitalEn", "hospitalAr", "rule"},
    "noData": {"box", "messageEn", "messageAr"},
}
ELEMENT_FIELDS = {"x", "y", "width", "height", "textEn", "textAr", "fontSize"}


def _validated(name, value, config):
    accepted, rejected = {}, []
    if (
        not isinstance(value, dict)
        or value.get("schemaVersion") != 1
        or not isinstance(value.get("enabled"), bool)
        or not isinstance(value.get("elements", {}), dict)
    ):
        return accepted, [
            {
                "ruleId": "FRAGMENT_SCHEMA",
                "elementKey": "*",
                "message": "Expected schemaVersion 1, enabled, and elements object.",
            }
        ]
    content_width = (
        int(config.get("pageWidth", 595))
        - int(config.get("leftMargin", 36))
        - int(config.get("rightMargin", 36))
    )
    page_height = int(config.get("pageHeight", 842))
    for key, spec in value.get("elements", {}).items():
        if key not in ELEMENT_KEYS[name]:
            rejected.append(
                {
                    "ruleId": "FRAGMENT_UNKNOWN_ELEMENT",
                    "elementKey": str(key),
                    "message": "Unknown element key.",
                }
            )
            continue
        if not isinstance(spec, dict) or set(spec) - ELEMENT_FIELDS:
            rejected.append(
                {
                    "ruleId": "FRAGMENT_SCHEMA",
                    "elementKey": key,
                    "message": "Element contains invalid fields.",
                }
            )
            continue
        invalid = None
        for dim in ("x", "y", "width", "height", "fontSize"):
            if dim in spec and (
                not isinstance(spec[dim], int) or spec[dim] < 0 or spec[dim] > 10000
            ):
                invalid = (
                    "FRAGMENT_BOUNDS",
                    "Coordinates and sizes must be non-negative integers.",
                )
        if "fontSize" in spec and spec["fontSize"] < 7:
            invalid = ("FONT_MIN_SIZE", "Font size must be at least 7 pt.")
        if "width" in spec and spec.get("x", 0) + spec["width"] > content_width:
            invalid = (
                "FRAGMENT_CONTENT_WIDTH",
                "Element extends past page content width.",
            )
        if "height" in spec and spec.get("y", 0) + spec["height"] > page_height:
            invalid = ("FRAGMENT_PAGE_HEIGHT", "Element extends past page height.")
        for field in ("textEn", "textAr"):
            if field in spec and not isinstance(spec[field], str):
                invalid = ("FRAGMENT_TEXT_TYPE", "Text fields must be strings.")
        if "textAr" in spec and re.search(r"<[^>]*italic", spec["textAr"], re.I):
            invalid = ("ARABIC_NOT_ITALIC", "Arabic text cannot be italic.")
        if invalid:
            rejected.append(
                {"ruleId": invalid[0], "elementKey": key, "message": invalid[1]}
            )
        else:
            accepted[key] = dict(spec)
    if (
        name == "header"
        and "logo" in accepted
        and ("titleEn" in accepted or "titleAr" in accepted)
    ):
        logo, title = accepted["logo"], accepted.get(
            "titleEn", accepted.get("titleAr", {})
        )
        lx, ly, lw, lh = (logo.get(k, 0) for k in ("x", "y", "width", "height"))
        tx, ty, tw, th = (title.get(k, 0) for k in ("x", "y", "width", "height"))
        if max(lx, tx) < min(lx + lw, tx + tw) and max(ly, ty) < min(ly + lh, ty + th):
            rejected.append(
                {
                    "ruleId": "FRAGMENT_LOGO_TITLE_OVERLAP",
                    "elementKey": "titleEn/titleAr",
                    "message": "Logo and title regions overlap.",
                }
            )
            accepted.pop("titleEn", None)
            accepted.pop("titleAr", None)
    return accepted, rejected


def load_fragment_overrides(directory=None, enabled=True, config=None, precedence=None):
    if not enabled:
        return {"overrides": {}, "rejected": []}
    roots = [Path(directory)] if directory else [Path(__file__).with_name("fragments")]
    if precedence:
        roots = [Path(precedence)] + roots
    result, rejected = {}, []
    for name in ALLOWED_FRAGMENTS:
        path = next(
            (
                root / (name + ".json")
                for root in roots
                if (root / (name + ".json")).is_file()
            ),
            None,
        )
        if path is None:
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            rejected.append(
                {
                    "fragment": name,
                    "ruleId": "FRAGMENT_SCHEMA",
                    "elementKey": "*",
                    "message": "Invalid fragment JSON.",
                }
            )
            continue
        if not value.get("enabled", False) if isinstance(value, dict) else True:
            continue
        accepted, errors = _validated(name, value, config or {})
        result[name] = accepted
        rejected.extend(dict(error, fragment=name) for error in errors)
    return {"overrides": result, "rejected": rejected}


def _fragment(config, overrides, name):
    return (overrides or {}).get(name, {}) if isinstance(overrides, dict) else {}


def fragment_header(config, overrides):
    return _fragment(config, overrides, "header")


def fragment_footer(config, overrides):
    return _fragment(config, overrides, "footer")


def fragment_continuation(config, overrides):
    return _fragment(config, overrides, "continuation")


def fragment_nodata(config, overrides):
    return _fragment(config, overrides, "noData")


def apply_fragment_xml(xml_text, config, overrides):
    """Apply supported declarative override elements to an opt-in XML copy."""
    import xml.etree.ElementTree as ET

    if not overrides:
        return xml_text
    ET.register_namespace("", "http://jasperreports.sourceforge.net/jasperreports")
    root = ET.fromstring(xml_text)
    title = root.find("title")
    page_header = root.find("pageHeader")
    page_footer = root.find("pageFooter")
    no_data = root.find("noData")
    targets = {}
    for key, container, txt in (
        ("titleEn", title, config.get("titleEn", "")),
        ("titleAr", title, config.get("titleAr", "")),
        ("titleEn", page_header, config.get("titleEn", "")),
        ("titleAr", page_header, config.get("titleAr", "")),
        ("messageEn", no_data, "No data found matching your search criteria."),
        ("messageAr", no_data, "عفواً، لا توجد بيانات مطابقة لشروط البحث."),
        ("brand", page_footer, "DMS - HMIS"),
    ):
        if container is None:
            continue
        node = next(
            (
                el
                for el in container.iter()
                if el.tag.endswith("staticText")
                and (el.find("text") is not None)
                and (el.find("text").text or "") == txt
            ),
            None,
        )
        if node is not None:
            targets.setdefault((id(container), key), node)

    def modify(node, spec):
        rep = next((el for el in list(node) if el.tag.endswith("reportElement")), None)
        if rep is not None:
            for name in ("x", "y", "width", "height"):
                if name in spec:
                    rep.set(name, str(spec[name]))
        text_node = node.find("text")
        if text_node is not None:
            if "textEn" in spec:
                text_node.text = spec["textEn"]
            if "textAr" in spec:
                text_node.text = spec["textAr"]
        text_element = next(
            (el for el in list(node) if el.tag.endswith("textElement")), None
        )
        if text_element is not None and "fontSize" in spec:
            font = next(
                (el for el in list(text_element) if el.tag.endswith("font")), None
            )
            if font is not None:
                font.set("size", str(spec["fontSize"]))

    for fragment, keymap in (
        ("header", ("titleEn", "titleAr")),
        ("continuation", ("titleEn", "titleAr")),
        ("noData", ("messageEn", "messageAr")),
        ("footer", ("brand",)),
    ):
        for key in keymap:
            spec = (overrides.get(fragment) or {}).get(key)
            if not spec:
                continue
            container = (
                title
                if fragment == "header"
                else (
                    page_header
                    if fragment == "continuation"
                    else no_data if fragment == "noData" else page_footer
                )
            )
            node = targets.get((id(container), key)) if container is not None else None
            if node is not None:
                modify(node, spec)
    return ET.tostring(root, encoding="unicode")
