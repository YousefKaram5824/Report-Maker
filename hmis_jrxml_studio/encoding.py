"""Strict text decoding helpers for imported CSV data."""

import codecs
from pathlib import Path
import re


def decode_csv_bytes(raw: bytes, filename: str = "uploaded file") -> tuple:
    """Decode CSV bytes without data loss, preferring BOM, UTF-8, then Windows Arabic."""
    safe_name = (
        re.sub(r"[\x00-\x1f\x7f]", "", Path(str(filename)).name)[:160]
        or "uploaded file"
    )
    for bom, codec, label in (
        (codecs.BOM_UTF8, "utf-8-sig", "UTF-8 BOM"),
        (codecs.BOM_UTF16_LE, "utf-16", "UTF-16 LE BOM"),
        (codecs.BOM_UTF16_BE, "utf-16", "UTF-16 BE BOM"),
    ):
        if raw.startswith(bom):
            try:
                return raw.decode(codec, errors="strict"), label
            except UnicodeDecodeError as exc:
                raise ValueError(
                    "Could not decode %r using %s (byte %d)."
                    % (safe_name, label, exc.start)
                ) from exc
    try:
        return raw.decode("utf-8", errors="strict"), "UTF-8"
    except UnicodeDecodeError:
        try:
            return raw.decode("cp1256", errors="strict"), "cp1256"
        except UnicodeDecodeError as exc:
            raise ValueError(
                "Could not decode %r as UTF-8 or cp1256 (byte %d)."
                % (safe_name, exc.start)
            ) from exc
