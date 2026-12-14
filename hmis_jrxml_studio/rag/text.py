"""Text normalization helpers for offline English/Arabic retrieval."""

import json
import re
import unicodedata
from pathlib import Path

_DEFAULT_SYNONYMS = Path(__file__).with_name("synonyms.json")
_ARABIC_MARKS = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]")
_IDENTIFIER_BOUNDARY = re.compile(r"([a-z])([A-Z])|([A-Z]+)([A-Z][a-z])")
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u0600-\u06ff]+", re.I)


def normalize_arabic(value):
    text = _ARABIC_MARKS.sub("", str(value or "").replace("ـ", ""))
    text = text.translate(
        str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي"})
    )
    text = re.sub(r"\s+", " ", text).strip()
    for prefix in ("وال", "بال", "لل", "ال"):
        if text.startswith(prefix) and len(text) - len(prefix) >= 2:
            text = text[len(prefix) :]
            break
    return text


def split_identifier(value):
    text = str(value or "")
    text = _IDENTIFIER_BOUNDARY.sub(
        lambda m: (
            (m.group(1) + " " + m.group(2))
            if m.group(1)
            else (m.group(3) + " " + m.group(4))
        ),
        text,
    )
    return re.findall(
        r"[A-Za-z0-9]+|[\u0600-\u06ff]+",
        text.replace("_", " ").replace("$", " ").replace("#", " "),
    )


def normalize_text(value):
    """Normalize identifiers and Arabic morphology into searchable tokens."""
    raw = str(value or "")
    raw = _IDENTIFIER_BOUNDARY.sub(
        lambda m: (
            (m.group(1) + " " + m.group(2))
            if m.group(1)
            else (m.group(3) + " " + m.group(4))
        ),
        raw,
    )
    raw = raw.replace("_", " ").replace("$", " ").replace("#", " ")
    tokens = []
    for token in _TOKEN_RE.findall(raw):
        token = token.casefold()
        if re.search(r"[\u0600-\u06ff]", token):
            token = normalize_arabic(token)
        if len(token) < 2:
            continue
        tokens.append(token)
        if re.fullmatch(r"[a-z]+", token):
            if token.endswith("ies") and len(token) > 4:
                tokens.append(token[:-3] + "y")
            elif token.endswith("s") and not token.endswith("ss") and len(token) > 3:
                tokens.append(token[:-1])
        # _L and _A are language variants, not distinct semantic concepts.
    return tokens


def _normal_phrase(value):
    return " ".join(normalize_text(value))


def load_synonyms(path=None, glossary_terms=None):
    """Load editable synonym groups and merge English/Arabic glossary pairs."""
    source = Path(path) if path else _DEFAULT_SYNONYMS
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {"groups": []}
    groups = []
    for item in raw.get("groups", []) if isinstance(raw, dict) else []:
        if not isinstance(item, dict):
            continue
        canonical = str(item.get("canonical", "")).strip()
        terms = item.get("terms", [])
        if canonical and isinstance(terms, list):
            groups.append(
                {
                    "canonical": canonical,
                    "terms": list(
                        dict.fromkeys(
                            [canonical] + [str(x) for x in terms if str(x).strip()]
                        )
                    ),
                }
            )
    for term in glossary_terms or []:
        if not isinstance(term, dict):
            continue
        en, ar = str(term.get("en", "")).strip(), str(term.get("ar", "")).strip()
        if en and ar:
            groups.append({"canonical": en, "terms": [en, ar]})
    token_to_canonical = {}
    canonical_to_tokens = {}
    phrase_to_canonical = {}
    generic_tokens = {
        "name",
        "label",
        "description",
        "title",
        "code",
        "identifier",
        "id",
        "number",
        "no",
        "اسم",
        "الاسم",
        "وصف",
        "رقم",
        "رمز",
    }
    for group in groups:
        canonical = _normal_phrase(group["canonical"])
        aliases = set()
        for value in group["terms"]:
            phrase = _normal_phrase(value)
            if not phrase:
                continue
            phrase_to_canonical[phrase] = canonical
            aliases.update(
                token for token in normalize_text(value) if token not in generic_tokens
            )
        aliases.update(
            token
            for token in normalize_text(group["canonical"])
            if token not in generic_tokens
        )
        canonical_tokens = set(normalize_text(group["canonical"]))
        all_tokens = set(aliases) | canonical_tokens
        canonical_to_tokens.setdefault(canonical, set()).update(all_tokens)
        for token in all_tokens:
            token_to_canonical.setdefault(token, set()).add(canonical)
    return {
        "groups": groups,
        "token_to_canonical": token_to_canonical,
        "canonical_to_tokens": canonical_to_tokens,
        "phrase_to_canonical": phrase_to_canonical,
    }


def expand_tokens(tokens, synonyms):
    expanded = set(tokens or [])
    for token in list(expanded):
        for canonical in synonyms.get("token_to_canonical", {}).get(token, ()):
            expanded.add(canonical)
            expanded.update(synonyms.get("canonical_to_tokens", {}).get(canonical, ()))
    return expanded
