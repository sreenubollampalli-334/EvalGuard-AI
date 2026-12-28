"""EvaluatorConfig validation, immutability, and RBAC tests."""

from fastapi.testclient import TestClient


def test_evaluator_config_whitelist_versioning_and_rbac(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "e.owner@example.com", "display_name": "Owner", "password": "Password123"},
    )
    client.post(
        "/api/v1/auth/register",
        json={"email": "e.rev@example.com", "display_name": "Reviewer", "password": "Password123"},
    )
    o_hdr = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'e.owner@example.com', 'password': 'Password123'}).json()['access_token']}"
    }
    r_hdr = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'e.rev@example.com', 'password': 'Password123'}).json()['access_token']}"
    }
    proj_id = client.post("/api/v1/projects", json={"name": "Eval Project"}, headers=o_hdr).json()[
        "id"
    ]
    client.post(
        f"/api/v1/projects/{proj_id}/members",
        json={"email": "e.rev@example.com", "role": "REVIEWER"},
        headers=o_hdr,
    )

    # Unsupported rule type rejected
    bad_type = client.post(
        f"/api/v1/projects/{proj_id}/evaluators",
        json={
            "name": "Bad Eval",
            "rules": [{"rule_id": "r1", "rule_type": "python_exec", "parameters": {}}],
        },
        headers=o_hdr,
    )
    assert bad_type.status_code == 422

    # Executable parameter key rejected
    bad_param = client.post(
        f"/api/v1/projects/{proj_id}/evaluators",
        json={
            "name": "Bad Param",
            "rules": [
                {
                    "rule_id": "r1",
                    "rule_type": "exact_match",
                    "parameters": {"script": "import os"},
                }
            ],
        },
        headers=o_hdr,
    )
    assert bad_param.status_code == 422

    # Valid immutable versions
    v1 = client.post(
        f"/api/v1/projects/{proj_id}/evaluators",
        json={
            "name": "Deterministic Gate",
            "description": "Phase 2 declarative rule set",
            "rules": [
                {
                    "rule_id": "num-1",
                    "rule_type": "numeric_tolerance",
                    "severity_on_fail": "HIGH",
                    "parameters": {"default_tolerance": "0.01"},
                },
                {
                    "rule_id": "pol-1",
                    "rule_type": "event_sequence",
                    "severity_on_fail": "CRITICAL",
                    "parameters": {"required_prefix": "human_approval_granted"},
                },
            ],
        },
        headers=o_hdr,
    )
    assert v1.status_code == 201
    assert v1.json()["version_number"] == 1

    v2 = client.post(
        f"/api/v1/projects/{proj_id}/evaluators",
        json={
            "name": "Deterministic Gate",
            "rules": [
                {"rule_id": "num-1", "rule_type": "numeric_tolerance", "parameters": {}},
            ],
        },
        headers=o_hdr,
    )
    assert v2.status_code == 201
    assert v2.json()["version_number"] == 2

    # Reviewer can read, cannot create
    assert (
        client.get(f"/api/v1/evaluator-configs/{v1.json()['id']}", headers=r_hdr).status_code == 200
    )
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/evaluators",
            json={
                "name": "Rev Eval",
                "rules": [{"rule_id": "r1", "rule_type": "exact_match", "parameters": {}}],
            },
            headers=r_hdr,
        ).status_code
        == 403
    )
