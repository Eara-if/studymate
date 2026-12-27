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


def test_summary_and_blank_topic_cover_long_english_document(study):
    with Session(study) as db:
        doc = db.get(MaterialVersion, "version-a")
        doc.pages = {str(i): "English lecture material. " * 160 for i in range(1, 14)}
        doc.pages["1"] = "Cover title. " * 80 + " Abstract. " + doc.pages["1"]
        doc.pages["12"] = "Closing part. " * 100 + " Conclusions. " + doc.pages["12"]
        db.commit()
        for purpose, question in [("explanation", "这篇论文主要讲解的是什么内容？"),
                                  ("explanation", "这份讲义的主题是什么？"),
                                  ("questionGeneration", None)]:
            req = body(db, purpose=purpose).model_copy(update={
                "knowledge_point_ids": [], "question": question})
            prepared = prepare(req, load_sources(db, "a", req))
            locations = [f.ref.location for f in prepared.fragments]
            assert len(set(locations)) == len(locations) and len(locations) >= 3
            assert {"page:1", "page:12"} <= set(locations)
            assert any(5 <= int(loc.split(":")[1]) <= 8 for loc in locations)
            data = json.loads(prepared.messages[1]["content"])
            if not question:
                assert "question" not in data
                assert data["composition"]["true_false"] == 1
                assert "Abstract" in data["sources"][0]["excerpt"]
                assert "Conclusions" in data["sources"][1]["excerpt"]


def test_specific_page_and_missing_page_never_fall_back_to_another_page(study):
    with Session(study) as db:
        doc = db.get(MaterialVersion, "version-a")
        doc.pages = {"1": "Unrelated", "15": "Specific topic"}
        db.commit()
        req = body(db, purpose="explanation")
        for text in ("解释第 15 页的内容", "summarize page 15"):
            sources = load_sources(db, "a", req.model_copy(update={"question": text}))
            assert [f.ref.location for f in sources.fragments] == ["page:15"]
        missing = load_sources(db, "a", req.model_copy(update={"question": "第99页"}))
        assert not missing.fragments and missing.warnings


def test_summary_samples_across_files_within_input_budget(study):
    from app.ai.provider import INPUT_LIMIT
    with Session(study) as db:
        doc = db.get(MaterialVersion, "version-a")
        doc.pages = {"1": "介绍" * 3000, "2": "内容" * 3000, "3": "结论" * 3000}
        db.add(MaterialVersion(id="second", material_id=doc.material_id, revision=2,
                               filename=doc.filename, created_at=doc.created_at, original=b"",
                               pages={"1": "另一份资料" * 200}, outcome=doc.outcome))
        db.commit()
        req = body(db, purpose="explanation").model_copy(update={
            "knowledge_point_ids": [], "question": "总结全文", "material_version_ids": [doc.id, "second"]})
        prepared = prepare(req, load_sources(db, "a", req))
        assert {f.ref.material_version_id for f in prepared.fragments} == {doc.id, "second"}
        assert sum(len(m["content"].encode()) for m in prepared.messages) + 256 <= INPUT_LIMIT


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
        assert c.get("/api/ai/access").json() == {"mode": "invited"}
        _,req = setup_job(c)
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","other")
        assert c.get("/api/ai/access").json() == {"mode": "inviteOnly"}
        assert c.post("/api/ai/jobs",json=req).status_code == 403
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","trial")
        assert c.post("/api/ai/jobs",json=req).status_code == 202
        monkeypatch.setenv("STUDYMATE_AI_TRIAL_USERNAME","other")
        assert process_one(db.get_bind(), provider)
        job = db.scalar(select(AiJob))
        assert job.status == "blocked" and job.sent_at is None
def test_preset_ai_sources_and_citations(catalog, monkeypatch):
    c, tokens = catalog
    monkeypatch.setenv("STUDYMATE_AI_PROVIDER", "demo")
    _, request = setup_job(c)
    for course in ("sample-course", "physics", "data-structures"):
        selection = f"/api/courses/{course}/selection"
        c.put(selection + "?selected=true").raise_for_status()
        path = f"/api/ai/catalog/{course}"
        source, = c.get(path).json()
        version = source["materialVersionId"]
        job = c.post("/api/ai/jobs", json={**request, "courseId": course,
                     "submissionId": course, "materialVersionIds": [version]})
        assert job.status_code == 202, job.text
        for db in app.dependency_overrides[database]():
            assert process_one(db.get_bind(), DemoProvider())
        result = job.headers["location"] + "/study"
        card = c.get(result).json()[0]
        ref = card["sourceRefs"][0]
        page = path + "/" + version + "/pages/" + ref["location"].split(":")[1]
        assert ref["materialVersionId"] == version and c.get(page).json()["text"]
        c.post("/api/session", json={"token": tokens[1]})
        assert c.get(result).status_code == 404
        c.post("/api/session", json={"token": tokens[0]})
        c.put(selection + "?selected=false").raise_for_status()
        assert c.get(page).status_code == c.get(result).status_code == 404

def test_submit_generated_answers(catalog, monkeypatch):
    c, tokens = catalog
    monkeypatch.setenv("STUDYMATE_AI_PROVIDER", "demo")
    _, req = setup_job(c)
    req.pop("question")
    req["purpose"] = "questionGeneration"
    job = c.post("/api/ai/jobs", json=req).headers["location"]
    for db in app.dependency_overrides[database]():
        assert process_one(db.get_bind(), DemoProvider())
        row = db.get(AiJob, job.split("/")[-1])
        sample = row.result["items"][0]
        cases = [
            ("single", "A", "B", "A"), ("multiple", ["A", "B"], ["A"], ["B", "A"]),
            ("trueFalse", False, True, False), ("fill", ["一", "二"], ["二", "一"], ["一", "二"]),
            ("short", ["要点"], "简答", "简答"),
        ]
        row.result = {**row.result, "items": [
            {**sample, "reviewTopic": "导数" if kind in ("single", "multiple") else kind,
             "type": kind, "id": kind, "options": ["A", "B", "C"], "answerOrPoints": key}
            for kind, key, _, _ in cases
        ]}
        db.commit()
    for kind, _, wrong, right in cases:
        path = job + "/items/" + kind + "/check"
        assert c.post(path, json={"answer": wrong}).json()["correct"] is (None if kind == "short" else False)
        assert c.post(path, json={"answer": right}).json()["correct"] is (None if kind == "short" else True)
    answer = c.post(path, json={"answer": "简答"}).json()
    rating = "/api/ai/assessments/" + str(answer["assessmentId"])
    for value in ("掌握", "部分掌握"):
        assert c.put(rating, json={"value": value}).status_code == 200
    report = c.get("/api/reports/weekly?courseId=demo-a-course").json()
    assert report["selfAssessments"] == 1
    assert next(a for a in report["attempts"] if a["category"] == "selfAssessment")["selfAssessment"] == "部分掌握"
    assert c.get("/api/reports/overview").json()["totals"]["selfAssessments"] == 1
    reviews = c.get("/api/reviews?courseId=demo-a-course").json()
    assert report["verified"]["possible"] == 4
    assert c.put(job + "/items/single", json={"feedback": "incorrect"}).status_code == 200
    assert c.put(job + "/items/short", json={"feedback": "incorrect"}).status_code == 200
    updated = c.get("/api/reports/weekly?courseId=demo-a-course").json()
    assert updated["verified"]["possible"] == 3 and updated["selfAssessments"] == 0
    assert len(reviews) == 3
    assert {row["knowledgePoint"] for row in reviews} == {"导数", "trueFalse", "fill"}
    path = job + "/items/multiple/check"
    repeated = c.post(path, json={"answer": ["B"]}).json()
    assert len(c.get("/api/reviews?courseId=demo-a-course").json()) == 3
    fallback = "/api/ai/reviews/" + repeated["reviewTaskId"] + "/questions"
    assert [card["id"] for card in c.get(fallback).json()] == ["multiple"]
    c.post("/api/session", json={"token": tokens[1]})
    assert c.get(fallback).status_code == 404
    assert c.post(path, json={"answer": "简答"}).status_code == 404
