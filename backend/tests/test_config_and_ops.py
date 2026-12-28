"""Configuration, operational endpoints, logging, and migration tests."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import Settings
from app.core.logging import sanitize_mapping
from app.main import create_app
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect


def test_config_rejects_wildcard_cors() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            APP_SECRET_KEY="x" * 32,
            JWT_SECRET="y" * 32,
            MYSQL_PASSWORD="pw",
            CORS_ORIGINS="*",
        )


def test_config_builds_safe_url_for_special_password_chars() -> None:
    cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_SECRET_KEY="x" * 32,
        JWT_SECRET="y" * 32,
        MYSQL_PASSWORD="p@ss:/?word#1%",
    )
    url = cfg.sqlalchemy_database_url
    assert url.drivername == "mysql+pymysql"
    assert url.password == "p@ss:/?word#1%"
    assert "p@ss:/?word#1%" not in repr(cfg)


def test_sanitize_mapping_redacts_secrets() -> None:
    cleaned = sanitize_mapping(
        {
            "email": "user@example.com",
            "password": "secret-password",
            "nested": {"access_token": "jwt-value", "ok": True},
        }
    )
    assert cleaned["email"] == "user@example.com"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["access_token"] == "[REDACTED]"
    assert cleaned["nested"]["ok"] is True


def test_root_health_and_request_id_headers(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "X-Request-ID" in r.headers
    assert "X-Process-Time-Ms" in r.headers

    h = client.get("/health", headers={"X-Request-ID": "req-custom-123"})
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.headers["X-Request-ID"] == "req-custom-123"


def test_ready_returns_503_when_database_unavailable(test_settings: Settings) -> None:
    bad_engine = create_engine("sqlite:///nonexistent_dir_xyz/missing.sqlite")
    app = create_app(settings=test_settings, engine=bad_engine)
    with TestClient(app) as c:
        resp = c.get("/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert "password" not in str(body).lower()
    bad_engine.dispose()


def test_alembic_upgrade_downgrade_reproducible_on_isolated_sqlite(tmp_path: Path) -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    disposable_db = tmp_path / "alembic_test.sqlite"
    url = f"sqlite:///{disposable_db.as_posix()}"

    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url}"]})()

    command.upgrade(cfg, "head")
    eng = create_engine(url)
    tables = set(inspect(eng).get_table_names())
    assert {"users", "refresh_tokens", "projects", "project_members", "audit_events"}.issubset(
        tables
    )
    eng.dispose()

    command.downgrade(cfg, "base")
    eng = create_engine(url)
    assert inspect(eng).get_table_names() == ["alembic_version"]
    eng.dispose()

    command.upgrade(cfg, "head")
    eng = create_engine(url)
    assert {"users", "refresh_tokens", "projects", "project_members", "audit_events"}.issubset(
        set(inspect(eng).get_table_names())
    )
    eng.dispose()
