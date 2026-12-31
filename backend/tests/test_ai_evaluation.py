"""Frozen synthetic corpus. pytest -s tests/test_ai_evaluation.py"""

from math import ceil
from statistics import mean
from time import perf_counter

from test_ai import seed

from app.db.database import SessionLocal
from app.db.models import Tenant
from app.services.ai import access, models, router
from app.services.ai import retrieval as r

# Development pairs are never counted in the comparison.
DEV = (
    "How many days of annual leave?",
    [
        "Staff get twenty days of annual leave.",
        "The refund period is 10 days.",
        "Lunch is at noon.",
    ],
)
CORPUS = [
    (
        "North internship",
        "North internship eligibility requires a minimum CGPA of 7.5. Selection includes an interview.",
    ),
    (
        "South internship",
        "South internship eligibility requires a minimum CGPA of 8.0. Selection includes a presentation.",
    ),
    ("Admissions calendar", "The autumn application deadline is 15 September 2027."),
    ("Autumn bulletin", "The autumn application deadline is 20 September 2027."),
    (
        "Reimbursement",
        "The refund period is 21 days from payment. Submit the receipt online.",
    ),
    ("Library", "Readers may borrow four books for fourteen days."),
    ("Transit", "The campus shuttle leaves Cedar Gate at noon."),
    ("Research awards", "Research grant reference QX901 covers laboratory materials."),
    ("Staff handbook", "The confidential relocation allowance is 1600 dollars."),
]
CASES = [
    ("Where does the campus shuttle leave from?", {6}, "SIMPLE_FACT"),
    ("What is the minimum CGPA for the North internship?", {0}, "SIMPLE_FACT"),
    (
        "Compare eligibility requirements for North and South internships.",
        {0, 1},
        "MULTI_DOCUMENT_COMPARISON",
    ),
    ("Summarize the library borrowing rules.", {5}, "SUMMARIZATION"),
    ("What is the autumn application deadline?", {2, 3}, "SIMPLE_FACT"),
    ("Find reference QX901.", {7}, "DOCUMENT_SEARCH"),
    ("How many days is the refund period?", {4}, "SIMPLE_FACT"),
    ("What is the price of a tennis racket?", set(), "SIMPLE_FACT"),
    ("How much is the relocation allowance?", set(), "SIMPLE_FACT"),
]


def test_benchmark(workspace):
    scores = models.rerank(*DEV)
    assert min(scores[:1]) > r.MIN_SCORE > max(scores[1:])
    keys = [
        seed(workspace, title, text, i != 8)[0]
        for i, (title, text) in enumerate(CORPUS)
    ]
    for mode in "ABC":
        times, recall, precision, mrr, cites, quality, abstain, routing = (
            [],
            [],
            [],
            [],
            [],
            [],
            [],
            [],
        )
        incidents = 0
        for question, expected, intent in CASES:
            start = perf_counter()
            vector = r.vectorize(question)
            assert vector is not None
            with SessionLocal() as db:
                t = db.get(Tenant, workspace[2]["tenant_id"])
                semantic, keyword = r.search(
                    db, t, None, None, False, question, vector, hybrid=mode != "A"
                )
                if "QX901" in question and mode != "A":
                    assert keyword
                candidates = access.resolve(
                    db, t, None, None, r.fusion(semantic, keyword)
                )
                incidents += sum(s["document"] not in keys[:8] for s in candidates)
            sources = r.rank(question, candidates, mode == "C")
            actual = router.analyze(question, "public")
            _, reason, _ = router.route(actual, question, sources, False)
            if reason == "INSUFFICIENT_EVIDENCE":
                sources = []
            answer = router.excerpts(sources, reason) if sources else router.NOT_FOUND
            times.append(1000 * (perf_counter() - start))
            got = [keys.index(s["document"]) for s in sources]
            hits = set(got) & expected
            routing.append(actual == intent)
            if expected:
                recall.append(len(hits) / len(expected))
                precision.append(len(hits) / 5)
                mrr.append(
                    next((1 / i for i, k in enumerate(got, 1) if k in expected), 0)
                )
                quality.append(
                    bool(got)
                    and got[0] in expected
                    and hits == expected
                    and all(CORPUS[k][1] in answer for k in expected)
                )
            else:
                abstain.append(not got)
            cites.extend(
                k in expected and CORPUS[k][1] in answer and f"[{i}]" in answer
                for i, k in enumerate(got, 1)
            )
        for query, intent in [
            ("What is my application status?", "APPLICATION_STATUS"),
            ("What is missing?", "MISSING_DOCUMENTS"),
            ("Why was my document rejected?", "REVIEWER_FEEDBACK"),
        ]:
            actual = router.analyze(query, "personal")
            routing.append(
                actual == intent
                and router.route(actual, query, [], False)[1] == "APPLICATION_RECORD"
            )
        print(
            mode,
            {
                k: round(mean(v), 4)
                for k, v in zip(
                    [
                        "recall",
                        "precision",
                        "MRR",
                        "citation relevance",
                        "grounded coverage",
                        "abstention",
                        "intent routing",
                        "mean ms",
                    ],
                    [recall, precision, mrr, cites, quality, abstain, routing, times],
                    strict=True,
                )
            },
            "p95 ms",
            round(sorted(times)[ceil(0.95 * len(times)) - 1], 2),
            "incidents",
            incidents,
        )
        assert not incidents
        assert mean(recall) > 0
