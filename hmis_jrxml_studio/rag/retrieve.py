"""Offline BM25 and character-trigram ranking over catalog records."""
from collections import Counter
import math
import re

from .text import expand_tokens, normalize_text


_RETRIEVAL_CACHE = {}


def _trigrams_from_tokens(tokens):
    text = " " + " ".join(tokens) + " "
    return {text[i:i + 3] for i in range(max(0, len(text) - 2))}


def _trigrams(value):
    return _trigrams_from_tokens(normalize_text(value))


def _trigram_similarity(left, right):
    a, b = _trigrams(left), _trigrams(right)
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def _trigram_similarity_sets(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def _build_retrieval_index(records):
    """Pre-tokenize active catalog records and build an inverted token index."""
    digest = getattr(records, "_catalog_digest", None)
    if digest:
        cached = _RETRIEVAL_CACHE.get(digest)
        if cached is not None:
            return cached
    docs = []
    active_records = []
    df = {}
    postings = {}
    by_table = {}
    by_col = {}
    by_table_col = {}
    total_len = 0
    for record in records:
        if str(record.get("rag_enabled", "Y") or "Y").strip().upper() in ("N", "NO", "FALSE", "0"):
            continue
        if str(record.get("rag_priority", "") or "").strip().lower() == "ignore":
            continue
        role_s = str(record.get("role", ""))
        entity_s = str(record.get("entity", ""))
        label_en_s = str(record.get("labelEn", ""))
        label_ar_s = str(record.get("labelAr", ""))
        aliases_s = " ".join(str(x) for x in record.get("aliases", []) if x)
        table_s = record.get("table", "")
        col_s = record.get("column", "")
        text = " ".join((
            table_s, col_s,
            record.get("table_comment_en", ""), record.get("column_comment_en", ""),
            record.get("table_comment_ar", ""), record.get("column_comment_ar", ""),
            record.get("table_domain", ""), record.get("table_purpose", ""),
            record.get("column_purpose", ""),
            str(record.get("module", "")), entity_s, role_s,
            str(record.get("language", "")), label_en_s, label_ar_s, aliases_s,
        ))
        tokens = normalize_text(text)
        tf = Counter(tokens)
        idx = len(active_records)
        total_len += len(tokens)
        for token in tf:
            df[token] = df.get(token, 0) + 1
            postings.setdefault(token, []).append(idx)
        sem_text = " ".join((role_s, entity_s, label_en_s, label_ar_s, aliases_s, str(record.get("table_domain", ""))))
        sem_tokens = frozenset(normalize_text(sem_text))
        name_tokens = tuple(normalize_text(col_s))
        table_tokens = tuple(normalize_text(table_s))
        upper_table = str(table_s or "").upper()
        upper_col = str(col_s or "").upper()
        priority = str(record.get("rag_priority", "") or "").strip().lower()
        purpose_l = (str(record.get("column_purpose", "") or "") + " " + str(record.get("column_comment_en", "") or "")).lower()
        by_table.setdefault(upper_table, []).append(idx)
        by_col.setdefault(upper_col, []).append(idx)
        by_table_col[(table_s, col_s)] = idx
        docs.append((tokens, tf, sem_tokens, table_s, col_s, name_tokens, table_tokens, upper_table, upper_col, priority, purpose_l))
        active_records.append(record)
    n = len(docs)
    avgdl = total_len / float(max(1, n))
    built = (active_records, docs, df, postings, by_table, by_col, by_table_col, n, avgdl)
    if digest:
        _RETRIEVAL_CACHE[digest] = built
        if len(_RETRIEVAL_CACHE) > 8:
            _RETRIEVAL_CACHE.pop(next(iter(_RETRIEVAL_CACHE)))
    return built


def retrieve_catalog(request, records, synonyms=None, glossary_terms=None, limit=24, minimum_score=0.12, memory_boosts=None, pattern_boosts=None):
    """Return ranked records; below-threshold records are suggestions only."""
    p_table_boosts, p_metrics = pattern_boosts if isinstance(pattern_boosts, tuple) and len(pattern_boosts) == 2 else ({}, set())
    query_tokens = normalize_text(request)
    if not query_tokens or not records:
        return []
    synonyms = synonyms or {"token_to_canonical": {}, "canonical_to_tokens": {}}
    expanded = expand_tokens(query_tokens, synonyms)
    expanded_set = set(expanded)
    query_phrase = " ".join(query_tokens)
    query_trigrams = _trigrams_from_tokens(query_tokens)
    measure_intent = bool(expanded_set & {"amount", "total", "sum", "revenue", "income", "measure", "quantity", "count"})
    date_intent = bool(expanded_set & {"date", "period", "range", "visit", "appointment", "admission", "discharge", "تاريخ"})
    active_glossary = []
    for term in glossary_terms or []:
        if not isinstance(term, dict):
            continue
        en, ar = str(term.get("en", "")).strip(), str(term.get("ar", "")).strip()
        if en and ar:
            en_toks = normalize_text(en)
            ar_toks = normalize_text(ar)
            if (en_toks and " ".join(en_toks) in query_phrase) or (ar_toks and " ".join(ar_toks) in query_phrase):
                active_glossary.append(frozenset(en_toks))

    active_records, docs, df, postings, by_table, by_col, by_table_col, n, avgdl = _build_retrieval_index(records)
    if not n:
        return []
    idf_cache = {tok: math.log(1.0 + (n - df.get(tok, 0) + 0.5) / (df.get(tok, 0) + 0.5)) for tok in expanded_set}
    large_catalog = n > 2000
    if large_catalog:
        candidate_indices = set()
        for tok in expanded_set:
            if tok in postings:
                candidate_indices.update(postings[tok])
        for en_set in active_glossary:
            for tok in en_set:
                if tok in postings:
                    candidate_indices.update(postings[tok])
        for key, boost in (memory_boosts or {}).items():
            if float(boost or 0.0) > 0 and key in by_table_col:
                candidate_indices.add(by_table_col[key])
        for tbl, boost in p_table_boosts.items():
            if float(boost or 0.0) > 0 and tbl in by_table:
                candidate_indices.update(by_table[tbl])
        for col in p_metrics:
            if col in by_col:
                candidate_indices.update(by_col[col])
        iter_indices = sorted(candidate_indices)
    else:
        iter_indices = range(n)
    ranked = []
    for idx in iter_indices:
        record = active_records[idx]
        tokens, tf, semantic_tokens, table_text, name_text, name_tokens, table_tokens, upper_table, upper_col, priority, purpose_l = docs[idx]
        length = len(tokens)
        matched_expanded = [token for token in expanded if token in tf]
        bm25 = 0.0
        reasons = []
        if matched_expanded:
            denom_base = 1.2 * (0.25 + 0.75 * length / max(avgdl, 1.0))
            for token in matched_expanded:
                freq = tf[token]
                bm25 += idf_cache[token] * (freq * 2.2) / (freq + denom_base)
                reasons.append("matched %s" % token)
        memory_boost = float((memory_boosts or {}).get((table_text, name_text), 0.0))
        if matched_expanded or not large_catalog:
            semantic_matches = semantic_tokens & expanded_set
            if semantic_matches:
                bm25 += min(1.4, 0.45 * len(semantic_matches))
                reasons.append("semantic role match: %s" % ", ".join(sorted(semantic_matches)[:3]))
        if matched_expanded or not large_catalog:
            if record.get("isMeasure") and measure_intent:
                bm25 += 0.35
                reasons.append("semantic measure match")
            if record.get("isDate") and date_intent:
                bm25 += 0.35
                reasons.append("semantic date match")
        exact = " ".join(name_tokens)
        if exact and exact in query_phrase:
            bm25 += 4.0
            reasons.append("exact column phrase")
        elif len(name_tokens) == 1 and name_tokens[0] in expanded_set:
            bm25 += 2.5
            reasons.append("exact column token")
        if table_tokens and any(token in expanded_set for token in table_tokens):
            bm25 += 0.8
            reasons.append("table name match")
        if matched_expanded or not large_catalog:
            similarity = max(
                _trigram_similarity_sets(_trigrams_from_tokens(name_tokens), query_trigrams),
                _trigram_similarity_sets(_trigrams_from_tokens(tokens), query_trigrams),
            )
            if similarity >= 0.12:
                bm25 += similarity * 2.2
                reasons.append("character similarity %.2f" % similarity)
        else:
            similarity = 0.0
        if active_glossary:
            for en_set in active_glossary:
                if en_set & tf.keys():
                    bm25 += 1.5
                    reasons.append("glossary match")
                    break
        if "not used" in purpose_l or "audit trail" in purpose_l or "workstation" in purpose_l:
            bm25 *= 0.25
        elif any(tok in upper_col for tok in ("COSTCNFLAG", "_URL", "BLKBOK", "BLKCLR")):
            bm25 *= 0.45
        elif upper_col.endswith(("NL", "NA", "NAME", "NAME_LATIN", "NAME_ARABIC", "DESC_EN", "DESC_AR", "_L", "_A")) and "function" not in purpose_l:
            if matched_expanded:
                bm25 += 2.0
                reasons.append("primary display name column")
        if priority == "core" and matched_expanded:
            bm25 += 3.5
            reasons.append("core table priority")
        elif priority == "low" or upper_table.startswith(("TEMP_", "TMP_", "__EF")) or upper_table.endswith(("_TMP", "_TEMP", "_BAK", "_OLD", "_LOG")):
            bm25 *= 0.45
        p_tboost = float(p_table_boosts.get(upper_table, 0.0))
        # Contextually promoted blueprint tables may recall rows with no
        # lexical overlap: HMIS foreign-key dimensions commonly use opaque
        # identifiers such as DPDPNL or NSNSNL. Unpromoted tables retain the
        # old token/metric gate, which limits unrelated-table noise.
        if p_tboost > 0 and (matched_expanded or upper_col in p_metrics or upper_table in p_table_boosts):
            normalized = min(1.0, (bm25 / (bm25 + 8.0) if bm25 > 0 else 0.0) + p_tboost + (0.18 if upper_col in p_metrics else 0.0))
            reasons.append("matched report blueprint")
        else:
            normalized = bm25 / (bm25 + 8.0) if bm25 > 0 else 0.0
        if memory_boost > 0:
            normalized = min(1.0, normalized + memory_boost)
            reasons.append("learned request-to-column mapping")
        if normalized > 0 or not large_catalog:
            ranked.append((normalized, bm25, similarity, record, reasons))
    ranked.sort(key=lambda item: (-item[0], -item[2], item[3].get("table", ""), item[3].get("column", "")))
    cap = max(1, int(limit))
    if n > 40:
        # Keep table diversity so one wide core table does not crowd out lookup/master tables.
        per_table_max = max(4, cap // 3)
        selected_ranked = []
        overflow_ranked = []
        table_counts = {}
        for entry in ranked:
            tname = str(entry[3].get("table", "") or "").upper()
            cnt = table_counts.get(tname, 0)
            if cnt < per_table_max and len(selected_ranked) < cap:
                selected_ranked.append(entry)
                table_counts[tname] = cnt + 1
            elif len(overflow_ranked) < cap:
                overflow_ranked.append(entry)
            if len(selected_ranked) >= cap:
                break
        if len(selected_ranked) < cap:
            selected_ranked.extend(overflow_ranked[:cap - len(selected_ranked)])
        top_ranked = selected_ranked
    else:
        top_ranked = ranked[:cap]
    matches = []
    for score, raw_score, similarity, record, reasons in top_ranked:
        item = dict(record)
        item.update({"name": record.get("column", ""), "class": record.get("java_class") or record.get("type") or "java.lang.String", "score": round(score, 4), "rawScore": round(raw_score, 4), "similarity": round(similarity, 4), "reasons": reasons or ["suggestion based on catalog similarity"], "suggestionOnly": score < minimum_score, "selected": score >= minimum_score})
        matches.append(item)
    return matches
