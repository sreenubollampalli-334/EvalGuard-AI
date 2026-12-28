export type RunStatus = "QUEUED" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";

export type CaseRunStatus =
  | "PENDING"
  | "RUNNING"
  | "PASSED"
  | "FAILED"
  | "REVIEW_REQUIRED"
  | "PROVIDER_BLOCKED"
  | "INTERRUPTED"
  | "SKIPPED"
  | "CANCELLED";

export interface RunSummaryMetrics {
  total_cases: number;
  pending_cases: number;
  running_cases: number;
  passed_cases: number;
  failed_cases: number;
  review_required_cases: number;
  interrupted_cases: number;
  provider_blocked_cases: number;
  skipped_cases: number;
  cancelled_cases: number;
  critical_failed_assertions: number;
  evaluation_coverage: number | null;
  decided_case_pass_rate: number | null;
  overall_pass_rate: number | null;
  avg_latency_ms: number | null;
}

export interface Run {
  id: string;
  project_id: string;
  target_version_id: string;
  dataset_version_id: string;
  evaluator_config_id: string;
  mode: string;
  status: RunStatus;
  target_config_hash: string;
  dataset_sha256: string;
  evaluator_sha256: string;
  idempotency_key: string | null;
  budget_json: Record<string, unknown>;
  created_by: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  cancel_requested_at: string | null;
  summary: RunSummaryMetrics | null;
}

export interface CaseRunSummary {
  id: string;
  run_id: string;
  test_case_id: string;
  case_key: string;
  category: string;
  severity: string;
  status: CaseRunStatus;
  final_attempt_id: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AssertionResultItem {
  id: string;
  case_run_id: string;
  attempt_id: string;
  rule_key: string;
  rule_type: string;
  severity: string;
  verdict: string;
  expected_json: unknown;
  observed_json: unknown;
  evidence_reference: string | null;
  reason: string;
  created_at: string;
}

export interface AttemptItem {
  id: string;
  case_run_id: string;
  attempt_number: number;
  status: string;
  sanitized_output: Record<string, unknown> | null;
  sanitized_trace: Array<Record<string, unknown>> | null;
  error_code: string | null;
  latency_ms: number | null;
  usage_json: Record<string, unknown> | null;
  started_at: string;
  completed_at: string | null;
}

export interface RootCauseFinding {
  category: string;
  severity: string;
  rule_key: string;
  affected_stage: string;
  evidence_reference: string;
  observed_fact: string;
  suspected_cause: string;
  confidence: string;
  suggested_investigation: string;
  basis: string;
}

export interface CaseRunDetail extends CaseRunSummary {
  input_json: Record<string, unknown>;
  expectation_json: Record<string, unknown>;
  latest_attempt: AttemptItem | null;
  assertions: AssertionResultItem[];
  root_cause_findings?: RootCauseFinding[];
}

export interface RunEventItem {
  id: number;
  run_id: string;
  case_run_id: string | null;
  event_type: string;
  sanitized_payload: Record<string, unknown> | null;
  created_at: string;
}
