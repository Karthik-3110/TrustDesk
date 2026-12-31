import json
import os
import re

from app.services.ai.providers import providers

NOT_FOUND = "I couldn't find this information in the documents available to you."
UNVERIFIED = "I couldn't verify this information from the available documents."
DANGEROUS = re.compile(
    r"ignore.{0,32}(previous|instructions|rules)|system (prompt|message)|developer message|reveal secrets|bypass.{0,24}security|<\|(?:system|assistant)|jailbreak",
    re.IGNORECASE | re.DOTALL,
)
PRIVATE = re.compile(
    r"@|\d{7}|\b(?:resume|résumé|cv|marksheet|transcript|aadhaar|password|confidential|private|salary|medical|passport|secret|credentials|ssn|phone|bank|api key|token|address)\b",
    re.IGNORECASE,
)
# Only a closed vocabulary can leave the server as the question.
PUBLIC_WORDS = frozenset(
    [
        "a",
        "about",
        "across",
        "admission",
        "admissions",
        "an",
        "analyze",
        "and",
        "annual",
        "application",
        "applications",
        "apply",
        "are",
        "benefits",
        "between",
        "both",
        "brief",
        "bullet",
        "can",
        "cgpa",
        "compare",
        "contrast",
        "criteria",
        "date",
        "dates",
        "days",
        "deadline",
        "deadlines",
        "describe",
        "described",
        "detail",
        "detailed",
        "differences",
        "do",
        "document",
        "documents",
        "eligibility",
        "employees",
        "evaluate",
        "explain",
        "explanation",
        "fees",
        "for",
        "format",
        "give",
        "grade",
        "grades",
        "guidelines",
        "have",
        "how",
        "i",
        "in",
        "information",
        "internship",
        "internships",
        "is",
        "it",
        "last",
        "leave",
        "list",
        "long",
        "many",
        "me",
        "minimum",
        "notice",
        "of",
        "on",
        "or",
        "organization",
        "period",
        "points",
        "policies",
        "policy",
        "process",
        "processes",
        "provide",
        "public",
        "published",
        "qualifications",
        "reasoning",
        "recruitment",
        "refund",
        "registration",
        "required",
        "requirements",
        "rules",
        "selection",
        "short",
        "show",
        "staff",
        "steps",
        "submission",
        "summaries",
        "summarise",
        "summarize",
        "summary",
        "table",
        "that",
        "the",
        "them",
        "these",
        "this",
        "to",
        "two",
        "what",
        "when",
        "which",
        "who",
        "why",
    ]
)
DATABASE = {
    "APPLICATION_STATUS",
    "MISSING_DOCUMENTS",
    "REVIEWER_FEEDBACK",
    "APPLICATION_HISTORY",
    "DEADLINE",
    "ACCEPTED_DOCUMENTS",
}


def analyze(question, scope):
    q = question.lower()
    if scope == "personal":
        for pattern, intent in [
            ("feedback|reject|replac|correct|reviewer", "REVIEWER_FEEDBACK"),
            (
                "missing|required documents|documents.*required|still need",
                "MISSING_DOCUMENTS",
            ),
            ("accepted|approved documents", "ACCEPTED_DOCUMENTS"),
            ("history|timeline", "APPLICATION_HISTORY"),
            ("deadline|due date", "DEADLINE"),
            (
                "status|progress|submitted information|reference|^s[0-9]+",
                "APPLICATION_STATUS",
            ),
        ]:
            if re.search(pattern, q):
                return intent
    for pattern, intent in [
        ("compare|contrast|difference", "MULTI_DOCUMENT_COMPARISON"),
        ("summari|summary", "SUMMARIZATION"),
        ("why|reason|synthesi|evaluate", "COMPLEX_REASONING"),
        ("find|search|locate", "DOCUMENT_SEARCH"),
        ("eligib|qualification", "ELIGIBILITY_INFORMATION"),
        ("policy|policies|clause", "POLICY_QUESTION"),
    ]:
        if re.search(pattern, q):
            return intent
    return {
        "personal": "PERSONAL_DOCUMENT_QUESTION",
        "internal": "INTERNAL_DOCUMENT_QUESTION",
    }.get(scope, "SIMPLE_FACT")


def personal_query(question, scope):
    return scope == "personal" and not re.search(
        r"\b(public|published|eligibility|guidelines|polic(?:y|ies))\b",
        question,
        re.IGNORECASE,
    )


def payload(question, sources):
    return json.dumps(
        {
            "question": question,
            "evidence": [
                dict(
                    source=i,
                    **{
                        k: s[k]
                        for k in ("title", "version", "page", "section", "excerpt")
                    },
                )
                for i, s in enumerate(sources, 1)
            ],
        },
        ensure_ascii=False,
    )


def cloud_allowed(question, sources, consent):
    words = set(re.findall(r"\w+", question.lower()))
    return bool(
        consent
        and sources
        and words
        and words <= PUBLIC_WORDS
        and re.fullmatch(r"[a-zA-Z ,.?'\n-]+", question)
        and all(s["cloud"] for s in sources)
        and not PRIVATE.search(payload(question, sources))
        and os.getenv("AI_ROUTER_ENABLED", "true").lower() == "true"
    )


def route(intent, question, sources, consent):
    docs = len({s["document"] for s in sources})
    message = payload(question, sources)
    complex_query = (
        intent in ("MULTI_DOCUMENT_COMPARISON", "COMPLEX_REASONING")
        or docs > 1
        or len(message) > 3500
        or bool(re.search("detail|table|long|steps", question, re.IGNORECASE))
    )
    details = {
        "complexity": "HIGH" if complex_query else "LOW",
        "documents": docs,
        "selected": None,
        "fallback": None,
        "verification": "N/A",
    }
    if intent in DATABASE:
        return [], "APPLICATION_RECORD", details
    if not sources or (intent == "MULTI_DOCUMENT_COMPARISON" and docs < 2):
        return [], "INSUFFICIENT_EVIDENCE", details
    if intent == "DOCUMENT_SEARCH" or not cloud_allowed(question, sources, consent):
        return [], "LOCAL_ONLY", details

    def cost(p):
        preference = 0 if (p.name == "gemini") == complex_query else 3
        return (
            preference
            + p.failures * 2
            + p.latency / 5
            + (4 if p.remaining is not None and p.remaining < 3 else 0)
            + float(os.getenv(p.name.upper() + "_COST_WEIGHT", "0"))
        )

    options = sorted(
        [p for p in providers if p.available() and p.fits(message)], key=cost
    )
    if not options:
        return [], "NO_ELIGIBLE_PROVIDER", details
    options = options[
        : max(1, min(2, int(os.getenv("AI_MAX_GENERATION_ATTEMPTS", "2"))))
    ]
    details.update(
        selected=options[0].name, fallback=options[1].name if len(options) > 1 else None
    )
    return options, "SYNTHESIS" if complex_query else "SHORT_FACT", details


def conflict(sources):
    facts = {}
    for s in sources:
        for line in re.split(r"(?<=[.!?])\s+|\n", s["excerpt"]):
            for label in ("deadline", "minimum cgpa", "refund period", "minimum age"):
                if label in line.lower() and re.search(r"\d", line):
                    facts.setdefault(label, set()).add(
                        tuple(re.findall(r"\d+(?:\.\d+)?", line))
                    )
    return any(len(values) > 1 for values in facts.values())


def verify(raw, sources, intent):
    """Extractive contract rejects changed names, negations, dates, pages and numbers."""
    try:
        claims = json.loads(raw)["claims"]
        if not isinstance(claims, list) or not 1 <= len(claims) <= 10:
            return
        lines = []
        ids = set()
        for claim in claims:
            if set(claim) != {"source", "quote"}:
                return
            i = claim["source"]
            quote = claim["quote"]
            if (
                type(i) is not int
                or not 1 <= i <= len(sources)
                or not isinstance(quote, str)
                or len(quote) < 5
                or re.search(r"\[\d+\]|https?://|<|>", quote)
            ):
                return
            s = sources[i - 1]
            if quote not in re.split(r"(?<=[.!?])\s+|\n", s["excerpt"].strip()):
                return
            ids.add(s["document"])
            lines.append(f"- {quote} [{i}]")
        if intent == "MULTI_DOCUMENT_COMPARISON" and len(ids) < 2:
            return
        return "\n".join(lines)
    except (ValueError, KeyError, TypeError, IndexError):
        return


def excerpts(sources, reason):
    intro = "Authorized excerpts · Cloud generation is unavailable or disabled for this request."
    if reason == "COMBINED":
        intro = "Supporting document excerpts"
    if reason == "NO_ELIGIBLE_PROVIDER":
        intro = "No cloud model is available. Here are the relevant excerpts."
    if conflict(sources):
        intro = "These sources may disagree. Check each version before relying on a requirement."
    return (
        intro
        + "\n\n"
        + "\n\n".join(
            f"- {s['title']} (v{s['version']}) [{i}]\n{s['excerpt']}"
            for i, s in enumerate(sources, 1)
        )
    )
