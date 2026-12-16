from test_catalog import catalog
from test_community_files import root, settings, share, role
from test_documents import pdf

groups = root + "/circles"
base = dict(name="软工互助", tags=["软件工程", "数据结构"], intro="专业课答疑", notice="圈内公告")


def switch(c, tokens, i):
    c.post("/api/session", json={"token": tokens[i]})
    c.put(root+"/preferences", json={**settings, "nickname": "用户"+str(i)})


def create(c, **extra):
    c.put(root+"/preferences", json=settings)
    r = c.post(groups, json={**base, **extra})
    assert r.status_code == 201, r.text
    return groups+"/"+r.json()["id"]


def test_join_gates_and_management(catalog):
    c,tokens = catalog
    assert c.get(groups).status_code == 403
    path = create(c, question="专业简称", answers=["SE","软工"])
    assert c.post(groups, json=base).status_code == 409
    assert c.delete(path+"/members/me").status_code == 409
    switch(c,tokens,1)
    directory = c.get(groups).json()
    assert "answers" not in directory[0] and not directory[0]["notice"]
    assert c.get(path+"/posts").status_code == 403
    assert c.put(path,json=base).status_code == 403
    assert c.post(path+"/join",json={"answer":"错"}).status_code == 403
    assert c.post(path+"/join",json={"answer":" se "}).status_code == 200
    assert c.get(groups).json()[0]["notice"] == base["notice"]
    assert c.get(path+"/members").status_code == 403
    switch(c,tokens,0)
    target = path+"/members/"+c.get(path+"/members").json()[0]["id"]
    assert c.delete(target).status_code == 200
    switch(c,tokens,1)
    assert c.get(path+"/posts").status_code == c.post(path+"/join",json={"answer":"SE"}).status_code == 403
    switch(c,tokens,0)
    assert c.post(target+"/unblock").status_code == 200
    switch(c,tokens,1)
    for _ in range(5):
        assert c.post(path+"/join",json={"answer":"？"}).status_code == 403
    assert c.post(path+"/join",json={"answer":"SE"}).status_code == 429


def test_circle_files_and_posts_are_isolated(catalog):
    c,tokens = catalog
    path = create(c)
    cid = path.split("/")[-1]
    other = create(c, name="别的圈子")
    switch(c,tokens,1)
    c.put("/api/courses/data-structures/selection?selected=true")
    assert c.get(groups+"?q=软件工程").json()[0]["matched"] == ["数据结构"]
    data = dict(courseId=None,circleId=cid,category="问题求助",description="栈是什么", tags=["计组"])
    assert share(c,{},**data).status_code == 403
    assert c.post(path+"/join",json={}).status_code == 200
    post = share(c,{},**data).json()["id"]
    assert c.get(root).json()["posts"] == []
    assert c.get(path+"/posts",params={"q":"#计组"}).json()[0]["status"]=="published"
    assert not c.get(path+"/posts",params={"category":"经验交流"}).json()
    file_post = share(c, {"A/a.pdf":pdf()}, courseId=None,circleId=cid,submissionId="s2").json()["id"]
    review = root+"/reviews/"+file_post
    assert c.get(root+"/reviews?circleId="+cid).status_code == 403
    switch(c,tokens,0)
    assert not c.get(other+"/posts").json()
    pending = c.get(root+"/reviews?circleId="+cid).json()
    file = root+"/files/"+pending[0]["files"][0]["id"]
    assert c.get(file).status_code == 200
    assert c.post(review,json={"decision":"approve"}).status_code == 200
    comment = dict(text="明白",parentId=post,submissionId="reply")
    assert c.post(root+"/posts",json=comment).status_code == 201
    assert len(c.get(path+"/posts").json()) == 3
    assert c.get(root).json()["posts"] == []
    switch(c,tokens,1)
    assert c.get(root).json()["points"] == 1
    assert c.delete(path+"/members/me").status_code == 200
    assert c.get(file).status_code == 404
    assert c.post(root+"/posts",json=comment).status_code == 404
    assert c.delete(root+"/posts/"+post).status_code == 200
    assert c.get(root).json()["points"] == 1
    assert c.delete(root+"/posts/"+file_post).status_code == 200
    assert c.get(root).json()["points"] == 0


def test_license_controls_for_import_and_ai(catalog, monkeypatch):
    c,tokens = catalog
    monkeypatch.setenv("STUDYMATE_AI_PROVIDER","demo")
    path = create(c)
    cid = path.split("/")[-1]
    switch(c,tokens,1)
    c.post(path+"/join",json={})
    for i in range(3):
        share(c,{"docs/test.pdf":pdf()},courseId=None,circleId=cid,submissionId=str(i),
              allowImport=i>=1,allowAI=i==2,title=str(i))
    switch(c,tokens,0)
    consent=c.post("/api/ai/consents",json={"accepted":True,"disclosureVersion":2}).json()
    for post in c.get(root+"/reviews?circleId="+cid).json():
        url=path+"/files/"+post["files"][0]["id"]+"/import"
        target={"courseId":"demo-a-course"}
        assert c.post(url,json=target).status_code==404
        c.post(root+"/reviews/"+post["id"],json={"decision":"approve"})
        assert c.post(url,json={"courseId":"demo-b-course"}).status_code==403
        if post["title"]=="0":
            assert c.post(url,json=target).status_code==403
            continue
        data=c.post(url,json=target).json()
        version=data["materialVersionId"]
        assert c.post(url,json=target).json()["materialVersionId"]==version
        assert share(c,{},courseId=None,circleId=cid,versions=[version]).status_code==403
        r=c.post("/api/ai/jobs",json={**target,"materialVersionIds":[version],"purpose":"explanation",
            "question":"主题","consentId":consent["consentId"],"expectedConsentVersion":consent["version"],
            "submissionId":post["id"]})
        assert r.status_code==(202 if post["title"]=="2" else 404)


def test_explicit_contribution_two_checks_and_dispute(catalog):
    from app.db import database
    from app.main import app
    from app.models import User
    from app.seed import issue_session
    c,tokens = catalog
    path=create(c)
    cid=path.split("/")[-1]
    role("demo-a")
    role("demo-b")
    switch(c,tokens,1)
    c.put("/api/courses/sample-course/selection?selected=true")
    c.post(path+"/join",json={})
    meta=dict(courseId=None,circleId=cid,category="题库分享",stem="求导",answer="2x",description="仅限圈内的说明")
    private=share(c,{},**meta).json()["id"]
    public=share(c,{},**meta,publicCourseId="sample-course",submissionId="other").json()["id"]
    assert not c.get(root+"/questions?check=true").json()
    switch(c,tokens,0)
    bank=root+"/questions"
    for post in (private,public):
        assert c.post(root+"/reviews/"+post,json={"decision":"approve"}).status_code==200
    assert [x["id"] for x in c.get(bank+"?check=true").json()]==[public]
    assert c.put(bank+"/"+private+"/check").status_code==403
    check=bank+"/"+public+"/check"
    for _ in range(2):
        assert c.put(check).status_code==200
    assert c.get(bank+"?check=true").json()[0]["checks"]==1
    switch(c,tokens,1)
    assert c.put(check).status_code==403 and not c.get(bank).json()
    for db in app.dependency_overrides[database]():
        db.add(User(id="third"))
        db.flush()
        tokens.append(issue_session(db,"third"))
        db.commit()
    switch(c,tokens,2)
    assert c.put(check).status_code==403
    role("third")
    assert c.put(check).status_code==200
    assert not c.get(bank).json()
    c.put("/api/courses/sample-course/selection?selected=true")
    card=c.get(bank).json()[0]
    assert card["checks"]==2 and card["card"]["answer"]=="2x"
    assert not {"circleId","text","nickname","files"} & card.keys()
    assert c.get(path+"/posts").status_code==403
    assert c.post(root+"/posts/"+public+"/report",json={"reason":"漏了题目条件"}).status_code==200
    switch(c,tokens,0)
    assert c.get(root+"/reviews").json()[0]["reports"]==["漏了题目条件"]
    pending = next(p for p in c.get(path+"/posts").json() if p["id"] == public)
    assert pending["disputed"] and "answer" not in pending["details"]["card"]
    switch(c,tokens,1)
    assert not c.get(bank).json()
    assert c.delete(path+"/members/me").status_code==200
    assert len(c.get(root+"/my-circle-posts").json())==2
    assert c.delete(root+"/posts/"+public).status_code==200


def test_contribution_is_a_saved_owned_snapshot(catalog, monkeypatch):
    from app.ai.provider import DemoProvider
    from app.ai.worker import process_one
    from app.db import database
    from app.main import app
    from test_ai_study import setup_job

    c, tokens = catalog
    monkeypatch.setenv("STUDYMATE_AI_PROVIDER", "demo")
    path = create(c)
    _, request = setup_job(c)
    job = c.post("/api/ai/jobs", json=request).headers["location"]
    for db in app.dependency_overrides[database]():
        assert process_one(db.get_bind(), DemoProvider())
    item = c.get(job+"/study").json()[0]
    card = dict(courseId=None, circleId=path.split("/")[-1], category="题库分享",
                stem=item["question"], answer=item["text"], jobId=item["jobId"], itemId=item["id"])
    assert share(c, {}, **card).status_code == 404
    assert c.put(job+"/items/"+item["id"], json={"saved": True}).status_code == 200
    assert share(c, {}, **{**card, "answer": "改写答案"}).status_code == 409
    assert share(c, {}, **{**card, "itemId": "missing"}).status_code == 404
    post = share(c, {}, **card).json()["id"]
    assert share(c, {}, **card).json()["id"] == post
    switch(c, tokens, 1)
    assert c.post(path+"/join", json={}).status_code == 200
    assert share(c, {}, **card).status_code == 404
    role("demo-b")
    snapshot = c.get(root+"/reviews").json()[0]["details"]["card"]
    assert set(snapshot) == {"stem", "answer", "origin", "publicCourseId"}
    assert snapshot["origin"] == "演示样例" and not snapshot["publicCourseId"]
