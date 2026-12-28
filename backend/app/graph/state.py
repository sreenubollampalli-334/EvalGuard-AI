"""Minimal typed LangGraph state for single-case evaluation orchestration.

Stores ONLY safe IDs, references, stage metadata, and execution flags.
Never stores credentials, JWTs, unsanitized prompts, or full target outputs.
"""

from typing import TypedDict

GRAPH_STAGES: tuple[str, ...] = (
    "prepare_case",
    "execute_target",
    "classify_error",
    "normalize_result",
    "evaluate_deterministic",
    "aggregate_assertions",
    "finalize_case",
)


def build_thread_id(*, run_id: str, case_run_id: str, attempt_id: str) -> str:
    """Deterministic mapping between MySQL attempt identity and LangGraph thread_id."""
    return f"run:{run_id}:case:{case_run_id}:attempt:{attempt_id}"


class CaseGraphState(TypedDict):
    run_id: str
    case_run_id: str
    test_case_id: str
    target_version_id: str
    evaluator_config_id: str
    attempt_id: str
    attempt_number: int
    worker_id: str
    normalized_result_reference: str | None
    assertion_result_references: list[str]
    execution_stage: str
    execution_status: str
    error_code: str | None
    cancellation_requested: bool
    budget_remaining: int
    target_status: str
    retry_permitted: bool
