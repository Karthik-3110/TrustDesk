import asyncio
import json
import logging
import re
from time import monotonic
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func

from app.api import exchange
from app.core.config import settings
from app.db.ai import Chat, Citation, Decision, Knowledge, Passage, Turn, Usage
from app.db.database import SessionLocal
from app.db.models import Attachment, Document, Tenant, User
from app.services.ai import access, models, records, retrieval
from app.services.ai import router as rules
from app.services.ai.access import require
from app.services.ai.index import now
from app.services.document_service import visible_documents
from app.services.public_library_service import _public_doc_filter


def application_answer(db, ctx, intent):
    r, s = ctx
    data = exchange.detail(db, r, s)
    files = [d for d in data["files"] if d["current"]]
    lines = [f"Application {data['code']} · {s.status.replace('_', ' ').title()}"]
    if intent == "MISSING_DOCUMENTS":
        missing = [
            item["name"]
            for i, item in enumerate(data["spec"]["requirements"])
            if item["required"] and not any(d["requirement"] == i for d in files)
        ]
        lines += ["Missing required files — " + (", ".join(missing) or "None")]
    elif intent == "ACCEPTED_DOCUMENTS":
        lines += [
            "Accepted files — "
            + (
                ", ".join(d["filename"] for d in files if d["decision"] == "ACCEPTED")
                or "None"
            )
        ]
    elif intent in ("REVIEWER_FEEDBACK", "APPLICATION_HISTORY"):
        entries = [
            f"{e['at']:%Y-%m-%d} · {e['action']} {e['feedback']}"
            for e in data["history"]
            if intent == "APPLICATION_HISTORY" or e["feedback"]
        ]
        lines += entries[-25:] or ["No reviewer comments recorded."]
    if intent not in ("APPLICATION_HISTORY", "ACCEPTED_DOCUMENTS", "DEADLINE"):
        lines += [
            f"{d['filename']} · {d['decision'].replace('_', ' ')} {d['feedback']}"
            for d in files
        ]
    if r.deadline:
        lines.append("Application deadline — " + r.deadline.isoformat())
    if s.correction_due:
        lines.append("Correction deadline — " + s.correction_due.isoformat())
    return "\n\n".join(lines)


def target(db, request, uid, b):
    user = require(db.get(User, uid)) if uid else None
    t, ctx = access.scope(db, request, user, b.scope, b.org, b.application)
    chat = None
    if uid:
        chat = require(
            db.query(Chat)
            .filter_by(
                id=b.chat,
                user_id=uid,
                tenant_id=t.id,
                application_id=b.application,
                scope=b.scope,
            )
            .first()
        )
    else:
        require(b.scope == "public" and b.chat is None)
    return t, ctx, user, chat


def read(request, uid, b, operation):
    with SessionLocal() as db:
        t, ctx, user, chat = target(db, request, uid, b)
        return operation(db, t, ctx, user, chat)


def previous(db, t, ctx, user, chat):
    if chat:
        last = (
            db.query(Turn)
            .filter_by(chat_id=chat.id)
            .order_by(Turn.created.desc())
            .first()
        )
        if last:
            ids = [
                i for (i,) in db.query(Citation.passage_id).filter_by(turn_id=last.id)
            ]
            selected = (last.record_context or {}).get("selected")
            if len(ids) == last.sources == len(access.resolve(db, t, ctx, user, ids)):
                return last.question, selected
    return "", None


def pending(db, t, ctx, user, personal):
    if personal:
        q = (
            db.query(Knowledge)
            .join(Attachment, Attachment.id == Knowledge.attachment_id)
            .filter(
                Attachment.submission_id == ctx[1].id,
                Attachment.current,
                Attachment.security.in_(exchange.CLEAR),
            )
        )
    else:
        q = (
            db.query(Knowledge)
            .join(Document, Document.id == Knowledge.document_id)
            .filter(
                Document.tenant_id == t.id,
                ~Document.archived,
                Document.scan_status == "safe",
                Document.origin == "member",
            )
        )
        if ctx and not isinstance(ctx, tuple):
            q = q.filter(
                Document.id.in_(
                    visible_documents(db, ctx).with_entities(Document.id).statement
                )
            )
        else:
            q = q.join(Tenant, Tenant.id == Document.tenant_id).filter(
                _public_doc_filter(is_authenticated=user is not None)
            )
    return bool(
        q.filter(
            ~Knowledge.excluded,
            Knowledge.status.in_(["QUEUED", "PROCESSING", "OUTDATED"]),
        ).first()
    )


def lookup(db, t, ctx, user, chat, question, vector, personal, stats):
    rankings = retrieval.search(db, t, ctx, user, personal, question, vector)
    keys = retrieval.fusion(*rankings)
    candidates = access.resolve(db, t, ctx, user, keys)
    stats.update(
        semantic=len(rankings[0]),
        keyword=len(rankings[1]),
        rrf=len(keys),
        indexed=access.authorized(db, t, ctx, user, personal)
        .with_entities(func.count(func.distinct(Passage.index_id)))
        .scalar(),
    )
    if not candidates:
        stats["pending"] = pending(db, t, ctx, user, personal)
    return candidates, set(map(str, rankings[1]))


def refresh(db, t, ctx, user, sources):
    current = access.resolve(db, t, ctx, user, [UUID(s["id"]) for s in sources])
    if current != sources:
        raise HTTPException(409, "Source access changed. Please ask again.")


def fingerprint(record):
    return models.digest(json.dumps(record, sort_keys=True))


def public_fields(record):
    return {
        key: record[key]
        for key in ("label", "cards", "suggestions", "selected")
        if key in record
    }


def history_record(db, t, ctx, user, m):
    ref = m.record_context
    if not ref or not ref.get("topics"):
        return {}
    current = records.answer(
        db, t, ctx, user, m.question, ref["topics"], ref.get("prior")
    )
    if fingerprint(current) == ref["digest"]:
        return public_fields(current)
    return None


def save(
    request,
    uid,
    b,
    intent,
    reason,
    details,
    uses,
    started,
    answer,
    route,
    sources,
    record,
    topics,
    stats,
    prior,
):
    with SessionLocal.begin() as db:
        t, ctx, user, chat = target(db, request, uid, b)
        refresh(db, t, ctx, user, sources)
        reference = None
        if record:
            current = records.answer(db, t, ctx, user, b.question, topics, prior)
            if current != record:
                raise HTTPException(
                    409, "Request information changed. Please ask again."
                )
            reference = {
                "topics": topics,
                "prior": prior,
                "selected": record["selected"],
                "digest": fingerprint(record),
            }
            answer = record["answer"] + ("\n\n" + answer if answer else "")
        elif route == "database":
            answer = application_answer(db, ctx, intent)
        stats.update(
            evidence=len(sources) + stats["records"],
            strategy=reason
            if reason
            in (
                "OUT_OF_SCOPE",
                "CLARIFICATION_REQUIRED",
                "INSUFFICIENT_EVIDENCE",
                "SERVICE_UNAVAILABLE",
            )
            else {
                "database": "DATABASE_DIRECT",
                "combined": "DATABASE_AND_DOCUMENTS",
                "excerpts": "DOCUMENT_RETRIEVAL",
                "groq": "GROQ_GENERATION",
                "gemini": "GEMINI_GENERATION",
                "abstain": "INSUFFICIENT_EVIDENCE",
            }[route],
            provider=route if route in ("groq", "gemini") else None,
            failure=uses[-1]["outcome"]
            if uses and uses[-1]["outcome"] != "VERIFIED"
            else reason
            if route == "abstain"
            else None,
        )
        details.update(stats)
        if settings.app_env == "development":
            logging.getLogger("uvicorn.error").info(
                "[AI] %s",
                json.dumps(
                    {
                        **stats,
                        "intent": intent,
                        "elapsed_ms": round((monotonic() - started) * 1000),
                    }
                ),
            )
        decision = Decision(
            intent=intent,
            route=route,
            reason=reason,
            latency=monotonic() - started,
            details=details,
        )
        db.add(decision)
        db.flush()
        db.add_all(Usage(decision_id=decision.id, **u) for u in uses)
        result = {
            "question": b.question,
            "answer": answer,
            "provider": route,
            "sources": sources,
            "created": now().isoformat(),
            **(public_fields(record) if record else {}),
        }
        if chat:
            chat.updated = now()
            if chat.title == "New conversation":
                chat.title = b.question[:70]
            turn = Turn(
                chat_id=chat.id,
                question=b.question,
                answer=answer,
                provider=route,
                sources=len(sources),
                record_context=reference,
            )
            db.add(turn)
            db.flush()
            db.add_all(
                Citation(turn_id=turn.id, number=i, passage_id=UUID(s["id"]))
                for i, s in enumerate(sources, 1)
            )
            result["id"] = str(turn.id)
        return result


async def run(request, uid, b):
    started = monotonic()
    yield {"progress": "Understanding your question"}
    q = b.question

    async def fetch(fn):
        return await asyncio.to_thread(read, request, uid, b, fn)

    stats = {
        "trace": str(uuid4()),
        "organization": b.org,
        "scope": b.scope,
        "resolution": "NONE",
        "knowledge": "DOCUMENTS",
        "records": 0,
        "indexed": None,
        "semantic": 0,
        "keyword": 0,
        "rrf": 0,
        "reranked": 0,
    }
    last, selected = await fetch(previous) if uid else (b.previous, b.selected_request)
    topics = records.intents(q, b.scope, last)
    intent = topics[0] if topics else rules.analyze(q, b.scope)
    record = None
    personal = intent in rules.DATABASE
    if topics and not personal:
        yield {"progress": "Checking organization records"}
        record = await fetch(
            lambda db, t, c, u, chat: records.answer(
                db, t, c, u, b.question, topics, selected
            )
        )
        stats.update(
            resolution=record["resolution"],
            records=len(record["cards"]) + int("ORGANIZATION_INFORMATION" in topics),
            knowledge="DATABASE",
            intents=topics,
        )
    elif personal:
        stats.update(resolution="MATCHED", records=1, knowledge="DATABASE")
    elif (
        last
        and re.search(
            r"\b(it|that|they|those|these|them|also|what about|and the)\b",
            q,
            re.IGNORECASE,
        )
        and last != q
    ):
        q = last[:250] + " " + q
    mixed = (
        record
        and record["resolution"] != "AMBIGUOUS"
        and (
            "ELIGIBILITY_REQUIREMENTS" in topics
            or re.search(
                r"\band\b.*\b(policy|policies|guidelines|cgpa|notices)\b",
                q,
                re.IGNORECASE,
            )
        )
    )
    if mixed:
        stats["knowledge"] = "DATABASE_AND_DOCUMENTS"
        q = re.split(r"\band\b", q, flags=re.IGNORECASE)[-1].strip()
        if record["selected"]:
            q = record["cards"][0]["title"] + " " + q
    sources = []
    degraded = False
    if not personal and (not record or mixed) and not rules.DANGEROUS.search(q):
        yield {"progress": "Searching authorized documents"}
        try:
            vector = await asyncio.to_thread(retrieval.vectorize, q)
            candidates, keywords = await fetch(
                lambda *args: lookup(
                    *args,
                    q,
                    vector,
                    False if mixed else rules.personal_query(q, b.scope),
                    stats,
                )
            )
            if candidates:
                yield {"progress": "Finding relevant sources"}
                candidates = [
                    s
                    for s in candidates
                    if not rules.DANGEROUS.search(s["excerpt"] + s["title"])
                ]
                stats["reranked"] = len(candidates)
                try:
                    sources = await asyncio.to_thread(retrieval.rank, q, candidates)
                except (ImportError, OSError, RuntimeError, ValueError):
                    degraded = True
                    sources = retrieval.rank(
                        q, [s for s in candidates if s["id"] in keywords], False
                    )
        except (ImportError, OSError, RuntimeError, ValueError):
            degraded = True
    if record:
        options, reason, details = (
            [],
            "DATABASE_DIRECT",
            {
                "documents": len({s["document"] for s in sources}),
                "verification": "N/A",
                "selected": None,
                "fallback": None,
            },
        )
        if record["resolution"] == "AMBIGUOUS":
            reason = "CLARIFICATION_REQUIRED"
        elif record["resolution"] == "OUT_OF_SCOPE":
            reason = "OUT_OF_SCOPE"
    else:
        if sources:
            yield {"progress": "Selecting an AI model"}
        options, reason, details = rules.route(
            intent, q, sources, b.consent and not degraded and q == b.question
        )
    uses = []
    route, answer = "abstain", rules.NOT_FOUND
    if record:
        route, answer = "database", ""
        if sources:
            route = "combined"
            answer = rules.excerpts(sources, "COMBINED")
        elif mixed:
            answer = (
                "No additional policy evidence was found."
                if not degraded
                else "Document search is temporarily unavailable."
            )
    elif reason == "APPLICATION_RECORD":
        route = "database"
    elif reason == "INSUFFICIENT_EVIDENCE":
        sources = []
        if degraded:
            reason, answer = (
                "SERVICE_UNAVAILABLE",
                "Document search is temporarily unavailable. Please retry.",
            )
        elif stats.get("pending"):
            answer = "Documents are still being indexed. Please try again shortly."
        elif not stats["indexed"]:
            answer = (
                rules.NOT_FOUND + " No indexed documents are available in this scope."
            )
    elif sources:
        route, answer = "excerpts", rules.excerpts(sources, reason)
        if rules.conflict(sources):
            options, reason = [], "CONFLICT"
            details.update(selected=None, fallback=None)
        for p in options:
            if not p.available():
                continue
            yield {"progress": "Generating an answer"}
            await fetch(lambda db, t, c, u, chat: refresh(db, t, c, u, sources))
            start = monotonic()
            usage = {"provider": p.name, "model": p.model, "tokens": None}
            uses.append(usage)
            try:
                raw, usage["tokens"] = await p.generate(rules.payload(q, sources))
            except Exception as exc:  # noqa: BLE001 - isolate failure and never expose exception text
                usage["outcome"] = p.failure(exc)
                continue
            finally:
                usage["latency"] = monotonic() - start
                p.latency = p.latency * 0.75 + usage["latency"] * 0.25
            yield {"progress": "Verifying sources"}
            verified = rules.verify(raw, sources, intent)
            if verified:
                p.failures = 0
                route, answer = p.name, verified
                usage["outcome"] = "VERIFIED"
                details["verification"] = "PASSED"
                break
            usage["outcome"] = "UNSUPPORTED"
            p.failures += 1
            details["verification"] = "FAILED"
            route, answer = "abstain", rules.UNVERIFIED
        if route == "abstain":
            sources = []
        elif uses and route == "excerpts":
            answer = rules.excerpts(sources, "NO_ELIGIBLE_PROVIDER")
    details["fallback_success"] = len(uses) > 1 and route in ("groq", "gemini")
    if sources and not uses:
        yield {"progress": "Verifying sources"}
    yield {
        "result": await asyncio.to_thread(
            save,
            request,
            uid,
            b,
            intent,
            reason,
            details,
            uses,
            started,
            answer,
            route,
            sources,
            record,
            topics,
            stats,
            selected,
        )
    }
