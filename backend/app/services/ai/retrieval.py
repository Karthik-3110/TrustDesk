import os
import re
from collections import defaultdict

from sqlalchemy import func

from app.db.ai import Passage as P
from app.services.ai import access, models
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


def search(db, t, ctx, user, personal, question, vector, *, hybrid=True):
    base = access.authorized(db, t, ctx, user, personal).with_entities(P.id)
    semantic = []
    if vector is not None:
        distance = P.embedding.cosine_distance(vector)
        semantic = [i for (i,) in base.order_by(distance, P.id).limit(TOP)]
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


def rank(question, candidates, rerank=True, minimum=MIN_SCORE):
    if not candidates:
        return []
    if rerank:
        scores = models.rerank(
            question, [s["title"] + "\n" + s["excerpt"] for s in candidates]
        )
        # Exact reference codes carry information the cross-encoder may not
        # represent. A search for a code must not substitute a similar one.
        codes = set(re.findall(r"\b[a-z]{1,10}-?\d{3,}\b", question.lower()))
        candidates = [
            s
            for score, s in sorted(zip(scores, candidates), key=lambda pair: -pair[0])
            if (
                score >= minimum
                if not codes
                else codes
                <= set(
                    re.findall(
                        r"\b[a-z]{1,10}-?\d{3,}\b",
                        (s["title"] + " " + s["excerpt"]).lower(),
                    )
                )
            )
        ]
    return list(unique(candidates))[:FINAL]


def vectorize(question):
    try:
        return models.embed([question])[0]
    except (OSError, ValueError, ImportError, RuntimeError):
        return None
