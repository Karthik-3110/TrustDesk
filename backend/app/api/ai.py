import asyncio
import json
import logging
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import defer

from app.core.security import (
    Actor,
    bearer_scheme,
    get_current_user,
    get_firebase_claims,
    get_verified_firebase_claims,
)
from app.core.superadmin import require_superadmin
from app.core.tenant import OrganizationAccess, permitted
from app.db.ai import Chat, Citation, Decision, Turn, Usage
from app.db.ai import Knowledge as K
from app.db.ai import Passage as P
from app.db.database import DB
from app.db.models import Document as D
from app.db.models import DocumentVersion as V
from app.db.models import Tenant, User
from app.services.ai import access, assistant, index, models, providers
from app.services.ai.access import require
from app.services.document_service import get_tenant_document, visible_documents

router = APIRouter(prefix="/api", tags=["AI"])


def visitor(
    db: DB,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
):
    if credentials is None:
        return None
    return get_current_user(
        get_verified_firebase_claims(get_firebase_claims(credentials)), db
    )


Visitor = Annotated[User | None, Depends(visitor)]
Admin = Annotated[OrganizationAccess, Depends(permitted("organization.update"))]
Page = Annotated[int, Query(ge=1, le=100000)]
Scope = Literal["public"]
Org = Annotated[str, Field(min_length=1, max_length=50)]


class Context(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scope: Scope
    org: Org


class Ask(Context):
    question: str = Field(min_length=2, max_length=600)
    previous: str = Field("", max_length=600)
    chat: UUID | None = None
    consent: bool = False
    request_id: UUID | None = None
    recent_documents: list[Annotated[str, Field(min_length=1,max_length=80)]] = Field(default_factory=list,max_length=5)
    recent_ambiguous: bool = False
    selected_document: str | None = Field(None, min_length=1, max_length=80)
    selected_request: int | None = Field(None, gt=0, le=2147483647)


class Rename(BaseModel):
    title: str = Field(min_length=1, max_length=90, pattern=r"\S")


class Feedback(BaseModel):
    helpful: bool


def owned(db, user, cid, org):
    t = access.scope(db, user, "public", org)
    chat = require(
        db.query(Chat)
        .filter_by(
            id=cid, tenant_id=t.id, user_id=user.id, scope="public", application_id=None
        )
        .first()
    )
    return chat, t


@router.post("/ai/conversations")
def create(b: Context, user: Actor, db: DB):
    t = access.scope(db, user, b.scope, b.org)
    chat = Chat(user_id=user.id, tenant_id=t.id, scope=b.scope, application_id=None)
    db.add(chat)
    db.commit()
    return {"id": chat.id}


@router.get("/ai/conversations")
def conversations(
    user: Actor,
    db: DB,
    scope: Scope,
    org: Org,
    page: Page = 1,
    q: str = Query("", max_length=90),
):
    t = access.scope(db, user, scope, org)
    query = db.query(Chat).filter_by(
        user_id=user.id, tenant_id=t.id, scope=scope, application_id=None
    )
    return [
        {"id": c.id, "title": c.title, "updated": c.updated}
        for c in query.filter(Chat.title.icontains(q, autoescape=True))
        .order_by(Chat.updated.desc())
        .offset(20 * (page - 1))
        .limit(20)
    ]


@router.patch("/ai/conversations/{cid}")
def rename(cid: UUID, org: Org, b: Rename, user: Actor, db: DB):
    owned(db, user, cid, org)[0].title = b.title.strip()
    db.commit()
    return {"ok": True}


@router.delete("/ai/conversations/{cid}")
def remove(cid: UUID, org: Org, user: Actor, db: DB):
    db.delete(owned(db, user, cid, org)[0])
    db.commit()
    return {"ok": True}


@router.get("/ai/conversations/{cid}")
def history(cid: UUID, org: Org, user: Actor, db: DB, page: Page = 1):
    chat, t = owned(db, user, cid, org)
    turns = (
        db.query(Turn)
        .filter_by(chat_id=chat.id)
        .order_by(Turn.created.desc())
        .offset((page - 1) * 20)
        .limit(20)
        .all()
    )
    # Resolve each distinct passage only once per page, within this request.
    references = {m.id: [] for m in turns}
    for citation in (
        db.query(Citation)
        .filter(Citation.turn_id.in_(list(references)))
        .order_by(Citation.number)
    ):
        references[citation.turn_id].append(citation.passage_id)
    ids = {pid for values in references.values() for pid in values}
    allowed = {UUID(s["id"]): s for s in access.resolve(db, t, user, list(ids))}
    result = []
    cache={}
    for m in reversed(turns):
        sources = [allowed[key] for key in references[m.id] if key in allowed]
        extra = assistant.history_record(db, t, user, m,cache)
        valid = len(sources) == m.sources and extra is not None
        answer = m.answer
        if (
            valid
            and sources
            and any(s["excerpt"] in answer and len(s["excerpt"]) > 320 for s in sources)
        ):
            answer = assistant.rules.extract(
                m.question, sources, assistant.rules.analyze(m.question)
            )
        result.append(
            {
                "id": m.id,
                "question": m.question,
                "created": m.created,
                "provider": m.provider,
                "clarify": bool(valid and (m.record_context or {}).get("clarify")),
                "helpful": m.helpful,
                "answer": answer
                if valid
                else "The original sources are no longer available.",
                "sources": [assistant.compact(s) for s in sources] if valid else [],
                **(extra if valid else {}),
            }
        )
    return result


@router.post("/ai/messages/{mid}/feedback")
def feedback(mid: UUID, org: Org, b: Feedback, user: Actor, db: DB):
    m = require(db.get(Turn, mid))
    owned(db, user, m.chat_id, org)
    m.helpful = b.helpful
    db.commit()
    return {"ok": True}


@router.get("/ai/sources/{pid}")
def source(
    pid: UUID,
    user: Visitor,
    db: DB,
    org: Org,
    scope: Scope,
):
    t = access.scope(db, user, scope, org)
    item = require(access.resolve(db, t, user, [pid]))[0]
    return {
        **assistant.compact(item),
        "excerpt": item["excerpt"],
        "reader": "/explore/documents/" + item["document"],
    }


slots = asyncio.Semaphore(4)


@router.post("/ai/stream")
def stream(b: Ask, user: Visitor, db: DB):
    uid = user.id if user else None
    assistant.target(db, uid, b)
    db.rollback()
    if slots.locked():
        raise HTTPException(429, "Assistant busy. Retry shortly.")

    async def events():
        async with slots:
            try:
                async with asyncio.timeout(85):
                    async for event in assistant.run(uid, b):
                        yield json.dumps(event) + "\n"
            except Exception as exc:  # noqa: BLE001 - isolate failure and never expose exception text
                logging.getLogger("trustdesk.ai").warning(
                    "Assistant failed (%s)", type(exc).__name__
                )
                yield (
                    json.dumps(
                        {
                            "error": exc.detail
                            if isinstance(exc, HTTPException)
                            else "Information is temporarily unavailable. Please retry."
                            if isinstance(exc, SQLAlchemyError)
                            else "Assistant unavailable. Please retry."
                        }
                    )
                    + "\n"
                )

    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no","Cache-Control":"no-store"}
    )


@router.get("/organizations/{organization_id}/knowledge-base")
def knowledge(
    a: Admin,
    db: DB,
    page: Page = 1,
    q: str = Query("", max_length=120),
    status: str = Query("", max_length=20),
):
    counts = dict(
        db.query(P.index_id, func.count())
        .filter(
            P.tenant_id == a.tenant.id,
            P.document_id.isnot(None),
            P.model == models.MODEL,
            P.policy == models.POLICY,
        )
        .group_by(P.index_id)
        .all()
    )
    rows = (
        visible_documents(db, a)
        .join(Tenant, Tenant.id == D.tenant_id)
        .filter(
            access.public_documents(True), D.organization_id == a.tenant.organization_id
        )
        .add_entity(V)
        .add_entity(K)
        .options(defer(K.pending_pages))
        .outerjoin(V, D.current_version_id == V.id)
        .outerjoin(K, K.document_id == D.id)
        .order_by(D.created_at.desc())
    )
    totals = {
        "eligible": 0,
        "indexed": 0,
        "waiting": 0,
        "failed": 0,
        "restricted": 0,
        "chunks": 0,
    }
    items = []
    last = None
    for d, v, k in rows:
        state = k.status if k else "NOT_INDEXED"
        if not access.eligible(d, v) or k and k.excluded:
            state = "RESTRICTED"
        count = counts.get(k.id, 0) if k else 0
        if state == "READY" and not count:
            state = "OUTDATED"
        totals["eligible"] += int(state != "RESTRICTED")
        totals[
            {"READY": "indexed", "RESTRICTED": "restricted", "FAILED": "failed"}.get(
                state, "waiting"
            )
        ] += 1
        totals["chunks"] += count
        if k and k.indexed and (not last or k.indexed > last):
            last = k.indexed
        name = d.public_title or d.filename
        if q.lower() not in name.lower() or status and status != state:
            continue
        items.append(
            {
                "id": d.id,
                "title": name,
                "version": v.version_number if v else None,
                "visibility": d.visibility,
                "security": d.scan_status,
                "status": state,
                "chunks": count,
                "indexed": k and k.indexed,
                "excluded": bool(k and k.excluded),
                "cloud": bool(
                    k and k.cloud_version and k.cloud_version == d.current_version_id
                ),
                "attempts": k.attempts if k else 0,
                "error": k and k.error,
            }
        )
    return {
        "totals": totals,
        "last": last,
        "count": len(items),
        "items": items[(page - 1) * 20 : page * 20],
    }


@router.post("/organizations/{organization_id}/knowledge-base/{did}/{action}")
def manage(
    a: Admin,
    db: DB,
    did: str,
    action: Literal[
        "index",
        "reindex",
        "retry",
        "exclude",
        "restore",
        "approve-cloud",
        "disable-cloud",
    ],
):
    d = get_tenant_document(db, access=a, document_id=did)
    require(
        db.query(D.id)
        .join(Tenant, Tenant.id == D.tenant_id)
        .filter(
            D.id == d.id,
            access.public_documents(True),
            D.organization_id == a.tenant.organization_id,
        )
        .first()
    )
    k = index.enqueue(db, d.id)
    v = db.get(V, d.current_version_id) if d.current_version_id else None
    if action == "exclude":
        k.excluded = True
        k.cloud_version = k.lease = k.signature = k.pending_pages = None
        k.status = "RESTRICTED"
        db.query(P).filter_by(index_id=k.id).delete()
    elif action == "disable-cloud":
        k.cloud_version = None
    elif not access.eligible(d, v) or k.excluded and action != "restore":
        raise HTTPException(
            409, "This version is restricted. Check approval and security screening."
        )
    elif action == "approve-cloud":
        if d.visibility != "public_anonymous" or not v.is_current_published:
            raise HTTPException(
                409, "Only published, anonymous versions can be approved."
            )
        k.cloud_version = v.id
    else:
        if k.status == "PROCESSING":
            raise HTTPException(409, "Indexing in progress.")
        k.status = "QUEUED"
        k.attempts = 0
        k.error = k.lease = None
        k.due = index.now()
        k.excluded = False
        if action == "reindex":
            k.signature = None
    db.commit()
    return {"status": k.status}


@router.get("/admin/ai", dependencies=[Depends(require_superadmin)])
def metrics(db: DB):
    def distribution(column):
        return dict(db.query(column, func.count()).group_by(column).all())

    def latency(column):
        return [
            func.avg(column),
            func.percentile_cont(0.5).within_group(column),
            func.percentile_cont(0.95).within_group(column),
        ]

    stats = db.query(Decision).order_by(Decision.created.desc()).limit(30)
    return {
        "routes": distribution(Decision.route),
        "intents": distribution(Decision.intent),
        "outcomes": distribution(Usage.outcome),
        "questions": db.query(Decision).count(),
        "daily": {
            str(day): n
            for day, n in db.query(func.date(Decision.created), func.count())
            .group_by(func.date(Decision.created))
            .order_by(func.date(Decision.created).desc())
            .limit(30)
        },
        "latency": list(db.query(*latency(Decision.latency)).one()),
        "providers": [
            {
                "name": p.name,
                "configured": bool(p.key),
                "available": p.available(),
                "model": p.model,
                "latency": list(
                    db.query(*latency(Usage.latency))
                    .filter(Usage.provider == p.name)
                    .one()
                ),
                "calls": db.query(Usage).filter_by(provider=p.name).count(),
                "verified": db.query(Usage)
                .filter_by(provider=p.name, outcome="VERIFIED")
                .count(),
            }
            for p in providers.providers
        ],
        "fallbacks": db.query(Decision)
        .filter(Decision.details["fallback_success"].as_boolean())
        .count(),
        "tokens": db.query(func.sum(Usage.tokens)).scalar(),
        "helpful": db.query(Turn).filter_by(helpful=True).count(),
        "unhelpful": db.query(Turn).filter_by(helpful=False).count(),
        "failed": db.query(K).filter_by(status="FAILED").count(),
        "recent": [
            dict(
                time=d.created,
                reason=d.reason,
                route=d.route,
                intent=d.intent,
                latency=d.latency,
                **d.details,
            )
            for d in stats
        ],
    }
