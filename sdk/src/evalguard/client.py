"""Typed synchronous HTTP client for the EvalGuard AI API."""

import time
from collections.abc import Callable
from typing import Any

import httpx

from evalguard.exceptions import (
    EvalGuardAPIError,
    EvalGuardAuthError,
    EvalGuardTimeoutError,
)

TERMINAL_RUN_STATUSES = frozenset({"COMPLETED", "FAILED", "CANCELLED"})


class EvalGuardClient:
    """Reusable HTTP client communicating exclusively through supported EvalGuard APIs."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        access_token: str | None = None,
        timeout: float = 30.0,
        max_get_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._access_token = access_token.strip() if access_token else None
        self.timeout = timeout
        self.max_get_retries = max(0, min(max_get_retries, 5))
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            transport=transport,
        )

    def __enter__(self) -> "EvalGuardClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._access_token:
            headers["Authorization"] = f"Bearer {self._access_token}"
        return headers

    def _parse_error(self, resp: httpx.Response) -> EvalGuardAPIError:
        request_id = resp.headers.get("X-Request-ID")
        error_code = "api_error"
        message = f"HTTP {resp.status_code}"
        details: Any = None
        try:
            body = resp.json()
            if isinstance(body, dict) and isinstance(body.get("error"), dict):
                err = body["error"]
                error_code = str(err.get("code") or error_code)
                message = str(err.get("message") or message)
                request_id = str(err.get("request_id") or request_id or "") or None
                details = err.get("details")
            elif isinstance(body, dict) and "detail" in body:
                message = str(body["detail"])
        except ValueError:
            message = resp.text[:300] or message

        if resp.status_code in (401, 403):
            return EvalGuardAuthError(
                message,
                status_code=resp.status_code,
                error_code=error_code,
                request_id=request_id,
                details=details,
            )
        return EvalGuardAPIError(
            message,
            status_code=resp.status_code,
            error_code=error_code,
            request_id=request_id,
            details=details,
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> httpx.Response:
        is_safe_get = method.upper() == "GET"
        attempts = (self.max_get_retries + 1) if is_safe_get else 1
        last_exc: Exception | None = None

        for attempt in range(attempts):
            try:
                resp = self._client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=self._headers(),
                )
            except httpx.TimeoutException as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    time.sleep(0.2 * (attempt + 1))
                    continue
                raise EvalGuardTimeoutError(
                    f"Request timed out after {self.timeout}s: {method} {path}"
                ) from exc
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    time.sleep(0.2 * (attempt + 1))
                    continue
                raise EvalGuardAPIError(
                    f"Connection error: {type(exc).__name__}",
                    status_code=0,
                    error_code="connection_error",
                ) from exc

            if is_safe_get and resp.status_code in (502, 503, 504) and attempt + 1 < attempts:
                time.sleep(0.2 * (attempt + 1))
                continue
            if resp.status_code >= 400:
                raise self._parse_error(resp)
            return resp

        raise EvalGuardAPIError(
            f"Request failed: {type(last_exc).__name__ if last_exc else 'unknown'}",
            status_code=0,
            error_code="request_failed",
        )

    def _get_json(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return self._request("GET", path, params=params).json()

    def _post_json(self, path: str, body: dict[str, Any]) -> Any:
        return self._request("POST", path, json_body=body).json()

    # --- Health & Auth ---
    def health(self) -> dict[str, Any]:
        return self._get_json("/health")

    def ready(self) -> dict[str, Any]:
        return self._get_json("/ready")

    def login(self, email: str, password: str) -> dict[str, Any]:
        data = self._post_json("/api/v1/auth/login", {"email": email, "password": password})
        token = data.get("access_token")
        if token:
            self._access_token = str(token)
        return data

    # --- Projects, Targets, Datasets, Evaluators ---
    def list_projects(self, *, page: int = 1, page_size: int = 20) -> dict[str, Any]:
        return self._get_json("/api/v1/projects", params={"page": page, "page_size": page_size})

    def create_target(
        self,
        project_id: str,
        *,
        name: str,
        target_type: str,
        adapter_key: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "name": name,
            "target_type": target_type,
            "adapter_key": adapter_key,
        }
        if description is not None:
            body["description"] = description
        return self._post_json(f"/api/v1/projects/{project_id}/targets", body)

    def list_targets(
        self, project_id: str, *, page: int = 1, page_size: int = 20
    ) -> dict[str, Any]:
        return self._get_json(
            f"/api/v1/projects/{project_id}/targets",
            params={"page": page, "page_size": page_size},
        )

    def create_target_version(
        self,
        target_id: str,
        *,
        version_label: str,
        model_id: str | None = None,
        config_json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "version_label": version_label,
            "config_json": config_json or {},
        }
        if model_id is not None:
            body["model_id"] = model_id
        return self._post_json(f"/api/v1/targets/{target_id}/versions", body)

    def create_dataset(
        self, project_id: str, *, name: str, description: str | None = None
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"name": name}
        if description is not None:
            body["description"] = description
        return self._post_json(f"/api/v1/projects/{project_id}/datasets", body)

    def list_datasets(
        self, project_id: str, *, page: int = 1, page_size: int = 20
    ) -> dict[str, Any]:
        return self._get_json(
            f"/api/v1/projects/{project_id}/datasets",
            params={"page": page, "page_size": page_size},
        )

    def import_dataset_snapshot(
        self,
        dataset_id: str,
        *,
        fmt: str,
        content: str,
        label: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"format": fmt, "content": content}
        if label is not None:
            body["label"] = label
        return self._post_json(f"/api/v1/datasets/{dataset_id}/import", body)

    def create_evaluator_config(
        self,
        project_id: str,
        *,
        name: str,
        rules: list[dict[str, Any]],
        description: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"name": name, "rules": rules}
        if description is not None:
            body["description"] = description
        return self._post_json(f"/api/v1/projects/{project_id}/evaluators", body)

    # --- Runs & Evidence ---
    def create_run(
        self,
        project_id: str,
        *,
        target_version_id: str,
        dataset_version_id: str,
        evaluator_config_id: str,
        mode: str = "OFFLINE_FIXTURE",
        max_cases: int | None = None,
        budget: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "target_version_id": target_version_id,
            "dataset_version_id": dataset_version_id,
            "evaluator_config_id": evaluator_config_id,
            "mode": mode,
            "budget": budget or {},
        }
        if max_cases is not None:
            body["max_cases"] = max_cases
        if idempotency_key is not None:
            body["idempotency_key"] = idempotency_key
        return self._post_json(f"/api/v1/projects/{project_id}/runs", body)

    def get_run(self, run_id: str) -> dict[str, Any]:
        return self._get_json(f"/api/v1/runs/{run_id}")

    def list_run_cases(
        self,
        run_id: str,
        *,
        status: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if status is not None:
            params["status"] = status
        return self._get_json(f"/api/v1/runs/{run_id}/cases", params=params)

    def list_case_assertions(self, case_run_id: str) -> list[dict[str, Any]]:
        return self._get_json(f"/api/v1/case-runs/{case_run_id}/assertions")

    def list_run_events(
        self, run_id: str, *, after_id: int = 0, limit: int = 100
    ) -> list[dict[str, Any]]:
        return self._get_json(
            f"/api/v1/runs/{run_id}/events",
            params={"after_id": after_id, "limit": limit},
        )

    def cancel_run(self, run_id: str) -> dict[str, Any]:
        return self._post_json(f"/api/v1/runs/{run_id}/cancel", {})

    def wait_for_run(
        self,
        run_id: str,
        *,
        poll_interval_seconds: float = 0.5,
        timeout_seconds: float = 120.0,
        expected_statuses: frozenset[str] = TERMINAL_RUN_STATUSES,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Poll an existing run until terminal status or bounded timeout.

        Never creates a new run when polling times out. Note that ``COMPLETED``
        indicates execution finished, not that evaluation assertions passed.
        """
        deadline = time.monotonic() + timeout_seconds
        while True:
            run = self.get_run(run_id)
            if on_progress is not None:
                on_progress(run)
            if str(run.get("status")) in expected_statuses:
                return run
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise EvalGuardTimeoutError(
                    f"Run {run_id} did not reach terminal status within {timeout_seconds}s "
                    f"(last status: {run.get('status')})."
                )
            time.sleep(min(poll_interval_seconds, remaining))

    # --- Governance & Reports ---
    def compare_runs(
        self,
        project_id: str,
        *,
        baseline_run_id: str,
        candidate_run_id: str,
    ) -> dict[str, Any]:
        return self._post_json(
            f"/api/v1/projects/{project_id}/comparisons",
            {
                "baseline_run_id": baseline_run_id,
                "candidate_run_id": candidate_run_id,
            },
        )

    def list_comparison_cases(
        self,
        comparison_id: str,
        *,
        page: int = 1,
        page_size: int = 100,
    ) -> dict[str, Any]:
        return self._get_json(
            f"/api/v1/comparisons/{comparison_id}/cases",
            params={"page": page, "page_size": page_size},
        )

    def create_release_policy(
        self, project_id: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        return self._post_json(f"/api/v1/projects/{project_id}/release-policies", body)

    def evaluate_release_gate(
        self, comparison_id: str, *, release_policy_id: str
    ) -> dict[str, Any]:
        return self._post_json(
            f"/api/v1/comparisons/{comparison_id}/release-decisions",
            {"release_policy_id": release_policy_id},
        )

    def create_report(
        self,
        comparison_id: str,
        *,
        fmt: str = "json",
        release_decision_id: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"format": fmt}
        if release_decision_id is not None:
            body["release_decision_id"] = release_decision_id
        return self._post_json(f"/api/v1/comparisons/{comparison_id}/reports", body)

    def get_report(self, report_id: str) -> dict[str, Any]:
        return self._get_json(f"/api/v1/reports/{report_id}")

    def download_report(self, report_id: str) -> tuple[bytes, str, str | None]:
        resp = self._request("GET", f"/api/v1/reports/{report_id}/download")
        content_type = resp.headers.get("Content-Type", "application/octet-stream")
        sha = resp.headers.get("X-Report-SHA256")
        return resp.content, content_type, sha
