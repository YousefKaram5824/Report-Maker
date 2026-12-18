"""Strict Oracle identifier handling for catalog metadata and SQL drafts."""
import re


_UNQUOTED = re.compile(r"[A-Z][A-Z0-9_$#]*")
_QUOTED_SPACES = re.compile(r"[A-Z][A-Z0-9_$#]*(?: [A-Z0-9_$#]+)*")


def normalize_catalog_identifier(value):
    """Normalize supported metadata names without accepting SQL syntax."""
    text = str(value or "").strip()
    if not text or len(text.encode("utf-8")) > 128 or any(ord(char) < 32 for char in text):
        return ""
    upper = text.upper()
    if _UNQUOTED.fullmatch(upper):
        return upper
    # Oracle stores unquoted names in uppercase; this supports quoted uppercase
    # names like "DOUGLAS POUCH" while deliberately rejecting punctuation.
    if text == upper and _QUOTED_SPACES.fullmatch(text):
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
