import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.models import AiJob
from app.ai.provider import DeepSeek, DemoProvider, Pricing, YUAN, get_provider, prepare
from app.ai.sources import load_sources
from app.ai.worker import process_one
from app.db import database
from app.main import app
from app.models import Account, MaterialVersion
from test_ai import body, study
from test_catalog import catalog
from test_documents import pdf


def test_question_retrieval_and_scope(study):
    with Session(study) as db:
        req = body(db, purpose="explanation").model_copy(update={"question":"为什么会发生缺页中断？"})
        version = db.get(MaterialVersion, "version-a")
        version.pages = {str(i):"无关" for i in range(1, 11)} | {"11":"缺页中断发生在访问的页不在内存时。"}
        db.commit()
        sources = load_sources(db, "a", req)
        assert sources.fragments[0].ref.location == "page:11"
        data = json.loads(prepare(req, sources).messages[1]["content"])
        assert data["question"] == req.question
        assert "缺页中断" in data["sources"][0]["excerpt"]


def test_topic_pairs_break_ties_after_exact_matches(study):
    with Session(study) as db:
        req = body(db, purpose="explanation").model_copy(update={"knowledge_point_ids": ["树形遍历"]})
        version = db.get(MaterialVersion, "version-a")
        version.pages = {str(i): "无关" for i in range(1, 11)} | {"11": "二叉树的遍历", "12": "树形遍历"}
        db.commit()
        sources = load_sources(db, "a", req)
        assert [f.ref.location for f in sources.fragments[:2]] == ["page:12", "page:11"]


def setup_job(c):
    source = "/api/courses/demo-a-course/materials"
    v = c.post(source+"?filename=m.pdf",content=pdf()).json()
    version = c.get("/api/ai/consents/disclosure").json()["disclosureVersion"]
    assert c.post("/api/ai/consents",json={"accepted":True,"disclosureVersion":1}).status_code == 422
    response = c.post("/api/ai/consents",json={"accepted":True,"disclosureVersion":version})
    assert response.status_code == 200
    consent = response.json()
    return source+"/"+v["materialId"], {
        "courseId":"demo-a-course","purpose":"explanation","submissionId":"study",
        "question":"这是什么资料？","consentId":consent["consentId"],
        "expectedConsentVersion":consent["version"],"materialVersionIds":[v["materialVersionId"]]
    }


def test_private_cards_and_feedback(catalog, monkeypatch):
    c,tokens = catalog
    monkeypatch.setenv("STUDYMATE_AI_PROVIDER","demo")
    source,req = setup_job(c)
    url = "/api/ai/jobs"
    bank = "/api/ai/study?courseId=demo-a-course"
    assert c.post(url,json={**req,"question":" "}).status_code == 422
    job = c.post(url,json=req).headers["location"]
    assert c.post(url,json=req).headers["location"] == job
    assert c.post(url,json={**req,"question":"changed"}).status_code == 409
    assert c.get(job+"/study").status_code == 404
    for db in app.dependency_overrides[database]():
        assert process_one(db.get_bind(), DemoProvider())
    item = c.get(job+"/study").json()[0]
    assert item["demo"] and item["question"] == req["question"]
    mark = job+"/items/"+item["id"]
    assert c.put(mark+"x",json={"saved":True}).status_code == 404
    assert not c.put(mark,json={"feedback":"helpful"}).json()["saved"]
    assert c.get(bank).json()["cards"] == []
    for _ in range(2):
        assert c.put(mark,json={"saved":True}).json()["verificationStatus"] == "aiUnverified"
    assert len(c.get(bank).json()["cards"]) == 1
    c.post("/api/session",json={"token":tokens[1]})
    assert c.get(bank).status_code == c.get(job+"/study").status_code == 404
    assert c.put(mark,json={"saved":False}).status_code == 404
    c.post("/api/session",json={"token":tokens[0]})
    assert not c.put(mark,json={"feedback":"incorrect"}).json()["saved"]
    assert c.put(mark,json={"saved":True}).status_code == 409
    assert c.put(mark,json={"feedback":"helpful","saved":True}).json()["saved"]
    assert c.delete(source).status_code == 200
    assert c.get(bank).json()["cards"] == []
    assert c.get(job+"/study").status_code == c.put(mark,json={"saved":True}).status_code == 404


def test_trial_guard_at_queue_and_send(catalog, monkeypatch):
    c,_ = catalog
    provider = DeepSeek("mock-only", "mock-model", Pricing(YUAN,YUAN))
    monkeypatch.setitem(app.dependency_overrides,get_provider,lambda:provider)
    monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","other")
    monkeypatch.setattr(provider, "generate", lambda *_: (_ for _ in ()).throw(AssertionError()))
    for db in app.dependency_overrides[database]():
        db.add(Account(user_id="demo-a", username="trial", password_hash="unused"))
        db.commit()
        assert c.post("/api/ai/consents",json={"accepted":True,"disclosureVersion":2}).status_code == 403
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","trial")
        _,req = setup_job(c)
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","other")
        assert c.post("/api/ai/jobs",json=req).status_code == 403
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","trial")
        assert c.post("/api/ai/jobs",json=req).status_code == 202
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","other")
        assert process_one(db.get_bind(), provider)
        job = db.scalar(select(AiJob))
        assert job.status == "blocked" and job.sent_at is None
