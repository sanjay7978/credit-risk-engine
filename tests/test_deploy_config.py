"""Deployment configuration: platform database URLs and allowed browser origins."""

from backend.database import normalize_database_url
from backend.main import LOCAL_ORIGINS, cors_origins


def test_platform_postgres_urls_use_psycopg3():
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    # Already explicit URLs are left alone.
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///x.db") == "sqlite:///x.db"


def test_cors_defaults_to_local_development():
    assert cors_origins(None) == LOCAL_ORIGINS
    assert cors_origins("  ") == LOCAL_ORIGINS


def test_cors_uses_the_deployed_site():
    assert cors_origins("credit-risk-web.onrender.com") == ["https://credit-risk-web.onrender.com"]
    # Render's blueprint `host` property is the bare service name.
    assert cors_origins("credit-risk-web-23vi") == ["https://credit-risk-web-23vi.onrender.com"]
    assert cors_origins("http://localhost:5173") == ["http://localhost:5173"]
    assert cors_origins("https://a.example.com/, http://localhost:5173") == ["https://a.example.com", "http://localhost:5173"]
