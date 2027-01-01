"""End-to-end public answers against synthetic, screened publications."""
import json
from statistics import mean
from time import perf_counter

from test_ai import CHAT, STREAM, seed
from test_ai_records import setup

from app.services.ai import models


def test_conversation(flow, workspace):
    api, headers, context, _, due = setup(flow, workspace)
    user = headers["guest"]
    context["chat"] = flow[0](CHAT, "guest",context)["id"]
    doc,_ = seed(workspace, "Bhavesh Resume", "Bhavesh works at Atlas. Technical skills: Python and SQL. Certifications: Analytics. Experience: five years at Atlas.")
    seed(workspace,"Morgan Resume","Morgan builds games. Technical skills: Java. Certifications: Design.")
    policy,_ = seed(workspace,"Travel Policy","Staff must keep receipts for travel.")
    models.rerank("warm",["warm"])
    date=due.strftime("%d %B %Y")
    cases=[
        ("Hi!", "Hello", None),
        ("What does this organization do?", "Student careers",None),
        ("What applications are available?", "1 available",None),
        ("What is the deadline?",date,None),
        ("What documents do I need?","Resume",None),
        ("Can I upload a PDF?","PDF is accepted",None),
        ("What is the maximum file size?","2 MB",None),
        ("How can I apply?", "verified account",None),
        ("Last date for resume submission?",date,None),
        ("Tell me about Bhavesh.","Atlas",doc),
        ("What are his technical skills?","Python",doc),
        ("What certifications does he have?", "Analytics",doc),
        ("Summarize his experience.", "five years",doc),
        ("What skills does he have?", "Python",doc),
        ("What skills does he have?", "Python",doc),
        ("Tell me about Bhavesh's resume.","Atlas",doc),
        ("Summarize this resume.","Atlas",doc),
        ("What is mentioned in the travel policy?", "receipts",policy),
        ("Explain it.", "receipts",policy),
        ("When is the due date?",date,None),
    ]
    times, checks, sizes=[],[],[]
    for i,(q,expected,did) in enumerate(cases):
        start=perf_counter()
        res=api.post(STREAM,headers=user,json={**context,"question":q})
        times.append(round((perf_counter()-start)*1000,1))
        sizes.append(len(res.content))
        result=json.loads(res.text.splitlines()[-1]).get("result",{})
        docs={s["document"] for s in result.get("sources",[])}
        answer=result.get("answer","")
        checks.append((expected in answer, docs==({did} if did else set()),result.get("provider"),bool(answer)))
        if not all(checks[-1][:2]):
            print("miss",i,checks[-1],answer[:130])
    print("conversation", checks,"ms",times,"mean",mean(times),"p95",sorted(times)[18],"mean bytes",mean(sizes))
    assert all(hit and cited for hit,cited,_,_ in checks)
    history=api.get(CHAT+"/"+context["chat"],params={"org":context["org"]},headers=user).json()
    assert [m["question"] for m in history]==[case[0] for case in cases]
