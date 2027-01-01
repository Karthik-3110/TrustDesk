"""Exercise the public chat endpoint against real isolated exchange records."""

from datetime import timedelta
from unittest.mock import AsyncMock

from document_helpers import draft, publish
from test_ai import CHAT, STREAM, ask, seed

from app.api import exchange
from app.db.ai import Decision, Knowledge, Passage
from app.db.database import SessionLocal
from app.db.models import DocumentRequest, Tenant, User
from app.services.ai import index, models, providers

TITLE = "Upload ur resume req"


def setup(flow, workspace):
    c, path, body = flow
    api, h, org = workspace
    body.update(title=TITLE, instructions="Use a readable copy.")
    body["requirements"][0].update(instructions="Include experience.", mb=2, files=2)
    rid = int(publish(c, path, body).split("/")[-1])
    with SessionLocal.begin() as db:
        t = db.get(Tenant, c.tid)
        t.website = "https://example.org/careers"
        t.description = "Student careers office"
        t.public_contact_email = "contact@example.org"
        t.public_contact_enabled = True
        due = db.get(DocumentRequest, rid).deadline
    return api, h, {"org": org["organization_id"], "scope": "public"}, rid, due


def test_requests_without_documents_or_cloud(flow, workspace, monkeypatch):
    api, _h, b, rid, due = setup(flow, workspace)
    for name in ("GROQ", "GEMINI"):
        monkeypatch.delenv(name + "_API_KEY", raising=False)
    monkeypatch.setattr(models, "embed", lambda _: 1 / 0)
    for i, q in enumerate(
        [
            "What is the deadline for Upload ur resume req?",
            "When is the last date to upload my resume?",
            "Resume request deadline?",
            "What is the deadline?",
            "wht is deadline for Upload your resume request",
            "When does it close?",
            "Last date to apply?",
            "Till when can I apply?",
            "When should I submit?",
            "When will registration end?",
            "What is the due date?",
            "Deadline for resume submission?",
            "When does this request expire?",
            "Last date for resme request",
        ]
    ):
        result = ask(api, {**b, "consent": bool(i % 2)}, q=q)
        assert result["provider"] == "database" and TITLE in result["answer"], (
            q,
            result,
        )
        assert due.strftime("%d %B %Y at %H:%M:%S UTC") in result["answer"]
        card = result["cards"][0]
        assert (
            card["deadline"] == due.isoformat()
            and card["link"] == f"/apply/{rid}"
            and card["can_apply"]
        )
    for q in [
        "How can I apply?",
        "Which documents are required?",
        "Can I upload a PDF?",
        "What is the maximum file size?",
        "what docs do i need",
    ]:
        result = ask(api, b, q=q)
        assert all(
            x in result["answer"]
            for x in [
                "Resume",
                "PDF",
                "2 MB",
                "Maximum files 2",
                "Optional",
                "Include experience.",
            ]
        ), result
    for q in [
        "What applications are currently open?",
        "Which requests are currently open?",
        "can i still apply",
        "how to apply",
    ]:
        assert ask(api, b, q=q)["cards"][0]["id"] == rid
    for q in [
        "Tell me about this organization.",
        "What is the official website?",
        "What is this organization about?",
    ]:
        text = ask(api, b, q=q)["answer"]
        assert "https://example.org/careers" in text and "contact@example.org" in text
    with SessionLocal.begin() as db:
        db.get(Tenant, flow[0].tid).public_contact_enabled = False
        decision = db.query(Decision).order_by(Decision.created.desc()).first()
        assert (
            decision.details["strategy"] == "DATABASE_DIRECT"
            and decision.details["semantic"] == 0
        )
    assert "contact@example.org" not in ask(api, b, q="contact email")["answer"]


def test_resolution_history_and_revocation(flow, workspace, monkeypatch):
    c, path, body = flow
    api, h, b, rid, _due = setup(flow, workspace)
    for p in providers.providers:
        monkeypatch.setenv(p.name.upper() + "_API_KEY", "dummy")
        monkeypatch.setattr(p, "generate", AsyncMock(side_effect=AssertionError))
    b.update(chat=c(CHAT, "guest", b)["id"], consent=True)
    guest = h["guest"]
    assert ask(api, b, guest, "What requests are available?")["selected"] == rid
    other = int(
        publish(c, path, {**body, "title": "Research resume request"}).split("/")[-1]
    )
    for q in ["What is the deadline?", "What documents do I need?", "How can I apply?"]:
        assert ask(api, b, guest, q)["selected"] == rid
    ambiguous = ask(api, b, guest, "Resume request deadline?")
    assert len(ambiguous["cards"]) == 2 and not ambiguous["selected"]
    assert "deadline for **Research" in ask(api, b, guest, f"R{other:03}")["answer"]
    assert ask(api, b, guest, "Which docs are required?")["selected"] == other
    assert (
        ask(api, b, guest, "Deadline for upload your resume request")["selected"] == rid
    )
    with SessionLocal.begin() as db:
        db.get(DocumentRequest, rid).visibility = "PRIVATE"
    history = c(CHAT + "/" + b["chat"] + "?org=" + b["org"], "guest")
    assert not history[-1]["sources"] and TITLE not in history[-1]["answer"]
    for p in providers.providers:
        p.generate.assert_not_awaited()
    assert not ask(api, b, guest, f"Deadline for R{rid:03}")["cards"]
    assert ask(api, b, guest, "What is the deadline?")["selected"] == other


def test_visibility_and_expiry(flow, workspace):
    c, path, body = flow
    api, _h, org = workspace
    b = {"org": org["organization_id"], "scope": "public"}
    publish(c, path, {**body, "visibility": "PRIVATE"})
    c(path + "/requests", body=body)
    assert (
        ask(api, b, q="What is the deadline?")["answer"]
        == "This organization currently has no available document requests."
    )
    api, _h, b, rid, due = setup(flow, workspace)
    with SessionLocal.begin() as db:
        db.get(DocumentRequest, rid).deadline = exchange.now() - timedelta(hours=1)
    card = ask(api, b, q="Deadline for resume request")["cards"][0]
    assert card["status"] == "EXPIRED" and not card["can_apply"]
    assert not ask(api, b, q="Which applications are open?")["cards"]
    with SessionLocal.begin() as db:
        r = db.get(DocumentRequest, rid)
        r.deadline = due
        r.start = exchange.now() + timedelta(hours=1)
    assert ask(api, b, q="When does it open?")["cards"][0]["status"] == "SCHEDULED"
    with SessionLocal.begin() as db:
        other = Tenant(
            name="Other office",
            slug=f"other-office-{rid}",
            organization_type="Education",
            official_email=db.get(User, c.owner).email,
            verification="verified",
            status="active",
            created_by_user_id=c.owner,
            public_discoverable=True,
            public_portal_enabled=True,
        )
        db.add(other)
        db.flush()
        other_id = other.organization_id
        db.get(Tenant, c.tid).public_discoverable = False
    assert api.post(STREAM, json={**b, "question": "deadline"}).status_code == 404
    assert not ask(api, {**b, "org": other_id}, q=f"Deadline for R{rid:03}")["cards"]


def test_personal_records_and_combined_evidence(flow, workspace):
    c, _path, _body = flow
    api, h, b, rid, due = setup(flow, workspace)
    sid = int(draft(c, f"/api/exchange/apply/{rid}").split("/")[-1])
    personal = {**b, "scope": "personal", "application": sid}
    assert api.post(CHAT, json=personal, headers=h["guest"]).status_code == 422
    assert (
        api.post(
            STREAM, json={**personal, "question": "status"}, headers=h["stranger"]
        ).status_code
        == 422
    )
    did, pid = seed(
        workspace,
        "Internship guidelines",
        "Internship eligibility requirements. The internship policy requires a minimum CGPA of 7.5. Upload your resume to apply.",
    )
    for q in [
        "Summarize the published internship guidelines.",
        "What is the minimum CGPA according to the policy?",
        "What is the application deadline and what are the eligibility requirements?",
    ]:
        result = ask(api, b, q=q)
        assert "7.5" in result["answer"] and result["sources"][0]["id"] == str(pid), (
            result
        )
        if "deadline" in q:
            assert (
                result["provider"] == "combined"
                and result["cards"][0]["deadline"] == due.isoformat()
            )
    with SessionLocal.begin() as db:
        db.delete(db.get(Passage, pid))
    index.backfill(repair_only=True)
    with SessionLocal() as db:
        k = db.query(Knowledge).filter_by(document_id=did).one()
        assert k.status == "QUEUED"
        assert index.work(k.id)
    assert ask(api, b, q="What is the minimum CGPA according to the policy?")["sources"]


def test_two_public_organizations_and_followups(flow, workspace):
    from app.db.ai import Chat
    from app.db.models import Membership

    c, path, body = flow
    api, h, a, rid, due = setup(flow, workspace)
    with SessionLocal.begin() as db:
        t = Tenant(
            name="Second office",
            slug=f"second-office-{rid}",
            organization_type="Education",
            official_email=db.get(User, c.owner).email,
            verification="verified",
            status="active",
            created_by_user_id=c.owner,
            public_discoverable=True,
            public_portal_enabled=True,
        )
        db.add(t)
        db.flush()
        db.add(
            Membership(tenant_id=t.id, user_id=c.owner, role="owner", status="active")
        )
        b = {"org": t.organization_id, "scope": "public"}
        old = Chat(tenant_id=c.tid, user_id=c.owner, scope="internal", title="Private")
        db.add(old)
        db.flush()
        old_id = str(old.id)
    assert api.get(CHAT + "/" + old_id, params=a, headers=h["owner"]).status_code == 404
    publish(
        c,
        path.replace(a["org"], b["org"]),
        {
            **body,
            "title": "Research intake",
            "requirements": [{**body["requirements"][0], "name": "Proposal"}],
            "deadline": (due + timedelta(days=5)).isoformat(),
        },
    )
    seed(workspace, "Internship guidelines", "Internships run for six weeks.")
    seed(workspace, "Staff only", "Private staff handbook.", False)
    did, pid = seed(
        workspace,
        "Bhavesh resume",
        "Bhavesh works in data science. Technical skills: Python and SQL. Certifications: Data analytics.",
    )
    _, other = seed(
        (api, h, {"organization_id": b["org"]}),
        "Travel policy",
        "Travel claims require receipts.",
    )
    assert api.get("/api/ai/sources/" + str(other), params=a).status_code == 404
    assert api.get("/api/ai/sources/" + str(pid), params=b).status_code == 404
    assert "receipts" in ask(api, b, q="Explain the travel policy")["answer"]
    assert "Proposal" in ask(api, b, q="What documents are required?")["answer"]
    assert ask(api, b, q="Deadline?")["cards"][0]["deadline"] != due.isoformat()
    cid = c(CHAT, "guest", a)["id"]
    assert api.get(CHAT + "/" + cid, params=b, headers=h["guest"]).status_code == 404
    assert api.get(CHAT, params=b, headers=h["guest"]).json() == []
    a["chat"] = cid
    intro = ask(api, a, h["guest"], "Tell me about Bhavesh.")
    assert intro["sources"][0]["document"] == did
    skills = ask(api, a, h["guest"], "What are his technical skills?")
    assert "Python" in skills["answer"] and "Certifications" not in skills["answer"]
    assert (
        "analytics"
        in ask(api, a, h["guest"], "What certifications does he have?")["answer"]
    )
    seed(workspace, "Another resume", "Programming skills include Java.")
    ambiguous = ask(
        api, {"org": a["org"], "scope": "public"}, q="Summarize this resume."
    )
    assert ambiguous["clarify"] and len(ambiguous["sources"]) == 2
    with SessionLocal.begin() as db:
        from app.db.models import Document

        db.get(Document, did).visibility = "public_authenticated"
    assert api.get("/api/ai/sources/" + str(pid), params=a).status_code == 404
