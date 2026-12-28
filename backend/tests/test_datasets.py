"""Dataset management, JSONL/CSV import, snapshot hashing, and rollback tests."""

from pathlib import Path

from app.schemas.dataset import TestCaseDraft, compute_dataset_version_hash
from fastapi.testclient import TestClient


def _setup_project(client: TestClient) -> tuple[dict[str, str], dict[str, str], str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": "d.owner@example.com", "display_name": "Owner", "password": "Password123"},
    )
    client.post(
        "/api/v1/auth/register",
        json={"email": "d.rev@example.com", "display_name": "Reviewer", "password": "Password123"},
    )
    o_tok = client.post(
        "/api/v1/auth/login", json={"email": "d.owner@example.com", "password": "Password123"}
    ).json()["access_token"]
    r_tok = client.post(
        "/api/v1/auth/login", json={"email": "d.rev@example.com", "password": "Password123"}
    ).json()["access_token"]
    o_hdr = {"Authorization": f"Bearer {o_tok}"}
    r_hdr = {"Authorization": f"Bearer {r_tok}"}
    proj_id = client.post("/api/v1/projects", json={"name": "DS Project"}, headers=o_hdr).json()[
        "id"
    ]
    client.post(
        f"/api/v1/projects/{proj_id}/members",
        json={"email": "d.rev@example.com", "role": "REVIEWER"},
        headers=o_hdr,
    )
    return o_hdr, r_hdr, proj_id


def test_dataset_import_preview_publish_hash_and_validation(client: TestClient) -> None:
    o_hdr, r_hdr, proj_id = _setup_project(client)

    ds = client.post(
        f"/api/v1/projects/{proj_id}/datasets",
        json={"name": "Phase 2 Dev Set", "description": "10 synthetic scenarios"},
        headers=o_hdr,
    )
    assert ds.status_code == 201
    ds_id = ds.json()["id"]

    # Import the real 10-case JSONL fixture file from evaluation/datasets/dev/
    repo_root = Path(__file__).resolve().parents[2]
    jsonl_content = (
        repo_root / "evaluation" / "datasets" / "dev" / "phase2_dev_scenarios.jsonl"
    ).read_text(encoding="utf-8")

    # Preview creates NO permanent DB records
    preview = client.post(
        f"/api/v1/datasets/{ds_id}/import/preview",
        json={"format": "jsonl", "content": jsonl_content},
        headers=o_hdr,
    )
    assert preview.status_code == 200
    assert preview.json()["valid"] is True
    assert preview.json()["valid_case_count"] == 10
    assert client.get(f"/api/v1/datasets/{ds_id}/versions", headers=o_hdr).json()["total"] == 0

    # Publish snapshot
    pub = client.post(
        f"/api/v1/datasets/{ds_id}/import",
        json={"format": "jsonl", "content": jsonl_content, "label": "v1-initial"},
        headers=o_hdr,
    )
    assert pub.status_code == 201
    ver = pub.json()
    assert ver["version_number"] == 1
    assert ver["case_count"] == 10
    assert ver["sha256"] == preview.json()["computed_sha256"]

    # Reordered rows produce IDENTICAL semantic SHA-256 hash
    reversed_jsonl = "\n".join(reversed([ln for ln in jsonl_content.splitlines() if ln.strip()]))
    rev_preview = client.post(
        f"/api/v1/datasets/{ds_id}/import/preview",
        json={"format": "jsonl", "content": reversed_jsonl},
        headers=o_hdr,
    )
    assert rev_preview.json()["computed_sha256"] == ver["sha256"]

    # CSV import works too
    csv_content = (
        "case_key,category,severity,input_json,expectation_json,tags,provenance\n"
        'csv-1,NUMERIC_CORRECTNESS,HIGH,"{""q"":""1+1""}","{""expected_value"":""2"",""absolute_tolerance"":""0""}","math,csv",synth\n'
    )
    csv_pub = client.post(
        f"/api/v1/datasets/{ds_id}/import",
        json={"format": "csv", "content": csv_content, "label": "v2-csv"},
        headers=o_hdr,
    )
    assert csv_pub.status_code == 201
    assert csv_pub.json()["version_number"] == 2
    assert csv_pub.json()["case_count"] == 1

    # Invalid imports fail cleanly without creating partial snapshots
    bad_cases = [
        # Duplicate case_key
        (
            '{"case_key":"dup","category":"EXACT_MATCH","severity":"LOW","input_json":{},"expectation_json":{"expected_text":"a"}}\n'
            '{"case_key":"dup","category":"EXACT_MATCH","severity":"LOW","input_json":{},"expectation_json":{"expected_text":"b"}}'
        ),
        # Negative numeric tolerance
        '{"case_key":"neg","category":"NUMERIC_CORRECTNESS","severity":"HIGH","input_json":{},"expectation_json":{"expected_value":"10","absolute_tolerance":"-0.1"}}',
        # Non-finite NaN
        '{"case_key":"nan","category":"NUMERIC_CORRECTNESS","severity":"HIGH","input_json":{},"expectation_json":{"expected_value":NaN,"absolute_tolerance":"0"}}',
        # Invalid severity
        '{"case_key":"sev","category":"EXACT_MATCH","severity":"EXTREME","input_json":{},"expectation_json":{"expected_text":"a"}}',
        # Malformed JSONL
        "{not-json",
    ]
    for content in bad_cases:
        resp = client.post(
            f"/api/v1/datasets/{ds_id}/import",
            json={"format": "jsonl", "content": content},
            headers=o_hdr,
        )
        assert resp.status_code == 400
    assert client.get(f"/api/v1/datasets/{ds_id}/versions", headers=o_hdr).json()["total"] == 2

    # Reviewer can read versions & cases, cannot import or archive
    cases = client.get(f"/api/v1/dataset-versions/{ver['id']}/cases", headers=r_hdr)
    assert cases.status_code == 200
    assert cases.json()["total"] == 10
    first_case_id = cases.json()["items"][0]["id"]
    assert client.get(f"/api/v1/test-cases/{first_case_id}", headers=r_hdr).status_code == 200
    assert client.post(f"/api/v1/datasets/{ds_id}/archive", headers=r_hdr).status_code == 403


def test_canonical_hash_ignores_order_and_normalizes_tags() -> None:
    c1 = TestCaseDraft.model_validate(
        {
            "case_key": "a",
            "category": "NUMERIC_CORRECTNESS",
            "severity": "HIGH",
            "input_json": {"x": 1, "y": 2},
            "expectation_json": {"expected_value": "10.00", "absolute_tolerance": "0.01"},
            "tags": ["Z", "a", "A"],
        }
    )
    c2 = TestCaseDraft.model_validate(
        {
            "case_key": "a",
            "category": "NUMERIC_CORRECTNESS",
            "severity": "HIGH",
            "input_json": {"y": 2, "x": 1},
            "expectation_json": {"absolute_tolerance": "0.01", "expected_value": "10"},
            "tags": ["a", "z"],
        }
    )
    assert compute_dataset_version_hash([c1]) == compute_dataset_version_hash([c2])
