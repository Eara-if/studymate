"""Smoke-test the public image against an isolated PostgreSQL on a disposable network."""
import json
import os
import re
import secrets
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, ProxyHandler


def docker(*args, **variables):
    return subprocess.check_output(
        ["docker", *args], text=True, env={**os.environ, **variables}
    ).strip()


def check():
    name = "studymate-test-" + secrets.token_hex(6)
    pg_password = secrets.token_hex(24)
    db = web = None
    docker("network", "create", name)
    try:
        db = docker("run", "--detach", "--rm", "--network", name, "--network-alias", "db",
                    "-e", "POSTGRES_PASSWORD", "postgres:16", POSTGRES_PASSWORD=pg_password)
        for _ in range(60):
            if "accepting connections" in docker("exec", db, "sh", "-c", "pg_isready -h 127.0.0.1 -U postgres || true"):
                break
            time.sleep(1)
        else:
            raise RuntimeError("Temporary database did not start")

        # Pin the host port to loopback. No developer database settings are passed to Docker.
        web = docker("run", "--detach", "--network", name, "--memory=512m",
                     "-p", "127.0.0.1::10000", "-e", "DATABASE_URL",
                     "-e", "RENDER_EXTERNAL_URL=https://example.invalid",
                     "-e", "RENDER_GIT_COMMIT=123456789abcdef0",
                     "studymate-g12:deploy-test",
                     DATABASE_URL=f"postgresql://postgres:{pg_password}@db:5432/postgres")
        client = build_opener(ProxyHandler())
        auth = {}

        def send(path, body=None, expected=200, **headers):
            data = json.dumps(body).encode() if body is not None else None
            req = Request(base + path, data=data, headers={"Content-Type": "application/json", **auth, **headers})
            try:
                res = client.open(req, timeout=8)
            except HTTPError as exc:
                res = exc
            with res:
                assert res.status == expected, (path, res.status)
                content = res.read()
                cookie = res.headers.get("Set-Cookie")
                if cookie:
                    assert "secure" in cookie.lower() and "httponly" in cookie.lower()
                    auth["Cookie"] = cookie.split(";")[0]
                if res.headers.get_content_type() == "application/json":
                    return json.loads(content)
                return content.decode()

        def ready():
            for _ in range(70):
                try:
                    assert send("/api/health") == {"status": "ok"}
                    assert send("/api/ready")["revision"] == "123456789abc"
                    return
                except (URLError, OSError):
                    time.sleep(1)
            raise RuntimeError("Public image did not start")

        base = "http://" + docker("port", web, "10000/tcp")
        ready()
        page = send("/")
        script = re.search(r'src="(/assets/[^"]+\.js)"', page)
        assert "StudyMate" in page and script and len(send(script[1])) > 1000
        assert send("/api/accounts/options") == {"demo": False, "email": "off"}
        for path in ("/docs", "/openapi.json", "/.env", "/app/db.py"):
            send(path, expected=404)
        send("/api/courses", expected=401)
        send("/api/session", {"token": "x"*32}, 404)
        login = {"username": "temporary", "password": secrets.token_hex(16)}
        signup = {**login, "nickname": "Test"}
        send("/api/accounts/register", signup, 403, Origin="https://different.invalid")
        send("/api/accounts/register", signup, 201, Origin="https://example.invalid")
        courses = send("/api/courses")
        assert len(courses) == 3 and not any(c["personal"] for c in courses)
        questions = send("/api/practice/preview?courseId=sample-course")["questions"]
        ids = {q["questionVersionId"] for q in questions}
        assert len(questions) == len(ids) == 33, (len(questions), len(ids))
        assert sum(key.startswith("tutorial-sample-course-") for key in ids) == 18
        course = send("/api/courses", {"title": "Persistence check"}, 201)
        assert send("/api/reports/weekly?courseId=sample-course")["courseId"] == "sample-course"
        docker("restart", web)
        base = "http://" + docker("port", web, "10000/tcp")
        ready()
        auth.clear()
        send("/api/accounts/login", login)
        assert any(c["courseId"] == course["courseId"] for c in send("/api/courses"))
        print("PASS image, migration, public mode, static assets, registration, courses, reports, restart and login")
    finally:
        for container in (web, db):
            if container:
                docker("rm", "-f", container)
        docker("network", "rm", name)


if __name__ == "__main__":
    check()
