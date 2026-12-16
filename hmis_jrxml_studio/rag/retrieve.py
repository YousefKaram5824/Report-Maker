"""Offline BM25 and character-trigram ranking over catalog records."""
import math
import re

from .text import expand_tokens, normalize_text


def _trigrams(value):
    text = " " + " ".join(normalize_text(value)) + " "
    return set(text[i:i + 3] for i in range(max(0, len(text) - 2)))


def _trigram_similarity(left, right):
    a, b = _trigrams(left), _trigrams(right)
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def retrieve_catalog(request, records, synonyms=None, glossary_terms=None, limit=24, minimum_score=0.12, memory_boosts=None):
    """Return ranked records; below-threshold records are suggestions only."""
    query_tokens = normalize_text(request)
    if not query_tokens or not records:
        return []
    synonyms = synonyms or {"token_to_canonical": {}, "canonical_to_tokens": {}}
    expanded = expand_tokens(query_tokens, synonyms)
    docs = []
    for record in records:
        semantic_text = " ".join([
            str(record.get("module", "")), str(record.get("entity", "")),
            str(record.get("role", "")), str(record.get("language", "")),
            str(record.get("labelEn", "")), str(record.get("labelAr", "")),
            " ".join(str(x) for x in record.get("aliases", []) if x),
        ])
        text = " ".join((record.get("table", ""), record.get("column", ""), record.get("table_comment_en", ""), record.get("column_comment_en", ""), record.get("table_comment_ar", ""), record.get("column_comment_ar", ""), semantic_text))
        tokens = normalize_text(text)
        docs.append((text, tokens, {x: tokens.count(x) for x in set(tokens)}))
    n = len(docs)
    avgdl = sum(len(x[1]) for x in docs) / float(max(1, n))
    df = {}
    for _text, tokens, _tf in docs:
        for token in set(tokens):
            df[token] = df.get(token, 0) + 1
    query_phrase = " ".join(query_tokens)
    ranked = []
    for record, (doc_text, tokens, tf) in zip(records, docs):
        length = len(tokens)
        bm25 = 0.0
        reasons = []
        for token in expanded:
            freq = tf.get(token, 0)
            if not freq:
                continue
            idf = math.log(1.0 + (n - df.get(token, 0) + 0.5) / (df.get(token, 0) + 0.5))
            bm25 += idf * (freq * 2.2) / (freq + 1.2 * (0.25 + 0.75 * length / max(avgdl, 1.0)))
            reasons.append("matched %s" % token)
        semantic_tokens = set(normalize_text(" ".join([
            str(record.get("role", "")), str(record.get("entity", "")),
            str(record.get("labelEn", "")), str(record.get("labelAr", "")),
            " ".join(str(x) for x in record.get("aliases", []) if x),
        ])))
        semantic_matches = semantic_tokens & set(expanded)
        if semantic_matches:
            bm25 += min(1.4, 0.45 * len(semantic_matches))
            reasons.append("semantic role match: %s" % ", ".join(sorted(semantic_matches)[:3]))
        if record.get("isMeasure") and any(token in expanded for token in ("amount", "total", "sum", "revenue", "income", "measure", "quantity", "count")):
            bm25 += 0.35
            reasons.append("semantic measure match")
        if record.get("isDate") and any(token in expanded for token in ("date", "period", "range", "visit", "appointment", "admission", "discharge", "تاريخ")):
            bm25 += 0.35
            reasons.append("semantic date match")
        name_text = record.get("column", "")
        table_text = record.get("table", "")
        name_tokens = normalize_text(name_text)
        exact = " ".join(name_tokens)
        if exact and exact in query_phrase:
            bm25 += 4.0
            reasons.append("exact column phrase")
        elif len(name_tokens) == 1 and name_tokens[0] in expanded:
            bm25 += 2.5
            reasons.append("exact column token")
        table_tokens = normalize_text(table_text)
        if table_tokens and any(token in expanded for token in table_tokens):
            bm25 += 0.8
            reasons.append("table name match")
        similarity = max(_trigram_similarity(name_text, request), _trigram_similarity(doc_text, request))
        if similarity >= 0.12:
            bm25 += similarity * 2.2
            reasons.append("character similarity %.2f" % similarity)
        for term in glossary_terms or []:
            if not isinstance(term, dict):
                continue
            en, ar = str(term.get("en", "")).strip(), str(term.get("ar", "")).strip()
            if en and ar and any(normalize_text(x) and " ".join(normalize_text(x)) in query_phrase for x in (en, ar)):
                if set(normalize_text(en)) & set(tokens):
                    bm25 += 1.5
                    reasons.append("glossary match")
                    break
        normalized = bm25 / (bm25 + 8.0) if bm25 > 0 else 0.0
        memory_boost = float((memory_boosts or {}).get((record.get("table"), record.get("column")), 0.0))
        if memory_boost > 0:
            normalized = min(1.0, normalized + memory_boost)
            reasons.append("learned request-to-column mapping")
        ranked.append((normalized, bm25, similarity, record, reasons))
    ranked.sort(key=lambda item: (-item[0], -item[2], item[3].get("table", ""), item[3].get("column", "")))
    matches = []
    for score, raw_score, similarity, record, reasons in ranked[:max(1, int(limit))]:
        item = dict(record)
        item.update({"name": record.get("column", ""), "class": record.get("java_class") or record.get("type") or "java.lang.String", "score": round(score, 4), "rawScore": round(raw_score, 4), "similarity": round(similarity, 4), "reasons": reasons or ["suggestion based on catalog similarity"], "suggestionOnly": score < minimum_score, "selected": score >= minimum_score})
        matches.append(item)
    return matches
