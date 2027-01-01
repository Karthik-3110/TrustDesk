import asyncio
import json
import logging
import re
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import HTTPException

from app.core.config import settings
from app.db.ai import Chat, Citation, Decision, Knowledge, Turn, Usage
from app.db.database import SessionLocal
from app.db.models import Document, Tenant, User
from app.services.ai import access, models, records, retrieval
from app.services.ai import router as rules
from app.services.ai.access import require
from app.services.ai.index import now
from app.services.public_library_service import _public_doc_filter


def compact(s):
    return {
        key: s[key] for key in ("id", "document", "title", "version", "page", "link")
    }


def target(db, uid, b):
    user = require(db.get(User, uid)) if uid else None
    t = access.scope(db, user, b.scope, b.org)
    chat = None
    if uid:
        chat = require(
            db.query(Chat)
            .filter_by(
                id=b.chat,
                user_id=uid,
                tenant_id=t.id,
                application_id=None,
                scope=b.scope,
            )
            .first()
        )
    else:
        require(b.scope == "public" and b.chat is None)
    return t, user, chat


def read(uid, b, operation):
    with SessionLocal() as db:
        t, user, chat = target(db, uid, b)
        return operation(db, t, user, chat)


def previous(db, t, user, chat):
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
            current = access.resolve(db, t, user, ids)
            if len(ids) == last.sources == len(current) and (
                not selected
                or records.visible(db, t).filter(records.Request.id == selected).first()
            ):
                docs = {s["document"] for s in current}
                return (
                    last.question,
                    selected,
                    next(iter(docs)) if len(docs) == 1 else None,
                )
    return "", None, None


def lookup(db, t, user, chat, question, vector, document, stats):
    rankings = retrieval.search(
        db, t, user, question, vector, document=document, stats=stats
    )
    keys = retrieval.fusion(*rankings)
    candidates = access.resolve(db, t, user, keys)
    stats.update(semantic=len(rankings[0]), keyword=len(rankings[1]), rrf=len(keys))
    if not candidates:
        statuses = set(
            db.scalars(
                db.query(Knowledge.status)
                .join(Document, Document.id == Knowledge.document_id)
                .join(Tenant, Tenant.id == Document.tenant_id)
                .filter(
                    Document.tenant_id == t.id,
                    ~Knowledge.excluded,
                    _public_doc_filter(is_authenticated=user is not None),
                )
                .distinct()
                .statement
            )
        )
        stats.update(
            pending=bool(statuses & {"QUEUED", "PROCESSING", "OUTDATED"}),
            indexed="READY" in statuses,
        )
    else:
        stats["indexed"] = True
    return candidates, set(map(str, rankings[1]))


def refresh(db, t, user, sources):
    current = access.resolve(db, t, user, [UUID(s["id"]) for s in sources])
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


def history_record(db, t, user, m):
    ref = m.record_context
    if not ref or not ref.get("topics"):
        return {}
    current = records.answer(db, t, user, m.question, ref["topics"], ref.get("prior"))
    if fingerprint(current) == ref["digest"]:
        return public_fields(current)
    return None


def save(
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
        t, user, chat = target(db, uid, b)
        refresh(db, t, user, sources)
        reference = {"clarify": True} if reason == "CLARIFICATION_REQUIRED" else None
        if record:
            current = records.answer(db, t, user, b.question, topics, prior)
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
                "combined": "COMBINED_RESPONSE",
                "excerpts": "LOCAL_EXTRACTIVE",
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
                        "elapsed_ms": round((perf_counter() - started) * 1000),
                    }
                ),
            )
        decision = Decision(
            intent=intent,
            route=route,
            reason=reason,
            latency=perf_counter() - started,
            details=details,
        )
        db.add(decision)
        db.flush()
        db.add_all(Usage(decision_id=decision.id, **u) for u in uses)
        result = {
            "question": b.question,
            "answer": answer,
            "provider": route,
            "sources": [compact(s) for s in sources],
            "clarify": reason == "CLARIFICATION_REQUIRED",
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


async def run(uid, b):
    started = perf_counter()
    q = b.question

    async def fetch(fn):
        start = perf_counter()
        result = await asyncio.to_thread(read, uid, b, fn)
        stats["database_ms"] = round(
            stats.get("database_ms", 0) + (perf_counter() - start) * 1000, 2
        )
        return result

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
    last, selected, prior_doc = (
        await fetch(previous) if uid else (b.previous, b.selected_request, None)
    )
    document = b.selected_document
    topics = records.intents(q, last)
    intent = topics[0] if topics else rules.analyze(q)
    record = None
    if topics:
        yield {"progress": "Checking organization records"}
        record = await fetch(
            lambda db, t, u, chat: records.answer(
                db, t, u, b.question, topics, selected
            )
        )
        stats.update(
            resolution=record["resolution"],
            records=len(record["cards"]) + int("ORGANIZATION_INFORMATION" in topics),
            knowledge="DATABASE",
            intents=topics,
        )
    elif (
        last
        and last != q
        and re.search(
            r"\b(he|she|him|her|his|it|that|they|those|these|them|also|what about|and the|this resume|this document|this notice)\b",
            q,
            re.IGNORECASE,
        )
    ):
        document = document or prior_doc
        if not document:
            q = last[:180] + " " + q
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
    if (not record or mixed) and not rules.DANGEROUS.search(q):
        yield {"progress": "Searching public documents"}
        try:
            # Avoid initializing ML runtimes for an empty public library.
            ready = models.load.cache_info().currsize or await fetch(
                lambda db, t, u, chat: (
                    access.authorized(db, t, u).with_entities(Knowledge.id).first()
                )
            )
            start = perf_counter()
            vector = await asyncio.to_thread(retrieval.vectorize, q) if ready else None
            stats["embedding_ms"] = round((perf_counter() - start) * 1000, 2)
            degraded = bool(ready) and vector is None
            candidates, keywords = await fetch(
                lambda *args: lookup(
                    *args,
                    q,
                    vector,
                    document,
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
                    start = perf_counter()
                    sources = await asyncio.to_thread(
                        retrieval.rank,
                        q,
                        candidates,
                        focused=bool(stats.get("title_matches")),
                    )
                    stats["rerank_ms"] = round((perf_counter() - start) * 1000, 2)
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
        options, reason, details = rules.route(
            intent,
            q,
            sources,
            b.consent and not degraded and not document and q == b.question,
        )
    uses = []
    route, answer = "abstain", rules.NOT_FOUND
    if record:
        route, answer = "database", ""
        if sources:
            route = "combined"
            answer = rules.extract(b.question, sources, rules.analyze(b.question))
        elif mixed:
            answer = (
                "No additional policy evidence was found."
                if not degraded
                else "Document search is temporarily unavailable."
            )
    elif (
        stats.get("title_matches", 0) > 1
        and intent != "MULTI_DOCUMENT_COMPARISON"
        and len({s["document"] for s in sources}) > 1
    ):
        reason = "CLARIFICATION_REQUIRED"
        answer = "Which document do you mean?"
        sources = list({s["document"]: s for s in sources}.values())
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
                rules.NOT_FOUND + " No published documents are available to search."
            )
    elif sources:
        route, answer = "excerpts", rules.extract(q, sources, intent)
        if rules.conflict(sources):
            options, reason = [], "CONFLICT"
            details.update(selected=None, fallback=None)
        for p in options:
            if not p.available():
                continue
            yield {"progress": "Generating an answer"}
            await fetch(lambda db, t, u, chat: refresh(db, t, u, sources))
            start = perf_counter()
            usage = {"provider": p.name, "model": p.model, "tokens": None}
            uses.append(usage)
            try:
                raw, usage["tokens"] = await p.generate(rules.payload(q, sources))
            except Exception as exc:  # noqa: BLE001 - isolate failure and never expose exception text
                usage["outcome"] = p.failure(exc)
                continue
            finally:
                usage["latency"] = perf_counter() - start
                p.latency = p.latency * 0.75 + usage["latency"] * 0.25
            yield {"progress": "Verifying sources"}
            start = perf_counter()
            verified = rules.verify(raw, sources, intent, q)
            stats["verification_ms"] = round((perf_counter() - start) * 1000, 2)
            if verified:
                p.failures = 0
                route, answer = p.name, verified
                usage["outcome"] = "VERIFIED"
                details["verification"] = "PASSED"
                break
            usage["outcome"] = "UNSUPPORTED"
            p.failures += 1
            details["verification"] = "FAILED"
        if answer == rules.NOT_FOUND:
            route, reason = "abstain", "INSUFFICIENT_EVIDENCE"
        if (
            uses
            and route == "excerpts"
            and uses[-1]["outcome"] in ("RATE_LIMIT", "TIMEOUT", "UNAVAILABLE")
        ):
            answer += (
                "\n\nGeneration limit reached. Showing local results."
                if uses[-1]["outcome"] == "RATE_LIMIT"
                else "\n\nGeneration unavailable. Showing local results."
            )
    if sources and reason != "CLARIFICATION_REQUIRED" and answer != rules.NOT_FOUND:
        # Keep only cited passages and preserve first-mention order.
        cited = list(
            dict.fromkeys(
                int(i)
                for i in re.findall(r"\[(\d{1,3})\]", answer)
                if 0 < int(i) <= len(sources)
            )
        )
        if cited:
            sources = [sources[i - 1] for i in cited]
            mapping = {old: new for new, old in enumerate(cited, 1)}
            answer = re.sub(
                r"\[(\d{1,3})\]",
                lambda m: f"[{mapping[int(m[1])]}]" if int(m[1]) in mapping else "",
                answer,
            )
    details["fallback_success"] = len(uses) > 1 and route in ("groq", "gemini")
    if sources and not uses:
        yield {"progress": "Verifying sources"}
    yield {
        "result": await asyncio.to_thread(
            save,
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
