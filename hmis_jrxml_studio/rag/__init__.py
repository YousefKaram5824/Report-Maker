"""Offline retrieval and planning support for Report-Maker."""

from .index import build_catalog_index
from .plan import build_report_plan
from .profile import resolve_table_profiles, semantic_join_hints
from .retrieve import retrieve_catalog
from .semantic import enrich_catalog_records
from .text import load_synonyms, normalize_text

__all__ = ["build_catalog_index", "build_report_plan", "resolve_table_profiles", "semantic_join_hints", "retrieve_catalog", "enrich_catalog_records", "load_synonyms", "normalize_text"]
