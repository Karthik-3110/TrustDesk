"""Content-only evidence. Return fixed group identifiers, never source excerpts."""

import re
import unicodedata

# Public aliases also drive the builder. These are never scored as document evidence.
ALIASES = {
    "RESUME": ["resume", "cv", "c v", "curriculum vitae"],
    "MARKSHEET": [
        "marksheet",
        "mark sheet",
        "marks sheet",
        "academic transcript",
        "transcript",
        "semester result",
        "semester results",
        "academic record",
        "exam result",
        "exam results",
        "examination result",
        "examination results",
        "semester marks",
    ],
    "CERTIFICATE": ["certificate", "certificates", "certification"],
    "OFFER_LETTER": [
        "offer letter",
        "offer of employment",
        "employment offer",
        "appointment letter",
        "internship offer",
    ],
    "COVER_LETTER": ["cover letter", "covering letter", "application letter"],
    "INVOICE": ["invoice", "billing statement"],
    "POLICY": ["policy", "company guidelines", "organization guidelines"],
}


def normalize(text):
    return " ".join(
        re.findall(
            r"[a-z0-9]+",
            unicodedata.normalize("NFKD", text.casefold())
            .encode("ascii", "ignore")
            .decode(),
        )
    )


def suggestions(name):
    phrase = " " + normalize(name) + " "
    return [
        key
        for key, terms in ALIASES.items()
        if any(" " + term + " " in phrase for term in terms)
    ]


# Each row is an independent signal. Synonyms and repeated headings count once.
HEADINGS = {
    "RESUME": {
        "EDUCATION": "education|educational background|academic qualifications|academic background|qualifications",
        "SKILLS": "skills|technical skills|core skills|technical expertise|technologies|skills and tools",
        "PROJECTS": "projects|personal projects|academic projects|selected projects|key projects",
        "ACHIEVEMENTS": "achievements|awards|honors and awards|awards and achievements",
        "EXPERIENCE": "experience|work experience|professional experience|employment history|work history",
        "CERTIFICATIONS": "certifications|licenses and certifications|courses and certifications",
        "INTERNSHIPS": "internships|internship experience",
        "PROFILE": "career objective|objective|professional summary|profile summary",
        "LANGUAGES": "languages|languages known",
        "RESPONSIBILITY": "positions of responsibility|leadership experience",
    },
    "POLICY": {
        "PURPOSE": "purpose|policy statement|purpose and scope",
        "SCOPE": "scope|applicability",
        "DEFINITIONS": "definitions|key definitions",
        "RESPONSIBILITIES": "responsibilities|roles and responsibilities",
        "COMPLIANCE": "compliance|enforcement|compliance and enforcement",
        "PROCEDURES": "procedures|procedure|terms and conditions",
        "EXCEPTIONS": "exceptions|exemptions",
        "REVISION": "revision history|version history",
    },
}
PHRASES = {
    "RESUME": {
        "PORTFOLIO": r"linkedin\.com/in|github\.com/|portfolio\s*:?\s*https?",
        "TECHNOLOGIES": r"programming languages|tech(?:nology)? stack|frameworks and tools",
        "DEGREE": r"b\.?\s?tech|bachelor of|master of|b\.?\s?sc|m\.?\s?tech",
        "DURATION": r"(?:19|20)\d{2}\s*(?:[-\u2013\u2014]|to)\s*(?:present|(?:19|20)\d{2})",
        "PROJECT_WORK": r"(?:built|developed|implemented|designed) (?:a |an )?(?:web|mobile|full stack|application|system|platform)",
    },
    "MARKSHEET": {
        "EXAM": r"semester|examinations?|academic year|academic transcript|marks? ?sheet",
        "SUBJECTS": r"subject code|course code|subject name|course title",
        "CREDITS": r"credits?|credit hours",
        "GRADE": r"grade points?|sgpa|cgpa|letter grade",
        "MARKS": r"marks obtained|maximum marks|max marks|total marks",
        "CANDIDATE": r"seat (?:no|number)|roll (?:no|number)",
    },
    "CERTIFICATE": {
        "TITLE": r"certificate of (?:course completion|achievement|completion|participation|appreciation|excellence|recognition|internship|merit)|(?:academic|internship|hackathon|participation|achievement|completion|course) certificate|(?:digital (?:achievement )?|achievement )badge",
        "AWARD": r"this is to certify|we hereby certify|certifies that|(?:has )?successfully (?:completed|participated|achieved)|has completed|participated in|awarded to|presented to|conferred upon|in recognition of|for completing|has demonstrated",
        "RECIPIENT": r"(?:recipient(?: name)?|awardee|participant name)\s*[:\-]\s*[^\W\d_]+",
        "ISSUER": r"issued by|issuing authority|issuer\s*:",
        "CREDENTIAL": r"(?:certificate|credential|verification) (?:no|number|id|identifier)",
        "DATE": r"completion date|date of (?:issue|completion)|course duration|(?:\d{1,2}[-/.]){2}\d{4}|\d{4}-\d\d-\d\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (?:\d{1,2},? )?20\d\d",
        "AUTHORIZATION": r"authori[sz]ed signatory|digitally signed|signature of|signed by",
    },
    "OFFER_LETTER": {
        "OFFER": r"offer of employment|offer letter|appointment letter|pleased to offer|offer you (?:the|a) (?:position|role)|employment offer",
        "START": r"joining date|date of joining|start date|commencement date",
        "PAY": r"compensation|salary|stipend|remuneration",
        "ROLE": r"reporting manager|report to|designation",
        "TERMS": r"employment terms|terms of employment|probation(?:ary)? period",
        "ACCEPTANCE": r"acceptance|accept this offer|sign and return",
    },
    "COVER_LETTER": {
        "SALUTATION": r"dear (?:hiring manager|recruiter|hiring team|sir|madam|selection committee)",
        "APPLICATION": r"i (?:am )?(?:writing to apply|apply|applying) for|interest in (?:the|this) (?:role|position|opportunity)|employment application|application for (?:the|a) position",
        "FIT": r"my (?:experience|background|skills|qualifications)|relevant qualifications|i believe my",
        "INTERVIEW": r"interview opportunity|opportunity to (?:interview|discuss)|discuss my qualifications",
        "THANKS": r"thank you for (?:considering|your consideration|your time)",
        "CLOSING": r"sincerely|yours faithfully|kind regards",
    },
    "INVOICE": {
        "INVOICE_ID": r"invoice (?:number|no|id)|tax invoice|invoice\s*#",
        "BILLING": r"billing address|bill to|billed to|gstin",
        "QUANTITY": r"qty|quantity",
        "PRICE": r"unit price|unit cost|price per unit",
        "TAX": r"subtotal|sub total|sales tax|tax amount|cgst|sgst",
        "TOTAL": r"grand total|amount payable|amount due|total due",
        "PAYMENT": r"payment terms|bank details|payment due",
    },
    "POLICY": {
        "EFFECTIVE": r"effective date|effective from",
        "POLICY": r"policy statement|this policy|company policy|privacy policy|employee policy|terms and conditions",
        "MANDATE": r"employees (?:must|shall|are required)|non[- ]compliance|disciplinary action",
    },
}
ANCHORS = {
    "MARKSHEET": {"SUBJECTS", "MARKS", "GRADE_TABLE"},
    "CERTIFICATE": {"TITLE", "CREDENTIAL", "AWARD"},
    "COVER_LETTER": {"APPLICATION", "SALUTATION"},
    "OFFER_LETTER": {"OFFER"},
    "INVOICE": {"INVOICE_ID", "TOTAL", "BILLING"},
    "POLICY": {"POLICY", "MANDATE", "EFFECTIVE", "NUMBERED_SECTIONS"},
}


def analyze(text):
    # Split table cells and wide column gaps for headings only. Keep original ML text.
    lines = re.split(r"[\n\r\t|]| {3,}", text)
    phrases = " ".join(text.casefold().split())
    groups = {k: [] for k in PHRASES}
    sections = []
    numbered = 0
    for line in lines:
        if len(line) > 120:
            continue
        numbered += bool(re.match(r"^\s*\d+(?:\.\d+)*[.)]\s+\w", line))
        title = normalize(re.sub(r"^\s*\d+[\d. )]*", "", line.split(":", 1)[0]))
        for kind, headings in HEADINGS.items():
            for key, options in headings.items():
                if title in options.split("|") and key not in groups[kind]:
                    groups[kind].append(key)
                    sections.append(key)
    for kind, patterns in PHRASES.items():
        used = []
        for key, pattern in patterns.items():
            for found in re.finditer(r"(?<!\w)(?:" + pattern + r")(?!\w)", phrases):
                if any(
                    found.start() < end and start < found.end() for start, end in used
                ):
                    continue
                groups[kind].append(key)
                used.append(found.span())
                break
    if numbered >= 3:
        groups["POLICY"].append("NUMBERED_SECTIONS")
    if (
        sum(
            bool(re.search(r"^\s*[A-Z]{2,5}\s?\d{2,4}\b.*\b[A-F][+-]?\s*$", line))
            for line in lines
        )
        >= 2
    ):
        groups["MARKSHEET"].append("GRADE_TABLE")
    if (
        sum(
            bool(re.search(r"\b\d+\s+\d+\.\d{2}\s+\d+\.\d{2}\s*$", line))
            for line in text.splitlines()
        )
        >= 2
    ):
        groups["INVOICE"].append("LINE_ITEMS")
    return {k: v for k, v in groups.items() if v}, sections


def supported(groups, minimum, thresholds=None):
    thresholds = thresholds or {"CERTIFICATE": 2}
    strong = []
    for kind, signals in groups.items():
        if len(signals) < thresholds.get(kind, minimum):
            continue
        if kind == "RESUME":
            headings = set(signals).intersection(HEADINGS[kind])
            if (
                len(headings) >= 2
                and headings.intersection(
                    {"EDUCATION", "EXPERIENCE", "PROJECTS", "INTERNSHIPS"}
                )
                and (len(headings) >= 3 or len(signals) >= 4)
            ):
                strong.append(kind)
        elif kind == "CERTIFICATE":
            # A generic date or signature alone cannot corroborate a title.
            evidence = set(signals)
            if (
                "AWARD" in evidence
                and evidence & {"TITLE", "CREDENTIAL", "ISSUER", "RECIPIENT"}
            ) or (
                "TITLE" in evidence and evidence & {"CREDENTIAL", "ISSUER", "RECIPIENT"}
            ):
                strong.append(kind)
        elif ANCHORS[kind].intersection(signals):
            strong.append(kind)
    return strong
