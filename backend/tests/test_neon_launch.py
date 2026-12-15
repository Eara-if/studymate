import pytest
from sqlalchemy.engine import make_url

from app.launch import database_url


def test_neon_direct_preserves_tls_options_and_password():
    raw = "postgresql://user:p%40ss@ep-test.ap-southeast-1.aws.neon.tech/db?sslmode=require&channel_binding=require"
    url = make_url(database_url(raw))
    assert url.drivername == "postgresql+psycopg"
    assert url.password == "p@ss"
    assert url.query == {"sslmode": "require", "channel_binding": "require"}


@pytest.mark.parametrize("target", [
    "ep-test-pooler.ap-southeast-1.aws.neon.tech/db?sslmode=require",
    "ep-test.ap-southeast-1.aws.neon.tech/db",
    "ep-test.ap-southeast-1.aws.neon.tech/db?sslmode=disable",
])
def test_neon_rejects_incompatible_url_without_echoing_credentials(target):
    with pytest.raises(RuntimeError, match="Neon") as exc:
        database_url(f"postgresql://user:example-password@{target}")
    assert "example-password" not in str(exc.value)
