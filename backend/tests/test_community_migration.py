import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text


def test_initial_reviewer_bound_once(tmp_path):
    url = "sqlite:///" + str(tmp_path / "migration.sqlite")
    env = {**os.environ, "DATABASE_URL": url, "STUDYMATE_INITIAL_REVIEWER": "Test_Reviewer"}
    engine = create_engine(url)

    def upgrade(target):
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", target], check=True,
                       env=env, cwd=Path(__file__).resolve().parents[1])

    upgrade("sm06_ai")
    with engine.begin() as db:
        db.execute(text("INSERT INTO users (id) VALUES ('one'), ('two')"))
        db.execute(text("INSERT INTO accounts (user_id,username,password_hash) "
                        "VALUES ('one','test_reviewer','unused'), ('two','second','unused')"))
    upgrade("head")
    with engine.begin() as db:
        assert db.scalars(text("SELECT user_id FROM community_reviewers")).all() == ["one"]
        db.execute(text("DELETE FROM community_reviewers"))
    env["STUDYMATE_INITIAL_REVIEWER"] = "second"
    upgrade("head")
    with engine.begin() as db:
        assert not db.scalars(text("SELECT user_id FROM community_reviewers")).all()
    engine.dispose()
