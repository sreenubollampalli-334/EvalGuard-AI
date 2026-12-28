"""7-node LangGraph workflow orchestrating a single offline evaluation case."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from app.adapters.base import AdapterContext, NormalizedResult, TargetAdapter
from app.evaluators.base import AssertionResult, CaseContext
from app.evaluators.registry import aggregate_case_verdict, evaluate_case
from app.graph.state import CaseGraphState

EventEmitter = Callable[[str, dict[str, Any]], None]
CancelCheck = Callable[[], bool]


@dataclass
class CaseExecutionRuntime:
    """Process-local runtime data kept OUT of SQLite checkpoints."""

    adapter: TargetAdapter
    adapter_context: AdapterContext
    case_context: CaseContext
    configured_rules: list[dict[str, Any]]
    emit_event: EventEmitter
    is_cancelled: CancelCheck
    normalized_result: NormalizedResult | None = None
    assertions: list[AssertionResult] = field(default_factory=list)
    final_status: str = "PENDING"
    stage_timings_ms: dict[str, int] = field(default_factory=dict)


def _timed_node(
    runtime: CaseExecutionRuntime,
    stage: str,
    fn: Callable[[CaseGraphState], dict[str, Any]],
) -> Callable[[CaseGraphState], dict[str, Any]]:
    def wrapper(state: CaseGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        runtime.emit_event(
            "GRAPH_NODE_STARTED",
            {
                "stage": stage,
                "attempt_id": state["attempt_id"],
                "worker_id": state["worker_id"],
            },
        )
        try:
            updates = fn(state)
            duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            runtime.stage_timings_ms[stage] = int(duration_ms)
            runtime.emit_event(
                "GRAPH_NODE_COMPLETED",
                {
                    "stage": stage,
                    "attempt_id": state["attempt_id"],
                    "duration_ms": duration_ms,
                    "execution_status": updates.get("execution_status", state["execution_status"]),
                    "error_code": updates.get("error_code"),
                },
            )
            return updates
        except Exception as exc:
            duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            runtime.emit_event(
                "GRAPH_NODE_FAILED",
                {
                    "stage": stage,
                    "attempt_id": state["attempt_id"],
                    "duration_ms": duration_ms,
                    "error_code": type(exc).__name__,
                },
            )
            raise

    return wrapper


def build_case_graph(
    runtime: CaseExecutionRuntime,
    checkpointer: BaseCheckpointSaver | None = None,
):
    """Compile the 7-node LangGraph evaluation state machine for a single case attempt."""

    def prepare_case(state: CaseGraphState) -> dict[str, Any]:
        cancelled = state["cancellation_requested"] or runtime.is_cancelled()
        if cancelled:
            return {
                "execution_stage": "prepare_case",
                "execution_status": "CANCELLED",
                "cancellation_requested": True,
                "error_code": "cancelled_before_execution",
            }
        if state["budget_remaining"] <= 0:
            return {
                "execution_stage": "prepare_case",
                "execution_status": "SKIPPED",
                "error_code": "budget_exhausted",
            }
        return {
            "execution_stage": "prepare_case",
            "execution_status": "RUNNING",
            "cancellation_requested": False,
        }

    def execute_target(state: CaseGraphState) -> dict[str, Any]:
        result = runtime.adapter.run(runtime.adapter_context, runtime.case_context.input_json)
        runtime.normalized_result = result
        return {
            "execution_stage": "execute_target",
            "target_status": result.target_status,
            "error_code": result.error_code,
            "normalized_result_reference": f"attempt:{state['attempt_id']}:output",
            "budget_remaining": max(0, state["budget_remaining"] - 1),
        }

    def classify_error(state: CaseGraphState) -> dict[str, Any]:
        status = state["target_status"]
        error_code = state["error_code"] or f"target_{status}"
        # Never retry uncertain effects automatically; preserve explicit classification.
        return {
            "execution_stage": "classify_error",
            "error_code": error_code,
            "retry_permitted": False,
        }

    def normalize_result(state: CaseGraphState) -> dict[str, Any]:
        if runtime.normalized_result is None:
            runtime.normalized_result = NormalizedResult(
                output=None,
                target_status="error",
                error_code=state["error_code"] or "missing_result",
            )
        else:
            # Validate NormalizedResult contract defensively.
            runtime.normalized_result = NormalizedResult.model_validate(
                runtime.normalized_result.model_dump()
            )
        cancelled = runtime.is_cancelled()
        return {
            "execution_stage": "normalize_result",
            "cancellation_requested": cancelled,
            "normalized_result_reference": f"attempt:{state['attempt_id']}:normalized",
        }

    def evaluate_deterministic(state: CaseGraphState) -> dict[str, Any]:
        assert runtime.normalized_result is not None
        assertions = evaluate_case(
            runtime.case_context,
            runtime.normalized_result,
            runtime.configured_rules,
        )
        runtime.assertions = assertions
        refs: list[str] = []
        for idx, assertion in enumerate(assertions):
            ref = f"attempt:{state['attempt_id']}:assertion:{idx}:{assertion.rule_key}"
            refs.append(ref)
            runtime.emit_event(
                "ASSERTION_COMPLETED",
                {
                    "attempt_id": state["attempt_id"],
                    "rule_key": assertion.rule_key,
                    "rule_type": assertion.rule_type,
                    "severity": assertion.severity,
                    "verdict": assertion.verdict.value,
                    "evidence_reference": assertion.evidence_reference,
                },
            )
        return {
            "execution_stage": "evaluate_deterministic",
            "assertion_result_references": refs,
        }

    def aggregate_assertions(state: CaseGraphState) -> dict[str, Any]:
        verdict = aggregate_case_verdict(runtime.assertions)
        runtime.final_status = verdict
        return {
            "execution_stage": "aggregate_assertions",
            "execution_status": verdict,
        }

    def finalize_case(state: CaseGraphState) -> dict[str, Any]:
        status = state["execution_status"]
        if status == "RUNNING":
            status = runtime.final_status if runtime.assertions else "INTERRUPTED"
        runtime.final_status = status
        return {
            "execution_stage": "finalize_case",
            "execution_status": status,
        }

    def after_prepare(state: CaseGraphState) -> str:
        if state["cancellation_requested"] or state["execution_status"] in {"CANCELLED", "SKIPPED"}:
            return "finalize_case"
        return "execute_target"

    def after_execute(state: CaseGraphState) -> str:
        if state["target_status"] != "ok":
            return "classify_error"
        return "normalize_result"

    def after_normalize(state: CaseGraphState) -> str:
        if state["cancellation_requested"]:
            return "finalize_case"
        return "evaluate_deterministic"

    graph = StateGraph(CaseGraphState)
    graph.add_node("prepare_case", _timed_node(runtime, "prepare_case", prepare_case))
    graph.add_node("execute_target", _timed_node(runtime, "execute_target", execute_target))
    graph.add_node("classify_error", _timed_node(runtime, "classify_error", classify_error))
    graph.add_node("normalize_result", _timed_node(runtime, "normalize_result", normalize_result))
    graph.add_node(
        "evaluate_deterministic",
        _timed_node(runtime, "evaluate_deterministic", evaluate_deterministic),
    )
    graph.add_node(
        "aggregate_assertions",
        _timed_node(runtime, "aggregate_assertions", aggregate_assertions),
    )
    graph.add_node("finalize_case", _timed_node(runtime, "finalize_case", finalize_case))

    graph.add_edge(START, "prepare_case")
    graph.add_conditional_edges(
        "prepare_case",
        after_prepare,
        {"execute_target": "execute_target", "finalize_case": "finalize_case"},
    )
    graph.add_conditional_edges(
        "execute_target",
        after_execute,
        {"classify_error": "classify_error", "normalize_result": "normalize_result"},
    )
    graph.add_edge("classify_error", "normalize_result")
    graph.add_conditional_edges(
        "normalize_result",
        after_normalize,
        {"evaluate_deterministic": "evaluate_deterministic", "finalize_case": "finalize_case"},
    )
    graph.add_edge("evaluate_deterministic", "aggregate_assertions")
    graph.add_edge("aggregate_assertions", "finalize_case")
    graph.add_edge("finalize_case", END)

    return graph.compile(checkpointer=checkpointer)
