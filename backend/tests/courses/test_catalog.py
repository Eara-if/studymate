import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base, database
from app.main import app
from app.seed import issue_session, seed


@pytest.fixture
def catalog(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "catalog.sqlite"))
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        seed(db)
        tokens = [issue_session(db, user) for user in ("demo-a", "demo-b")]

    def use_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[database] = use_db
    try:
        with TestClient(app) as client:
            assert client.post("/api/session", json={"token": tokens[0]}).status_code == 200
            yield client, tokens
    finally:
        app.dependency_overrides.pop(database)
        engine.dispose()


def test_catalog(catalog):
    c, tokens = catalog
    root = "/api/courses"
    assert c.get("/api/session").json()["userId"] == "demo-a"
    assert c.post(root, json={"title": " "}).status_code == 422
    course = c.post(root, json={"title": "Math"}).json()
    path = root + "/" + course["courseId"]
    assert c.post(root, json={"title": " math "}).status_code == 409
    assert c.patch(path, json={"title": "Algebra"}).json()["title"] == "Algebra"
    assert c.delete(root + "/physics").status_code == 403
    assert c.put(root + "/physics/selection?selected=true").json()["selected"]
    assert any(i["courseId"] == "physics" and i["selected"] for i in c.get(root).json())
    c.post("/api/session", json={"token": tokens[1]})
    assert c.get(path).status_code == c.delete(path).status_code == 404
    assert not any(i["courseId"] == "physics" and i["selected"] for i in c.get(root).json())
    c.post("/api/session", json={"token": tokens[0]})
    assert c.delete(path).status_code == 200
    assert c.get(path).status_code == 404
    assert not any(i["courseId"] == course["courseId"] for i in c.get(root).json())
    c.delete("/api/session")
    assert c.post("/api/session", json={"token": tokens[0]}).status_code == 401
    assert c.get(root).status_code == 401
