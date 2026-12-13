"""Offline retrieval and planning support for Report-Maker."""

from .rag.index import build_catalog_index
from .rag.plan import build_report_plan
from .rag.retrieve import retrieve_catalog
from .rag.text import load_synonyms, normalize_text

__all__ = ["build_catalog_index", "build_report_plan", "retrieve_catalog", "load_synonyms", "normalize_text"]
