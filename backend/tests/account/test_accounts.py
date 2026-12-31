from tests.courses.test_catalog import catalog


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
    assert len(c.get("/api/practice/preview?courseId=sample-course").json()["questions"]) == 33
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

def test_username_recovery_and_mail_binding(catalog, tmp_path, monkeypatch):
    client, _ = catalog
    root = "/api/accounts/"
    monkeypatch.setenv("STUDYMATE_LOCAL_MAIL", "1")
    monkeypatch.setenv("STUDYMATE_MAIL_DIR", str(tmp_path))
    signup = {"username":"Novice_1", "password":"test user passphrase", "nickname":"小同学"}
    result = client.post(root+"register", json=signup)
    assert result.status_code == 201
    old = client.cookies.get("session")
    assert client.get("/api/session").json()["displayName"] == "小同学"
    assert client.post(root+"register", json={**signup, "username":"novice_1"}).status_code == 409
    assert client.put(root+"profile", json={"nickname":"同学", "school":"自填", "practiceCount":10}).status_code == 200
    assert client.get("/api/session").json()["practiceCount"] == 10
    assert client.get(root+"profile").json()["school"] == "自填"
    recovery = {"username":"novice_1","password":"a new long passphrase", "recoveryCode":result.json()["recoveryCode"]}
    client.delete("/api/session")
    assert client.post(root+"login", json=signup).status_code == 200
    old = client.cookies.get("session")
    assert client.post(root+"recover", json=recovery).status_code == 200
    assert client.post(root+"recover", json=recovery).status_code == 400
    assert client.post("/api/session", json={"token":old}).status_code == 401
    assert client.post(root+"login", json=signup).status_code == 401
    bind = {"email":"test@tongji.edu.cn","password":recovery["password"]}
    assert client.post(root+"bind", json=bind).status_code == 200
    code = next(tmp_path.glob("*.txt")).read_text().strip().split("=")[-1]
    assert client.post(root+"bind/verify", json={"code":code}).status_code == 200
    assert client.post(root+"login", json=bind).status_code == 200
    assert len(client.get(root+"sessions").json()) == 2
    client.delete(root+"sessions/others")
    assert len(client.get(root+"sessions").json()) == 1
    assert client.post(root+"security",json={"password":recovery["password"]}).json()["recoveryCode"]


def test_public_mode_disables_demo_and_local_mail(catalog, monkeypatch):
    c, tokens = catalog
    monkeypatch.setenv("STUDYMATE_PUBLIC", "1")
    monkeypatch.setenv("STUDYMATE_LOCAL_MAIL", "1")
    monkeypatch.delenv("STUDYMATE_SMTP_PASSWORD", raising=False)
    assert c.get("/api/accounts/options").json() == {"email":"off","demo":False}
    assert c.post("/api/session", json={"token":tokens[0]}).status_code == 404
    assert c.post("/api/accounts/links", json={"email":"someone@tongji.edu.cn","purpose":"register"}).status_code == 503

def test_campus_only_without_sending_mail(catalog, monkeypatch):
    from app.auth import accounts
    client, _ = catalog
    for key in ("WEB_URL", "SMTP_FROM", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"):
        monkeypatch.setenv("STUDYMATE_"+key, "test-only")
    monkeypatch.setenv("STUDYMATE_PUBLIC", "1")
    delivered = []
    monkeypatch.setattr(accounts, "deliver", lambda email, purpose, code: delivered.append(email))
    for domain in ["qq.com","sub.tongji.edu.cn","tongji.edu.cn.example.com","tongji.edu.cn"]:
        r = client.post("/api/accounts/links", json={"purpose":"register","email":"test@"+domain})
        assert r.status_code == (200 if domain == "tongji.edu.cn" else 422)
    assert delivered == ["test@tongji.edu.cn"]
