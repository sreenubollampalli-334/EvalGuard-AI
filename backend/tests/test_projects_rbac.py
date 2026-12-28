"""Project management, RBAC, archival, and last-owner protection tests."""

from fastapi.testclient import TestClient


def _auth_header(client: TestClient, email: str, name: str = "User") -> tuple[dict[str, str], str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "display_name": name, "password": "Password123"},
    )
    assert reg.status_code == 201
    user_id = reg.json()["id"]
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def test_project_lifecycle_and_rbac(client: TestClient) -> None:
    owner_hdr, owner_id = _auth_header(client, "owner@example.com", "Owner One")
    dev_hdr, dev_id = _auth_header(client, "dev@example.com", "Dev One")
    rev_hdr, rev_id = _auth_header(client, "rev@example.com", "Reviewer One")
    outsider_hdr, _ = _auth_header(client, "outsider@example.com", "Outsider")

    # Create project -> creator receives OWNER membership automatically
    created = client.post(
        "/api/v1/projects",
        json={"name": "FinSight Eval", "description": "Phase 1 project"},
        headers=owner_hdr,
    )
    assert created.status_code == 201
    project = created.json()
    project_id = project["id"]
    assert project["slug"] == "finsight-eval"
    assert project["my_role"] == "OWNER"

    # Owner sees project; outsider does not
    assert client.get("/api/v1/projects", headers=owner_hdr).json()["total"] == 1
    assert client.get("/api/v1/projects", headers=outsider_hdr).json()["total"] == 0
    assert client.get(f"/api/v1/projects/{project_id}", headers=outsider_hdr).status_code == 404

    # Add developer & reviewer
    add_dev = client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"email": "dev@example.com", "role": "DEVELOPER"},
        headers=owner_hdr,
    )
    assert add_dev.status_code == 201

    # Duplicate membership rejected
    dup_dev = client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"email": "dev@example.com", "role": "REVIEWER"},
        headers=owner_hdr,
    )
    assert dup_dev.status_code == 409

    add_rev = client.post(
        f"/api/v1/projects/{project_id}/members",
        json={"email": "rev@example.com", "role": "REVIEWER"},
        headers=owner_hdr,
    )
    assert add_rev.status_code == 201

    # Developer & reviewer can read project and member list, cannot mutate owner-only settings
    assert client.get(f"/api/v1/projects/{project_id}", headers=dev_hdr).status_code == 200
    assert (
        client.get(f"/api/v1/projects/{project_id}/members", headers=rev_hdr).json()["total"] == 3
    )
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Hijacked"},
            headers=dev_hdr,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/members",
            json={"email": "outsider@example.com", "role": "REVIEWER"},
            headers=dev_hdr,
        ).status_code
        == 403
    )
    assert client.post(f"/api/v1/projects/{project_id}/archive", headers=rev_hdr).status_code == 403

    # Last-owner protection: cannot demote or remove sole OWNER
    demote_owner = client.patch(
        f"/api/v1/projects/{project_id}/members/{owner_id}",
        json={"role": "DEVELOPER"},
        headers=owner_hdr,
    )
    assert demote_owner.status_code == 409
    assert demote_owner.json()["error"]["code"] == "last_owner_required"

    remove_owner = client.delete(
        f"/api/v1/projects/{project_id}/members/{owner_id}",
        headers=owner_hdr,
    )
    assert remove_owner.status_code == 409

    # Owner updates project and manages member roles
    upd = client.patch(
        f"/api/v1/projects/{project_id}",
        json={"name": "FinSight Eval Updated", "description": "Updated"},
        headers=owner_hdr,
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "FinSight Eval Updated"

    upd_role = client.patch(
        f"/api/v1/projects/{project_id}/members/{rev_id}",
        json={"role": "DEVELOPER"},
        headers=owner_hdr,
    )
    assert upd_role.status_code == 200
    assert upd_role.json()["role"] == "DEVELOPER"

    rem_dev = client.delete(
        f"/api/v1/projects/{project_id}/members/{dev_id}",
        headers=owner_hdr,
    )
    assert rem_dev.status_code == 204
    assert client.get(f"/api/v1/projects/{project_id}", headers=dev_hdr).status_code == 404

    # Archive project -> hidden from default listing, modifications rejected
    arch = client.post(f"/api/v1/projects/{project_id}/archive", headers=owner_hdr)
    assert arch.status_code == 200
    assert arch.json()["archived_at"] is not None

    assert client.get("/api/v1/projects", headers=owner_hdr).json()["total"] == 0
    assert (
        client.get("/api/v1/projects?include_archived=true", headers=owner_hdr).json()["total"] == 1
    )
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}",
            json={"name": "Should Fail"},
            headers=owner_hdr,
        ).status_code
        == 409
    )
    assert (
        client.post(f"/api/v1/projects/{project_id}/archive", headers=owner_hdr).status_code == 409
    )
