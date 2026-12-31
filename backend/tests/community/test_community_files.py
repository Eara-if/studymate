import json

import pytest
from sqlalchemy import select

from app.db import database
from app.main import app
from app.models import Account, CommunityFile, CommunityReview, CommunityReviewer
from tests.courses.test_catalog import catalog
from tests.courses.test_documents import pdf, slides

root = "/api/community"
course = "/api/courses/sample-course/selection?selected="
settings = {"nickname": "分享者", "share": True, "comment": True, "ranking": False}


def join(c):
    assert c.put(course+"true").status_code == 200
    assert c.put(root+"/preferences", json=settings).status_code == 200


def share(c, files, **kwargs):
    manifest = dict(title="笔记", submissionId="one",
                    licensed=True, paths=list(files))
    manifest.update(kwargs)
    parts = [("manifest", (None, json.dumps(manifest)))]
    parts += [("files", (path.split("/")[-1], raw)) for path, raw in files.items()]
    return c.post(root+"/resources", files=parts)


def role(user, grant=True):
    for db in app.dependency_overrides[database]():
        if grant:
            db.add(Account(user_id=user, username=user, password_hash="unused"))
            db.flush()
            db.add(CommunityReviewer(user_id=user))
        else:
            db.delete(db.get(CommunityReviewer, user))
        db.commit()


def create_circle(c):
    from tests.community.test_circles import create
    return create(c)


def test_audience_moderation_and_withdrawal(catalog):
    c, tokens = catalog
    join(c)
    circle = create_circle(c)
    cid = circle.split("/")[-1]
    bundle = {"微积分/笔记.pdf": pdf(), "微积分/证明.pptx": slides()}
    post = share(c, bundle, circleId=cid).json()["id"]
    assert share(c, bundle, circleId=cid).json()["id"] == post
    assert share(c, bundle, circleId=cid, title="修改").status_code == 409
    path = root+"/posts/"+post
    review = root+"/reviews/"+post
    reply = dict(parentId=post, text="问题", submissionId="reply")
    files = c.get(circle + "/posts").json()[0]["files"]
    assert len(files) == 2
    url = root+"/files/"+files[0]["id"]
    assert c.get(url).content == bundle[files[0]["path"]]
    assert c.get(root+"/reviews").status_code == 403
    assert c.post(review, json={"decision":"approve"}).status_code == 403
    role("demo-a")
    assert c.post(review, json={"decision":"approve"}).status_code == 403
    c.post("/api/session", json={"token": tokens[1]})
    join(c)
    assert not c.get(root).json()["posts"] and c.get(url).status_code == 404
    c.delete(root)
    role("demo-b")
    assert c.get(root).json()["canReview"]
    assert c.get(root+"/reviews").json()[0]["id"] == post
    assert c.get(url).status_code == 200
    assert c.post(review, json={"decision":"approve"}).status_code == 200
    assert c.post(review, json={"decision":"approve"}).status_code == 409
    assert c.get(url).status_code == 403
    role("demo-b", False)
    assert c.get(root+"/reviews").status_code == 403
    join(c)
    c.post(circle + "/join", json={})
    assert "attachment" in c.get(url).headers["content-disposition"]
    assert c.post(root+"/posts", json=reply).status_code == 201
    c.delete(circle + "/members/me")
    assert not c.get(root).json()["posts"]
    assert c.get(url).status_code == c.post(path+"/report").status_code == 404
    assert c.post(root+"/posts", json=reply).status_code == 404
    c.post(circle + "/join", json={})
    assert c.post(path+"/report").status_code == 200
    assert c.get(url).status_code == 404
    assert not c.get(root).json()["posts"]
    c.post("/api/session", json={"token":tokens[0]})
    assert c.get(root).json()["points"] == 1
    assert c.delete(path).status_code == 200
    assert c.get(url).status_code == 404
    assert c.get(root).json()["points"] == 0
    for db in app.dependency_overrides[database]():
        assert db.scalar(select(CommunityFile)) is None
        assert db.scalar(select(CommunityReview.decision)) == "approve"


def test_snapshot_only_my_version_and_reject(catalog):
    c,tokens = catalog
    join(c)
    circle = create_circle(c)
    cid = circle.split("/")[-1]
    library = "/api/courses/demo-a-course/materials"
    raw = pdf()
    v = c.post(library+"?filename=math.pdf", content=raw).json()
    versions = [v["materialVersionId"]]
    c.post("/api/session", json={"token":tokens[1]})
    join(c)
    c.post(circle + "/join", json={})
    assert share(c, {}, circleId=cid, versions=versions).status_code == 404
    c.post("/api/session", json={"token":tokens[0]})
    post = share(c, {}, circleId=cid, versions=versions).json()["id"]
    assert c.delete(library+"/"+v["materialId"]).status_code == 200
    item = c.get(circle + "/posts").json()[0]
    assert versions[0] not in str(item)
    url = root+"/files/"+item["files"][0]["id"]
    assert c.get(url).content == raw
    c.post("/api/session", json={"token":tokens[1]})
    role("demo-b")
    review = root+"/reviews/"+post
    assert c.post(review, json={"decision":"reject"}).status_code == 422
    assert c.post(review, json={"decision":"reject","reason":"请补充来源"}).status_code == 200
    assert not c.get(root+"/reviews").json()
    c.post("/api/session", json={"token":tokens[0]})
    assert c.get(root+"/my-circle-posts").json()[0]["reason"] == "请补充来源"
    assert c.get(url).status_code == 404


def test_all_or_nothing(catalog):
    c,_ = catalog
    valid = {"math.pdf":pdf()}
    assert share(c, valid).status_code == 403
    join(c)
    assert share(c, valid, courseId="sample-course").status_code == 422
    cid = create_circle(c).split("/")[-1]
    assert share(c, valid, circleId=cid, licensed=False).status_code == 403
    for bad in ({}, {"bad.pdf":b"bad"}, {"../bad.pdf":pdf()}, {"a.exe":pdf()},
                {**valid, "x.pptx":pdf()}):
        assert share(c,bad,circleId=cid).status_code == 422
    assert share(c, {str(i)+".pdf":b"x" for i in range(11)}, circleId=cid).status_code == 413
    assert share(c, {"a.pdf":bytes(21*1024*1024)}, circleId=cid).status_code == 413
    assert not c.get(root).json()["posts"]


@pytest.mark.parametrize("action", ["dismiss", "withdraw"])
def test_report_resolution(catalog, action):
    c,tokens = catalog
    join(c)
    circle = create_circle(c)
    item = share(c, {"notes.pdf":pdf()}, circleId=circle.split("/")[-1]).json()["id"]
    review = root+"/reviews/"+item
    c.post("/api/session", json={"token":tokens[1]})
    join(c)
    role("demo-b")
    c.post(circle + "/join", json={})
    assert c.post(review,json={"decision":"approve"}).status_code == 200
    assert c.post(root+"/posts/"+item+"/report").status_code == 200
    assert c.get(root+"/reviews").json()[0]["id"] == item
    assert c.post(review,json={"decision":action, "reason":"已核查"}).status_code == 200
    assert not c.get(root+"/reviews").json() and not c.get(root).json()["posts"]
    c.post("/api/session", json={"token":tokens[0]})
    assert c.get(root).json()["points"] == (action=="dismiss")
