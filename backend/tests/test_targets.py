"""Target registration, TargetVersion immutability, canonical hash, and RBAC tests."""

from app.core.canonical import sha256_canonical
from fastapi.testclient import TestClient


def _auth(client: TestClient, email: str, name: str = "User") -> dict[str, str]:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "display_name": name, "password": "Password123"},
    )
    assert r.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "Password123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_target_lifecycle_validation_and_rbac(client: TestClient) -> None:
    owner_hdr = _auth(client, "t.owner@example.com", "Owner")
    dev_hdr = _auth(client, "t.dev@example.com", "Dev")
    rev_hdr = _auth(client, "t.rev@example.com", "Rev")
    out_hdr = _auth(client, "t.out@example.com", "Out")

    proj_id = client.post(
        "/api/v1/projects", json={"name": "Target Project"}, headers=owner_hdr
    ).json()["id"]
    client.post(
        f"/api/v1/projects/{proj_id}/members",
        json={"email": "t.dev@example.com", "role": "DEVELOPER"},
        headers=owner_hdr,
    )
    client.post(
        f"/api/v1/projects/{proj_id}/members",
        json={"email": "t.rev@example.com", "role": "REVIEWER"},
        headers=owner_hdr,
    )

    # Reject invalid target type, wrong adapter key, URLs, and credentials
    bad_type = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={"name": "Bad", "target_type": "UNKNOWN", "adapter_key": "fixture_static_v1"},
        headers=owner_hdr,
    )
    assert bad_type.status_code == 422

    bad_adapter = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={"name": "Bad", "target_type": "FIXTURE", "adapter_key": "finsight_readonly_v1"},
        headers=owner_hdr,
    )
    assert bad_adapter.status_code == 422

    bad_url = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={
            "name": "BadUrl",
            "target_type": "MODEL_API",
            "adapter_key": "model_api_placeholder_v1",
            "allowed_config_json": {"endpoint_url": "https://evil.example.com"},
        },
        headers=owner_hdr,
    )
    assert bad_url.status_code == 422

    bad_cred = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={
            "name": "BadCred",
            "target_type": "MODEL_API",
            "adapter_key": "model_api_placeholder_v1",
            "allowed_config_json": {"api_key": "sk-secret"},
        },
        headers=owner_hdr,
    )
    assert bad_cred.status_code == 422

    # Reviewer cannot create target
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/targets",
            json={
                "name": "RevTarget",
                "target_type": "FIXTURE",
                "adapter_key": "fixture_static_v1",
            },
            headers=rev_hdr,
        ).status_code
        == 403
    )

    # Developer creates target and immutable versions
    created = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={
            "name": "Fixture Target",
            "description": "Offline fixture target",
            "target_type": "FIXTURE",
            "adapter_key": "fixture_static_v1",
            "allowed_config_json": {"mode": "offline"},
        },
        headers=dev_hdr,
    )
    assert created.status_code == 201
    target_id = created.json()["id"]
    assert created.json()["execution_status"] == "registration_only_phase3_planned"

    # Cross-project outsider rejected (404)
    assert client.get(f"/api/v1/targets/{target_id}", headers=out_hdr).status_code == 404

    # Canonical config hash stability across property order
    v1 = client.post(
        f"/api/v1/targets/{target_id}/versions",
        json={
            "version_label": "baseline-v1",
            "config_json": {"b": 2, "a": {"z": 9, "y": 1}},
        },
        headers=dev_hdr,
    )
    assert v1.status_code == 201
    assert v1.json()["config_hash"] == sha256_canonical({"a": {"y": 1, "z": 9}, "b": 2})

    # Duplicate version label rejected
    dup = client.post(
        f"/api/v1/targets/{target_id}/versions",
        json={"version_label": "baseline-v1", "config_json": {"a": 1}},
        headers=dev_hdr,
    )
    assert dup.status_code == 409

    # Candidate with reordered keys yields identical config_hash
    v2 = client.post(
        f"/api/v1/targets/{target_id}/versions",
        json={
            "version_label": "candidate-v2",
            "config_json": {"a": {"y": 1, "z": 9}, "b": 2},
        },
        headers=owner_hdr,
    )
    assert v2.status_code == 201
    assert v2.json()["config_hash"] == v1.json()["config_hash"]

    # Developer cannot archive; Owner archives; archived target rejects new versions
    assert client.post(f"/api/v1/targets/{target_id}/archive", headers=dev_hdr).status_code == 403
    assert client.post(f"/api/v1/targets/{target_id}/archive", headers=owner_hdr).status_code == 200
    assert (
        client.post(
            f"/api/v1/targets/{target_id}/versions",
            json={"version_label": "after-archive", "config_json": {}},
            headers=owner_hdr,
        ).status_code
        == 409
    )
