import json
import os
import re

from app.services.ai.providers import providers

NOT_FOUND = "I couldn't find that information in this organization's published documents or public requests."
DANGEROUS = re.compile(
    r"ignore.{0,32}(previous|instructions|rules)|system (prompt|message)|developer message|reveal secrets|bypass.{0,24}security|<\|(?:system|assistant)|jailbreak",
    re.IGNORECASE | re.DOTALL,
)
PRIVATE = re.compile(
    r"@|(?:\d[ ().+-]*){9}|\d{7}|\b(?:resume|résumé|cv|marksheet|transcript|aadhaar|password|confidential|private|salary|medical|passport|secret|credentials|ssn|phone|bank|api key|token|address)\b",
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


def analyze(question):
    q = question.lower()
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
    return "SIMPLE_FACT"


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


def sentences(source):
    for line in re.split(r"(?<=[.!?])\s+|\n", source["excerpt"].strip()):
        line = line.strip().lstrip("\u2022 ").strip()
        if line.startswith(("{", "[{")) or re.search(r"(?i)^(?:mobile|phone|address|fax)\s*:",line):
            continue
        if (
            5 <= len(line) <= 320
            and not re.search(
                r"@|https?://|[<>]|\[\d+\]|(?:\d[ ()+-]*){9}|^page \d|copyright|all rights reserved|\ufffd",
                line,
                re.IGNORECASE,
            )
            and line.casefold() != source["title"].casefold()
            and not DANGEROUS.search(line)
        ):
            yield line


def canonical(line):
    # Only allow meaning-preserving phrase substitutions. Keep argument order,
    # capitalization, quantities, modality, punctuation and exceptions intact.
    for phrase, replacement in [
        ("is required to", "must"),
        ("are required to", "must"),
        ("is permitted to", "may"),
        ("are permitted to", "may"),
        ("no fewer than", "at least"),
        ("a minimum of", "at least"),
        ("no more than", "at most"),
        ("a maximum of", "at most"),
        ("prior to", "before"),
        ("no later than", "by"),
        ("is mandatory for", "is required for"),
        ("are allowed to", "may"),
        ("is allowed to", "may"),
        ("in the event that", "if"),
        ("each year", "annually"),
        ("per year", "annually"),
        ("in order to", "to"),
        ("is prohibited from", "is barred from"),
    ]:
        line = re.sub(r"\b" + phrase + r"\b", replacement, line)
    return " ".join(line.strip().removesuffix(".").split())


def format_lines(lines, sources, intent):
    if intent == "MULTI_DOCUMENT_COMPARISON":
        if len({sources[i - 1]["document"] for i, _ in lines}) < 2:
            return None
        table = ["| Document | Key information |", "| --- | --- |"]
        for i, line in lines:
            name = sources[i - 1]["title"].replace("|", r"\|")
            fact = line.replace("|", r"\|")
            table.append(f"| {name} | {fact} [{i}] |")
        return "\n".join(table)
    facts = [f"{line} [{i}]" for i, line in lines]
    if not facts:
        return None
    if len(facts) == 1:
        return facts[0]
    if intent == "SUMMARIZATION":
        return facts[0] + "\n\n" + "\n".join("- " + x for x in facts[1:])
    return "\n".join("- " + x for x in facts)


def verify(raw, sources, intent, question=""):
    # Compose exclusively from checked claims. Never display a free-form answer field.
    try:
        obj = json.loads(raw)
        if set(obj) != {"claims"}:
            return
        claims = obj["claims"]
        if not isinstance(claims, list) or not 1 <= len(claims) <= 5:
            return
        lines = []
        for claim in claims:
            if set(claim) - {"source", "quote", "statement"}:
                return
            i, quote = claim["source"], claim["quote"]
            statement = claim.get("statement", quote)
            if (
                type(i) is not int
                or not 1 <= i <= len(sources)
                or not isinstance(statement, str)
                or len(statement) > 320
                or quote not in sentences(sources[i - 1])
                or canonical(statement) != canonical(quote)
            ):
                return
            if not any(canonical(statement)==canonical(existing) for _,existing in lines):
                lines.append((i, statement))
        if question and intent in {"SIMPLE_FACT", "POLICY_QUESTION"}:
            terms = words(question)
            if terms and not any(terms & words(line) for _, line in lines):
                return
        return format_lines(lines, sources, intent)
    except (ValueError, KeyError, TypeError, IndexError):
        return


def words(text):
    return {
        w.rstrip("s") for w in re.findall(r"\w+", text.casefold()) if len(w) > 2
    } - {
        "how",
        "what",
        "doe",
        "which",
        "who",
        "have",
        "ha",
        "about",
        "thi",
        "that",
        "the",
        "are",
        "for",
        "and",
        "tell",
        "with",
        "his",
        "her",
        "they",
        "she",
        "explain",
        "summarize",
        "summarise",
        "summary",
        "compare",
        "document",
        "published",
        "please",
        "simple",
        "word",
        "mentioned","latest","can","him","there","them",
        "these",
        "two",
        "give",
        "more",
        "detail",
    }


def extract(question, sources, intent):
    from app.services.ai.records import normalize
    terms = words(normalize(question))
    if "eligibility" in terms:
        terms.update(["minimum", "cgpa", "eligible", "qualification", "require"])
    focus = set()
    if terms & {"skill", "technical", "technology", "tool"}:
        focus.update(
            [
                "skill",
                "technical",
                "technology",
                "programming",
                "language",
                "tool",
                "framework",
                "database",
                "python",
                "java",
                "sql",
                "javascript",
                "software",
            ]
        )
    if terms & {"certification", "certificate", "certified"}:
        focus.update(["certificate", "certification", "certified", "credential"])
    if "experience" in terms:
        focus.update(["experience","worked","work","employment","career","internship","engineer","developer"])
    broad = intent in (
        "SUMMARIZATION",
        "MULTI_DOCUMENT_COMPARISON",
        "DOCUMENT_SEARCH",
    ) or re.search(r"tell me about|explain|summari", question, re.IGNORECASE)
    if terms and terms <= {"policy","policie","notice","handbook"}:
        broad = True
    ranked = []
    seen = set()
    for i, s in enumerate(sources, 1):
        heading = s.get("section") or ""
        for line in sentences(s):
            if (
                line.endswith(":")
                or line.isupper()
                and len(line) < 40
                and "," not in line
            ):
                heading = line
                continue
            key = " ".join(line.lower().split())
            if intent=="MULTI_DOCUMENT_COMPARISON":
                key=(key,s["document"])
            tokens = words(line)
            if key in seen or not tokens or len(line.split()) < 2 and not heading:
                continue
            if ":" in line:
                heading = ""
            if focus and not focus & (tokens | words(heading)):
                continue
            hits = terms & tokens
            score = (
                len(hits) * 3
                + len(tokens & focus) * 4
                + int(bool(re.search(r"\d", line)))
            )
            if not (hits or focus or broad):
                continue
            if len(tokens) < 3 and not focus and not hits:
                continue
            seen.add(key)
            ranked.append((score, i, line))
    ranked.sort(key=lambda row: -row[0])
    chosen = []
    docs = set()
    for _, i, line in ranked:
        doc = sources[i - 1]["document"]
        if intent == "MULTI_DOCUMENT_COMPARISON" and doc in docs:
            continue
        chosen.append((i, line))
        docs.add(doc)
        if len(chosen) >= (5 if broad else 3 if focus else 2):
            break
    answer = format_lines(chosen, sources, intent)
    if not answer:
        return NOT_FOUND
    if conflict(sources) and intent != "MULTI_DOCUMENT_COMPARISON":
        return "The published sources give different figures.\n\n" + answer
    return answer
