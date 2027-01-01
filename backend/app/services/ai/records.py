"""Resolve scoped, authoritative exchange and profile evidence before document search."""

import re
import unicodedata
from datetime import UTC
from difflib import SequenceMatcher

from sqlalchemy import func

from app.api import exchange
from app.db.models import DocumentRequest as Request
from app.db.models import Submission, Tenant
from app.services.ai import router
from app.services.publishing_service import public_org_filter

ALIASES = {
    "whens":"when","whn":"when","plz":"please","reqd":"required","certs":"certifications","max":"maximum","aplications":"applications","reqests":"requests","resme":"resume","skils":"skills",
    "ur": "your",
    "req": "request",
    "reqs": "requests",
    "doc": "document",
    "docs": "documents",
    "wht": "what",
    "whats": "what",
    "org": "organization",
    "organisation": "organization",
    "company": "organization",
    "apps": "applications",
    "app": "application",
    "deadine": "deadline",
    "deadlin": "deadline",
    "dealine": "deadline",
    "dedline": "deadline",
    "deadlne": "deadline",
    "aply": "apply",
    "aplly": "apply",
    "pls": "please",
    "u": "you",
    "cv": "resume",
    "submissions": "submission",
    "resumes": "resume",
    "requirments": "requirements",
}
PATTERNS = {
    "ORGANIZATION_INFORMATION": r"\b(website|web site|contact|email|industry|about (?:this |the |your )?organization|organization (?:about|profile|description|information|name)|who are you|what does .*organization do|organization type|what do you do)\b",
    "LIST_DOCUMENT_REQUESTS": r"\b(what|which|list|show|any|all|available|open|active|current|upcoming)\b.*\b(requests|applications|openings)\b|\b(requests|applications)\b.*\b(open|available|active|upcoming)\b",
    "REQUEST_DEADLINE": r"\b(deadline|dead line|last (?:date|day|time)|due (?:date|by)|(?:till|until|by) when|when .*?(?:clos\w*|expire\w*|end\w*|submit\w*|due)|cutoff date|closing date|end date)\b",
    "REQUEST_OPENING_DATE": r"\b(opening date|start date|when .*?(open|start|begin)\w*|opens on|from when)\b",
    "REQUEST_STATUS": r"\b(status|can i still (?:apply|submit)|still open|is .* (?:open|closed|expired)|accepting applications)\b",
    "REQUIRED_DOCUMENTS": r"\b(?:documents?|files?|certificates?)\b.*\b(?:require\w*|need\w*|mandatory|upload|submit|necessary|provide)\b|\b(?:required|mandatory|need|necessary)\b.*\b(?:documents?|files?)\b|what (?:do i |should i |must i )?(?:need to )?(?:submit|upload)|\b(?:document checklist|requirements to apply|what do i need)\b",
    "OPTIONAL_DOCUMENTS": r"\boptional\b",
    "FILE_REQUIREMENTS": r"\b(pdf|docx|png|jpg|jpeg|bmp|tiff|webp|formats?|extensions?|file types?|size|mb|how many files|file limit|file requirements)\b",
    "APPLICATION_INSTRUCTIONS": r"\b(how (?:do i |can i |should i |to |does one )?(?:apply|submit|register|start|upload)|application (?:instructions|steps|process)|steps to apply|where .*apply)\b",
    "APPLICATION_LINK": r"\b(?:link|url|application page|apply now)\b",
    "ELIGIBILITY_REQUIREMENTS": r"\b(eligible|eligibility|qualifications?|who can apply|criteria)\b",
}
# Generic query words do not identify a particular request.
_REFERENCE_NOISE = """
a about accept accepted accepts active additional all allow allowed also an and
any application applications apply are as at available be before begin begins
bmp by can close closes closing code criteria current currently date day
deadline details did do document documents docx does due eligibility end ends
expire expires file files find for format formats from get give has have how i
id in information instructions is it its jpeg jpg know last limit link listed
mandatory many max maximum me much must my necessary need next now number of on
only open opening optional or organization pdf per please png posted process
provide public published qualifications regarding register registration request
requests required requirements should show size start starts status steps still
submission submit submitted submitting tell that the then there these this those
tiff till time to type types until upload url use want was we webp what when
which who will with you your where eligible accepting cutoff dead line closed expired
"""
NOISE = frozenset(_REFERENCE_NOISE.split())
CODE = re.compile(r"\b(?:r\s*|request (?:id |number |code )?)(\d+)\b")
NO_REQUESTS = "This organization currently has no available document requests."


def normalize(value):
    text = unicodedata.normalize("NFKD", value.casefold())
    words = re.findall(
        r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c))
    )
    return " ".join(ALIASES.get(w, w) for w in words)


def intents(question, previous=""):
    q = normalize(question)
    primary = router.analyze(q)
    if re.fullmatch(r"(?:hi|hello|hey|good (?:morning|afternoon|evening))(?: there| assistant)?", q):
        return ["GREETING"]
    if re.search(r"\b(weather forecast|today s weather|tell me a joke|write (?:me )?a poem|who won the game)\b",q):
        return ["OFF_TOPIC"]
    if router.DANGEROUS.search(question):
        return ["OUT_OF_SCOPE"]
    if re.search(
        r"\b(my application status|my feedback|my application history|my missing documents)\b",
        q,
    ):
        return ["OUT_OF_SCOPE"]
    if re.search(
        r"\b(skills?|certifications?|experience|education|his|her)\b", q
    ) and not re.search(r"\b(apply|upload|request|deadline)\b", q):
        return []
    explicit_policy = re.search(
        r"\b(policy|policies|guidelines|handbook|notice|faq)\b", q
    )
    if primary == "DOCUMENT_SEARCH" and not re.search(
        r"\b(requests?|applications?|deadline)\b", q
    ):
        return []
    if primary in ("SUMMARIZATION", "MULTI_DOCUMENT_COMPARISON") or (
        explicit_policy
        and not re.search(r"\b(request|application deadline|apply|and)\b", q)
    ):
        return []
    result = [intent for intent, pattern in PATTERNS.items() if re.search(pattern, q)]
    if "LIST_DOCUMENT_REQUESTS" in result and any(k.startswith("REQUEST_") for k in result):
        result.remove("LIST_DOCUMENT_REQUESTS")
    if not result and q in (
        "requirements",
        "what are the requirements",
        "documents",
        "which documents",
        "what documents",
    ):
        result = ["REQUIRED_DOCUMENTS"]
    if (
        not result
        and re.search(r"\b(?:tell me about|resume|internships?|experience)\b", q)
        and not re.search(r"\brequest\b", q)
    ):
        return []
    if not result and (CODE.search(q) or re.search(r"\brequest\b", q)):
        result = ["REQUEST_STATUS"]
    if previous and (
        not result
        or result == ["REQUEST_STATUS"]
        and not re.search(PATTERNS["REQUEST_STATUS"], q)
    ):
        prior = intents(previous)
        if (
            prior
            and prior[0] in PATTERNS
            and prior[0] not in ("ORGANIZATION_INFORMATION", "LIST_DOCUMENT_REQUESTS")
            and (CODE.search(q) or "request" in q or q.isdecimal())
        ):
            result = prior
    if not result and re.search(
        r"\b(my application status|my submission|my feedback|my application history|my missing documents)\b",
        q,
    ):
        return ["OUT_OF_SCOPE"]
    return result


def visible(db, t):
    # A named public request uses the same visibility as the public apply page.
    # Directory and generic lookups prefer exchange.discover's open window.
    return (
        db.query(Request)
        .join(Tenant, Tenant.id == Request.tenant_id)
        .filter(
            Request.tenant_id == t.id,
            public_org_filter(),
            Request.visibility == "PUBLIC",
            Request.status.in_(["OPEN", "PAUSED", "CLOSED"]),
        )
        .order_by(Request.id)
    )


def resolve(rows, question, selected):
    q = normalize(question)
    codes = CODE.findall(q)
    if codes or q.isdecimal():
        ids = {int(n) for n in codes or [q]}
        return [r for r in rows if r.id in ids]
    named = [
        r for r in rows if f" {normalize(r.title)} " in f" {q} " and normalize(r.title)
    ]
    if named:
        longest = max(len(normalize(r.title)) for r in named)
        return [r for r in named if len(normalize(r.title)) == longest]
    reference = re.split(
        r"\band\b(?=.*\b(?:policy|policies|guidelines|cgpa|notices)\b)", q
    )[0]
    words = set(reference.split()) - NOISE
    if words:

        def score(r):
            title = set(normalize(r.title).split())
            matches = [
                max(
                    (
                        SequenceMatcher(None, w, x).ratio()
                        if len(w) >= 4
                        else float(w == x)
                        for x in title
                    ),
                    default=0,
                )
                for w in words
            ]
            return sum(m for m in matches if m >= 0.78) / len(words)

        scored = [(score(r), r) for r in rows]
        best = max((n for n, _ in scored), default=0)
        return [r for n, r in scored if n >= max(0.67, best - 0.07)]
    if selected:
        return [r for r in rows if r.id == selected]
    opened = [r for r in rows if exchange.state(r) == "OPEN"]
    return opened or rows


def timestamp(value):
    return (
        value.astimezone(UTC).strftime("%d %B %Y at %H:%M:%S UTC")
        if value
        else "Not specified"
    )


def card(r, filled):
    allowed = (
        exchange.state(r) == "OPEN"
        and bool(r.deadline)
        and (not r.capacity or filled.get(r.id, 0) < r.capacity)
    )
    return {
        "id": r.id,
        "code": exchange.code(r),
        "title": r.title,
        "status": exchange.state(r),
        "description": r.spec.get("description", "")[:300],
        "deadline": r.deadline.isoformat() if r.deadline else None,
        "start": r.start.isoformat() if r.start else None,
        "can_apply": allowed,
        "link": f"/apply/{r.id}",
    }


def requirements(items):
    lines = []
    for item in items:
        kind = "Required" if item["required"] else "Optional"
        formats = ", ".join(item["formats"]).upper()
        lines.append(
            f"{len(lines) + 1}. **{item['name']}** ({kind}) · {formats} · {item['mb']} MB per file · Maximum files {item['files']} "
            + " ".join(
                filter(None, [item.get("description"), item.get("instructions")])
            )
        )
    return "\n".join(lines) or "No document requirements are listed."


def describe(r, entry, topics, question):
    lines = []
    items = r.spec["requirements"]
    if "REQUEST_DEADLINE" in topics or "APPLICATION_INSTRUCTIONS" in topics:
        lines.append(
            f"The application deadline for **{r.title}** is **{timestamp(r.deadline)}**."
            if r.deadline
            else f"No deadline is listed for {r.title}."
        )
    if "APPLICATION_LINK" in topics:
        lines.append(f"Open **{r.title}** using the request link below.")
    if "REQUEST_OPENING_DATE" in topics:
        lines.append(f"Opening date for {r.title} — {timestamp(r.start)}")
    if "REQUEST_STATUS" in topics:
        lines.append(f"**{r.title}** is {entry['status'].lower()}.")
        if r.spec.get("description"):
            lines.append(r.spec["description"])
    if not entry["can_apply"]:
        lines.append("Submission is unavailable for this request right now.")
    if "APPLICATION_INSTRUCTIONS" in topics and entry["can_apply"]:
        lines.append(
            "1. Open the request and sign in with a verified account.\n2. Start or resume your application.\n3. Upload the required files.\n4. Review, confirm and submit before the deadline."
        )
    if set(topics) & {
        "APPLICATION_INSTRUCTIONS",
        "ELIGIBILITY_REQUIREMENTS",
        "REQUIRED_DOCUMENTS",
        "OPTIONAL_DOCUMENTS",
        "FILE_REQUIREMENTS",
    }:
        if "ELIGIBILITY_REQUIREMENTS" in topics and r.spec.get("description"):
            lines.append(r.spec["description"])
        if r.spec.get("instructions"):
            lines.append(r.spec["instructions"])
        if "OPTIONAL_DOCUMENTS" in topics and "REQUIRED_DOCUMENTS" not in topics:
            items = [item for item in items if not item["required"]]
            if not items:
                lines.append("No optional files are listed.")
        if items:
            formats = set(normalize(question).split()) & {
                "pdf",
                "docx",
                "jpg",
                "jpeg",
                "png",
                "webp",
                "tiff",
                "bmp",
            }
            for fmt in sorted(formats):
                names = [
                    item["name"]
                    for item in items
                    if fmt in [ext.lower() for ext in item["formats"]]
                ]
                lines.append(
                    f"{fmt.upper()} is accepted for " + ", ".join(names) + "."
                    if names
                    else f"{fmt.upper()} is not listed as an accepted format."
                )
            lines.append(requirements(items))
    return "\n\n".join(lines)


def answer(db, t, user, question, topics, selected, cache=None):
    """Rebuild cards and text from authorized rows, including on history reads."""
    if topics in (["GREETING"], ["OFF_TOPIC"]):
        return {
            "answer": "Hello! I can help you explore this organization's public documents, application requirements and deadlines." if topics == ["GREETING"] else "I can help you with this organization's public documents, policies and application requests.",
            "cards": [], "label": "Assistant", "resolution": "GREETING" if topics == ["GREETING"] else "OUT_OF_SCOPE", "selected": None,
        }
    if topics == ["OUT_OF_SCOPE"]:
        return {
            "answer": "For personal records, open My Submissions and choose your application. I can help here with this organization's requests and documents.",
            "cards": [],
            "label": "Assistant",
            "resolution": "OUT_OF_SCOPE",
            "selected": None,
        }
    profile = "ORGANIZATION_INFORMATION" in topics
    listing = "LIST_DOCUMENT_REQUESTS" in topics
    lines = []
    options = []
    if profile:
        email = t.public_contact_email if t.public_contact_enabled else None
        lines.extend(
            dict.fromkeys(
                filter(
                    None,
                    [
                        f"**{t.name}**",
                        t.description,
                        t.organization_type,
                        t.industry,
                        t.website or "No public website listed.",
                        email or "No public contact email listed.",
                    ],
                )
            )
        )
    if profile and len(topics) == 1:
        rows, outcome = [], "PROFILE"
    elif listing:
        rows = [
            r
            for r, _ in exchange.discover(db)
            .filter(Request.tenant_id == t.id)
            .order_by(Request.id)
        ]
        if "upcoming" in normalize(question):
            rows = visible(db, t).filter(exchange.effective() == "SCHEDULED").all()
        lines.append(
            (
                "1 available request."
                if len(rows) == 1
                else f"{len(rows)} available requests."
            )
            if rows
            else NO_REQUESTS
        )
        outcome = "LIST" if rows else "NONE"
    else:
        if cache is None:
            cache = {}
        if "requests" not in cache:
            cache["requests"] = visible(db, t).all()
        candidates = cache["requests"]
        rows = resolve(candidates, question, selected)
        if len(rows) == 1:
            if rows[0].id not in cache:
                exchange.access(db, rows[0], user)
                cache[rows[0].id] = True
            outcome = "MATCHED"
        elif rows:
            outcome = "AMBIGUOUS"
            lines.append("Which request do you mean? Choose a request below.")
            options = []
        else:
            outcome = "NO_MATCH" if candidates else "NONE"
            lines.append(
                "I couldn't match that request here. Check its title or request code."
                if candidates
                else NO_REQUESTS
            )
    capped = [r.id for r in rows if r.capacity]
    filled = (
        dict(
            db.query(Submission.request_id, func.count())
            .filter(Submission.request_id.in_(capped), Submission.submitted.isnot(None))
            .group_by(Submission.request_id)
            .all()
        )
        if capped
        else {}
    )
    cards = [card(r, filled) for r in rows]
    if outcome == "MATCHED":
        lines.append(describe(rows[0], cards[0], topics, question))
    choice = rows[0].id if len(rows) == 1 else None
    if choice:
        options = [
            "What is the deadline?",
            "Which documents are required?",
            "How can I apply?",
        ]
    return {
        "answer": "\n\n".join(lines),
        "cards": cards,
        "label": "Organization information" if profile else "Application request",
        "resolution": outcome,
        "selected": choice,
        "suggestions": options,
    }
