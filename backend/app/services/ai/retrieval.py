import os
import re
from collections import defaultdict
from time import perf_counter

from sqlalchemy import func

from app.db.ai import Passage as P
from app.services.ai import access, models, records, router
from app.services.public_library_service import _extract_keywords

TOP = int(os.getenv("RAG_RETRIEVAL_TOP_K", "20"))
FINAL = int(os.getenv("RAG_RERANK_TOP_K", "5"))
MIN_SCORE = float(os.getenv("RAG_MIN_SCORE", "0.10"))
K = int(os.getenv("RAG_RRF_K", "60"))


def fusion(*rankings):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, key in enumerate(ranking, 1):
            scores[key] += 1 / (K + rank)
    return sorted(scores, key=scores.get, reverse=True)


def title_matches(base, question):
    terms = router.words(records.normalize(question))
    terms.discard("")
    if not terms:
        return set()
    matches = {}
    query = func.to_tsquery("english", " | ".join(sorted(terms)[:24]))
    for did, title in (
        base.filter(P.search.op("@@")(query))
        .with_entities(P.document_id, P.title)
        .distinct()
    ):
        name = router.words(records.normalize(re.sub(r"\.\w{2,5}$", "", title)))
        if name & terms:
            matches[did] = (int(name <= terms), len(name & terms))
    if not matches:
        return set()
    if router.analyze(question) == "MULTI_DOCUMENT_COMPARISON":
        return set(matches)
    best = max(matches.values())
    # A lone incidental term ("autumn" in an application date question)
    # must not mask another relevant source with a different title.
    if best == (0, 1) and not re.search(
        r"\b(resume|cv|guidelines?|notice|polic(?:y|ies)|handbook|summari\w+|tell me about|skills?|certifications?)\b",
        question,
        re.IGNORECASE,
    ):
        return set()
    return {did for did, value in matches.items() if value == best}


def search(db, t, user, question, vector, *, hybrid=True, document=None, stats=None):
    stats = {} if stats is None else stats
    base = access.authorized(db, t, user).with_entities(P.id)
    matched = set()
    if hybrid:
        matched = {document} if document else title_matches(base, question)
        if matched:
            base = base.filter(P.document_id.in_(matched))
    start = perf_counter()
    semantic = []
    if vector is not None:
        distance = P.embedding.cosine_distance(vector)
        semantic = [i for (i,) in base.order_by(distance, P.id).limit(TOP)]
    stats["semantic_ms"] = round((perf_counter() - start) * 1000, 2)
    start = perf_counter()
    terms = _extract_keywords(question)
    terms.extend(re.findall(r"\b\d+(?:\.\d+)?\b", question)[:8])
    keyword = []
    if hybrid and terms:
        expr = func.to_tsquery("english", " | ".join(terms))
        keyword = [
            i
            for (i,) in base.filter(P.search.op("@@")(expr))
            .order_by(func.ts_rank_cd(P.search, expr).desc(), P.id)
            .limit(TOP)
        ]
    stats["keyword_ms"] = round((perf_counter() - start) * 1000, 2)
    if matched:
        stats["title_matches"] = len(matched)
        if not semantic and not keyword:
            keyword = [i for (i,) in base.order_by(P.position).limit(TOP)]
    return semantic, keyword


def unique(items):
    seen = []
    for item in items:
        words = re.findall(r"\w+", item["excerpt"].lower())
        grams = set(zip(words, words[1:], words[2:])) or set(words)
        if not any(
            len(grams & other) >= 0.8 * max(len(grams), len(other)) for other in seen
        ):
            yield item
            seen.append(grams)


def rank(question, candidates, rerank=True, minimum=MIN_SCORE, focused=False):
    if not candidates:
        return []
    codes = set(re.findall(r"\b[a-z]{1,10}-?\d{3,}\b", question.lower()))
    if codes:
        candidates = [
            s
            for s in candidates
            if codes
            <= set(
                re.findall(
                    r"\b[a-z]{1,10}-?\d{3,}\b",
                    (s["title"] + " " + s["excerpt"]).lower(),
                )
            )
        ]
    if rerank and candidates:
        scores = models.rerank(
            question, [s["title"] + "\n" + s["excerpt"] for s in candidates]
        )
        terms = router.words(question)
        candidates = [
            s
            for score, s in sorted(zip(scores, candidates), key=lambda pair: -pair[0])
            if score >= minimum
            or codes
            or focused
            and terms & router.words(s["title"] + " " + s["excerpt"])
        ]
    if router.analyze(question) == "MULTI_DOCUMENT_COMPARISON":
        first = {}
        for c in candidates:
            first.setdefault(c["document"], c)
        candidates = list(first.values()) + [
            c for c in candidates if first[c["document"]] is not c
        ]
    return list(unique(candidates))[:FINAL]


def vectorize(question):
    try:
        return models.embed([question])[0]
    except (OSError, ValueError, ImportError, RuntimeError):
        return None
