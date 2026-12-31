from sqlalchemy import select, func

from app.community.api import moderate
from app.db import database
from app.main import app
from app.models import Contribution, Grade
from tests.courses.test_catalog import catalog


def test_consent_moderation_comments_and_exit(catalog):
    c, tokens = catalog
    root = "/api/community"
    settings = {"nickname": "学生甲", "share": True, "ranking": False, "comment": False}
    note = {"text": "原创笔记", "licensed": True, "submissionId": "note-1"}

    def switch(index):
        c.post("/api/session", json={"token": tokens[index]})

    assert not c.get(root).json()["enabled"]
    assert c.post(root + "/posts", json=note).status_code == 403
    c.put(root + "/preferences", json=settings)
    assert c.post(root + "/posts", json={**note, "licensed": False}).status_code == 403
    post_id = c.post(root + "/posts", json=note).json()["id"]
    assert c.post(root + "/posts", json=note).json()["id"] == post_id
    path = root + "/posts/" + post_id
    switch(1)
    c.put(root + "/preferences", json={**settings, "nickname": "乙", "share": False})
    assert c.get(root).json()["posts"] == []
    for db in app.dependency_overrides[database]():
        for _ in range(2):
            moderate(db, post_id, "approve")
            db.commit()
    assert len(c.get(root).json()["posts"]) == 1
    assert c.delete(path).status_code == 404
    reply = {"text": "谢谢", "parentId": post_id, "submissionId": "c1"}
    assert c.post(root + "/posts", json=reply).status_code == 403
    c.put(root + "/preferences", json={**settings, "nickname": "乙", "share": False, "comment": True})
    assert c.post(root + "/posts", json=reply).status_code == 201
    switch(0)
    assert len(c.get(root).json()["posts"]) == 2
    assert c.get(root).json()["points"] == 1
    assert c.delete(root).status_code == 200
    assert not c.get(root).json()["enabled"]
    switch(1)
    assert not c.get(root).json()["posts"]
    assert c.post(root + "/posts", json=reply).status_code == 404
    for db in app.dependency_overrides[database]():
        assert sorted(db.scalars(select(Contribution.delta))) == [-1, 1]
        assert db.scalar(select(func.count()).select_from(Grade)) == 0
