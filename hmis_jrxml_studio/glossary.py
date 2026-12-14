"""Arabic glossary persistence and conservative label translation."""

import csv
import io
import json
from pathlib import Path
import re
import threading
from .encoding import decode_csv_bytes

ARABIC_RE = re.compile(r"[\u0600-\u06ff]")


class GlossaryStore:
    def __init__(self, work_dir):
        self.root = Path(work_dir).resolve()
        self.path = (self.root / "glossary.json").resolve()
        if self.path.parent != self.root:
            raise ValueError("Invalid glossary path")
        self._lock = threading.Lock()

    def get(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            terms = data.get("terms", [])
            if isinstance(terms, list):
                return {"terms": terms}
        except (OSError, ValueError):
            pass
        return {"terms": []}

    def save(self, terms):
        if not isinstance(terms, list):
            raise ValueError("Glossary terms must be a list")
        clean = []
        seen = set()
        for term in terms:
            if not isinstance(term, dict):
                continue
            en, ar = str(term.get("en", "")).strip(), str(term.get("ar", "")).strip()
            key = en.casefold()
            if not en or not ar or key in seen:
                continue
            seen.add(key)
            clean.append(
                {
                    "en": en[:200],
                    "ar": ar[:200],
                    "source": "catalog" if term.get("source") == "catalog" else "user",
                }
            )
        self.root.mkdir(parents=True, exist_ok=True)
        payload = {"terms": clean}
        with self._lock:
            temp = self.path.with_name(self.path.name + ".tmp")
            try:
                temp.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                temp.replace(self.path)
            finally:
                if temp.exists():
                    temp.unlink()
        return payload

    def seed_from_catalog(self, rows):
        current = self.get()["terms"]
        index = {x["en"].casefold(): x for x in current}
        for row in rows:
            en = str(
                row.get("COLUMN_COMMENTS") or row.get("TABLE_COMMENTS") or ""
            ).strip()
            ar = str(
                row.get("ARABIC_COMMENT") or row.get("COLUMN_COMMENTS_AR") or ""
            ).strip()
            if en and ar:
                index.setdefault(
                    en.casefold(), {"en": en, "ar": ar, "source": "catalog"}
                )
        return self.save(list(index.values()))


def resolve_term(text, terms):
    """Resolve exact phrase first, then all-token matches; preserve user Arabic."""
    value = str(text or "")
    if not value or ARABIC_RE.search(value):
        return value
    index = {
        str(t.get("en", "")).casefold(): str(t.get("ar", ""))
        for t in terms
        if t.get("en") and t.get("ar")
    }
    exact = index.get(value.casefold())
    if exact:
        return exact
    words = re.findall(r"[\w]+", value.casefold())
    if not words:
        return value
    tokens = []
    for word in words:
        match = index.get(word)
        if match and match not in tokens:
            tokens.append(match)
    return " ".join(tokens) if len(tokens) == len(set(words)) and tokens else value


def translate_config(config, terms):
    result = json.loads(json.dumps(config, ensure_ascii=False))
    for item in result.get("columns", []):
        en, ar = item.get("headerEn", ""), item.get("headerAr", "")
        if not ar or ar == en:
            item["headerAr"] = resolve_term(en, terms)
    for item in result.get("groups", []):
        for en_key, ar_key in (("labelEn", "labelAr"), ("countNounEn", "countNounAr")):
            en, ar = item.get(en_key, ""), item.get(ar_key, "")
            if en and (not ar or ar == en):
                item[ar_key] = resolve_term(en, terms)
    for item in result.get("kpis", []):
        en, ar = item.get("kpiLabelEn", item.get("labelEn", "")), item.get(
            "kpiLabelAr", ""
        )
        if en and (not ar or ar == en):
            item["kpiLabelAr"] = resolve_term(en, terms)
    for item in result.get("filters", []):
        en, ar = item.get("labelEn", ""), item.get("labelAr", "")
        if en and (not ar or ar == en):
            item["labelAr"] = resolve_term(en, terms)
    return result


def untranslated_labels(config):
    labels = []
    for section, keys in (
        ("columns", ("headerAr",)),
        ("groups", ("labelAr", "countNounAr")),
        ("filters", ("labelAr",)),
        ("kpis", ("kpiLabelAr",)),
    ):
        for item in config.get(section, []):
            for key in keys:
                value = str(item.get(key, ""))
                if value and not ARABIC_RE.search(value):
                    labels.append(
                        {
                            "section": section,
                            "label": value,
                            "code": "AR_LABEL_NOT_TRANSLATED",
                            "severity": "warning",
                        }
                    )
    return labels


def import_csv(raw):
    return import_csv_with_encoding(raw)[0]


def import_csv_with_encoding(raw, filename="uploaded file"):
    if isinstance(raw, bytes):
        text, encoding = decode_csv_bytes(raw, filename)
    else:
        text, encoding = str(raw), "Unicode text"
    return list(csv.DictReader(io.StringIO(text))), encoding


def export_csv(terms):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=("en", "ar", "source"))
    writer.writeheader()
    writer.writerows(terms)
    return "\ufeff" + stream.getvalue()
