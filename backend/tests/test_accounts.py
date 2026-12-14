from test_catalog import catalog


def test_verified_signup_login_and_reset(catalog, tmp_path, monkeypatch):
    c, _ = catalog
    c.delete("/api/session")
    monkeypatch.setenv("STUDYMATE_LOCAL_MAIL", "1")
    monkeypatch.setenv("STUDYMATE_MAIL_DIR", str(tmp_path))
    root = "/api/accounts/"
    email = "learner@example.com"
    credentials = {"email": email, "password": "long passphrase for a test"}
    request = {"email": email, "purpose": "register"}
    assert c.post(root + "links", json=request).json() == {"local": True}
    assert c.get("/api/courses").status_code == 401
    assert c.post(root + "login", json=credentials).status_code == 401
    mail = next(tmp_path.glob("*.txt"))
    token = mail.read_text().strip().split("=")[-1]
    verify = {"code": token, "password": credentials["password"]}
    assert c.post(root + "verify", json={**verify, "password": "short"}).status_code == 422
    assert c.post(root + "verify", json=verify).status_code == 200
    assert c.post(root + "verify", json=verify).status_code == 400
    assert c.get("/api/session").json()["displayName"] == "learner"
    assert len(c.get("/api/practice/preview?courseId=sample-course").json()["questions"]) == 15
    assert c.get("/api/courses/demo-a-course").status_code == 404
    c.delete("/api/session")
    assert c.post(root + "login", json=credentials).status_code == 200
    old = c.cookies.get("session")
    assert c.post(root + "links", json={**request, "purpose": "reset"}).status_code == 200
    token = next(p for p in tmp_path.glob("*.txt") if p != mail).read_text().strip().split("=")[-1]
    assert c.post(root + "verify", json={"code":token,"password":"different passphrase!"}).status_code == 200
    assert c.post("/api/session", json={"token":old}).status_code == 401
    assert c.post(root + "login", json=credentials).status_code == 401
    assert c.post(root + "login", json={**credentials, "password":"different passphrase!"}).status_code == 200
