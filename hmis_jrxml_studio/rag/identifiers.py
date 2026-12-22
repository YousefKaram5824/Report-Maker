"""Strict Oracle identifier handling for catalog metadata and SQL drafts."""
import re


_UNQUOTED = re.compile(r"[A-Z][A-Z0-9_$#]*")
_QUOTED_SPACES = re.compile(r"[A-Z][A-Z0-9_$#]*(?: [A-Z0-9_$#]+)*")
_QUOTED_MIXED = re.compile(r"[A-Za-z_][A-Za-z0-9_$#]*(?: [A-Za-z0-9_$#]+)*")


def normalize_catalog_identifier(value):
    """Normalize supported metadata names without accepting SQL syntax."""
    text = str(value or "").strip()
    if not text or len(text.encode("utf-8")) > 128 or any(ord(char) < 32 for char in text):
        return ""
    upper = text.upper()
    if _UNQUOTED.fullmatch(text):
        return text
    if text == text.lower() and _UNQUOTED.fullmatch(upper):
        return upper
    # Oracle stores unquoted names in uppercase; quoted names may contain spaces,
    # leading underscores, or mixed case (e.g. "DOUGLAS POUCH", "__EFMigrationsHistory",
    # "MigrationId"). SQL punctuation and control chars remain rejected.
    if text == upper and _QUOTED_SPACES.fullmatch(text):
        return text
    if _QUOTED_MIXED.fullmatch(text):
        return text
    return ""


def sql_identifier(value):
    """Return a validated Oracle identifier expression or an empty string."""
    name = normalize_catalog_identifier(value)
    if not name:
        return ""
    if _UNQUOTED.fullmatch(name):
        return name
    return '"' + name.replace('"', '""') + '"'
