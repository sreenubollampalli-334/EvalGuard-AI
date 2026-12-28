"""Authentication, token security, rotation, replay detection, and logout tests."""

from datetime import timedelta

import jwt
from app.core.config import Settings
from app.core.security import TOKEN_ISSUER, create_access_token, hash_refresh_token
from app.models.audit_event import AuditEvent
from app.models.refresh_token import RefreshToken
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


def _register(
    client: TestClient, email: str = "alice@example.com", password: str = "SecurePass123"
):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "display_name": "Alice Tester", "password": password},
    )


def _login(client: TestClient, email: str = "alice@example.com", password: str = "SecurePass123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_normalizes_email_hashes_password_and_audits(
    client: TestClient, db_session: Session
) -> None:
    resp = _register(client, email="  ALICE@Example.COM  ")
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "alice@example.com"
    assert "password" not in data
    assert "password_hash" not in data

    user = db_session.execute(select(User).where(User.email == "alice@example.com")).scalar_one()
    assert user.password_hash.startswith("$argon2id$")
    assert "SecurePass123" not in user.password_hash

    event = db_session.execute(
        select(AuditEvent).where(AuditEvent.action == "auth.user_registered")
    ).scalar_one()
    assert "SecurePass123" not in str(event.sanitized_metadata)


def test_register_validation_and_duplicate(client: TestClient) -> None:
    bad_email = _register(client, email="not-an-email")
    assert bad_email.status_code == 422
    assert bad_email.json()["error"]["code"] == "validation_error"

    weak_pw = _register(client, email="weak@example.com", password="short")
    assert weak_pw.status_code == 422

    assert _register(client, email="dup@example.com").status_code == 201
    dup = _register(client, email="DUP@example.com")
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "email_exists"


def test_login_success_and_invalid_credentials(client: TestClient, test_settings: Settings) -> None:
    _register(client)

    bad = _login(client, password="WrongPassword1")
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"

    ok = _login(client)
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert test_settings.REFRESH_COOKIE_NAME in ok.cookies

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_access_token_validation_errors(
    client: TestClient, test_settings: Settings, db_session: Session
) -> None:
    reg = _register(client).json()

    expired, _ = create_access_token(
        user_id=reg["id"],
        email=reg["email"],
        settings=test_settings,
        expires_delta=timedelta(seconds=-10),
    )
    r_exp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r_exp.status_code == 401
    assert r_exp.json()["error"]["code"] == "token_expired"

    r_inv = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert r_inv.status_code == 401

    wrong_type = jwt.encode(
        {
            "sub": reg["id"],
            "typ": "refresh",
            "iss": TOKEN_ISSUER,
            "jti": "jti-wrong-type",
            "iat": 1700000000,
            "exp": 9999999999,
        },
        test_settings.JWT_SECRET,
        algorithm=test_settings.JWT_ALGORITHM,
    )
    r_typ = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {wrong_type}"})
    assert r_typ.status_code == 401
    assert r_typ.json()["error"]["code"] == "invalid_token_type"

    # Disabled user cannot access protected routes
    user = db_session.get(User, reg["id"])
    assert user is not None
    user.is_active = False
    db_session.commit()

    valid, _ = create_access_token(user_id=reg["id"], email=reg["email"], settings=test_settings)
    r_dis = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {valid}"})
    assert r_dis.status_code == 401


def test_refresh_rotation_replay_detection_and_logout(
    client: TestClient, test_settings: Settings, db_session: Session
) -> None:
    _register(client)
    login_resp = _login(client)
    cookie_name = test_settings.REFRESH_COOKIE_NAME
    token_1 = login_resp.cookies[cookie_name]

    # Store only SHA-256 hash in DB, never raw token
    stored = db_session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token_1))
    ).scalar_one()
    assert stored.token_hash != token_1

    # Rotate token_1 -> token_2
    r1 = client.post("/api/v1/auth/refresh", cookies={cookie_name: token_1})
    assert r1.status_code == 200
    token_2 = r1.cookies[cookie_name]
    assert token_2 != token_1

    # Replay old token_1 -> triggers family revocation and commits BEFORE returning 401
    replay = client.post("/api/v1/auth/refresh", cookies={cookie_name: token_1})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "refresh_token_reused"

    # Verify directly in a fresh DB view that the entire token family is committed as revoked
    db_session.expire_all()
    family_tokens = (
        db_session.execute(
            select(RefreshToken).where(RefreshToken.token_family_id == stored.token_family_id)
        )
        .scalars()
        .all()
    )
    assert len(family_tokens) == 2
    assert all(tok.revoked_at is not None for tok in family_tokens)

    # Now even token_2 in the same family must be revoked
    after_replay = client.post("/api/v1/auth/refresh", cookies={cookie_name: token_2})
    assert after_replay.status_code == 401

    # Fresh login + logout revokes refresh token
    login_2 = _login(client)
    token_3 = login_2.cookies[cookie_name]
    out = client.post("/api/v1/auth/logout", cookies={cookie_name: token_3})
    assert out.status_code == 200
    after_logout = client.post("/api/v1/auth/refresh", cookies={cookie_name: token_3})
    assert after_logout.status_code == 401


def test_refresh_rejects_mismatched_csrf_origin(
    client: TestClient, test_settings: Settings
) -> None:
    _register(client)
    login_resp = _login(client)
    token = login_resp.cookies[test_settings.REFRESH_COOKIE_NAME]
    resp = client.post(
        "/api/v1/auth/refresh",
        cookies={test_settings.REFRESH_COOKIE_NAME: token},
        headers={"Origin": "https://evil.example.com"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "csrf_origin_rejected"


def test_login_rate_limiting(client: TestClient, test_settings: Settings) -> None:
    _register(client, email="ratelimit@example.com")
    for _ in range(test_settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS):
        assert (
            _login(client, email="ratelimit@example.com", password="WrongPassword1").status_code
            == 401
        )
    blocked = _login(client, email="ratelimit@example.com", password="WrongPassword1")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limit_exceeded"
