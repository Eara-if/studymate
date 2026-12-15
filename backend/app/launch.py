"""Entrypoint for a single-origin public deployment. Do not start the development server here."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from alembic import command
from alembic.config import Config
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
import uvicorn


ROOT = Path(__file__).resolve().parents[1]


def database_url(raw):
    if not raw or raw.partition(":")[0] not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise RuntimeError("Set DATABASE_URL to the managed PostgreSQL connection string.")
    url = make_url(raw)
    if not url.host or not url.database:
        raise RuntimeError("PostgreSQL host and database are required.")
    host = url.host.lower().rstrip(".")
    if host.endswith(".neon.tech"):
        if host.split(".")[0].endswith("-pooler"):
            raise RuntimeError("Use the Neon direct connection for session-level migration locks.")
        if url.query.get("sslmode") not in ("require", "verify-ca", "verify-full"):
            raise RuntimeError("The Neon connection must require TLS.")
    return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


def configure():
    os.environ["STUDYMATE_PUBLIC"] = "1"
    os.environ.pop("STUDYMATE_LOCAL_MAIL", None)
    os.environ["DATABASE_URL"] = database_url(os.getenv("DATABASE_URL"))
    origin = (os.getenv("STUDYMATE_WEB_URL") or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
    if origin:
        url = urlsplit(origin)
        if url.scheme != "https" or not url.hostname or origin != "https://" + url.netloc or url.username:
            raise RuntimeError("Expected an HTTPS origin for the public website.")
        os.environ["STUDYMATE_WEB_URL"] = origin
    return origin


def bootstrap():
    from .db import engine
    from .seed import seed_catalog

    # Serialize migrations across overlapping deploys. A session-level lock survives DDL commits.
    with engine.connect() as lock:
        lock.execute(text("SELECT pg_advisory_lock(738120011)"))
        try:
            command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
            with Session(engine) as db, db.begin():
                seed_catalog(db)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(738120011)"))


def website(origin, directory):
    from .db import engine
    from .main import app

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            expected = origin or "https://" + request.headers.get("host", "")
            source = request.headers.get("origin")
            if (source and source != expected) or request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"detail": "请求来源与本站不一致。"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
        elif request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/api/ready")
    def readiness():
        with engine.connect() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ready", "revision": os.getenv("RENDER_GIT_COMMIT", "")[:12]}

    app.mount("/", StaticFiles(directory=directory, html=True), name="frontend")
    return app


if __name__ == "__main__":
    origin = configure()
    assets = ROOT / "public"
    if not (assets / "index.html").is_file():
        raise RuntimeError("Missing frontend build.")
    bootstrap()
    uvicorn.run(website(origin, assets), host="0.0.0.0", port=int(os.environ["PORT"]), access_log=False)
