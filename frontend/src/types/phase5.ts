export type RegressionClassification =
  | "REGRESSION"
  | "IMPROVEMENT"
  | "UNCHANGED_PASS"
  | "UNCHANGED_FAIL"
  | "COVERAGE_REGRESSION"
  | "COVERAGE_RECOVERY"
  | "UNCHANGED_UNRESOLVED"
  | "UNMATCHED";

export type GateRecommendation = "ELIGIBLE" | "REVIEW_NEEDED" | "NO_GO";
export type SignOffStatus = "NOT_APPROVED" | "APPROVED" | "REJECTED";
export type ReviewDecision = "ACCEPTED" | "REJECTED" | "INCONCLUSIVE";

export interface ComparisonSummary {
  algorithm_version: string;
  compatible_scope: boolean;
  total_planned_cases: number;
  matched_cases: number;
  unmatched_cases: number;
  regression_count: number;
  improvement_count: number;
  unchanged_pass_count: number;
  unchanged_fail_count: number;
  coverage_regression_count: number;
  coverage_recovery_count: number;
  unresolved_case_count: number;
  critical_failed_assertions: number;
  newly_introduced_critical_failures: number;
  missing_critical_evidence_count: number;
  baseline_decided_pass_rate: number | null;
  candidate_decided_pass_rate: number | null;
  candidate_overall_pass_rate: number | null;
  baseline_evaluation_coverage: number | null;
  candidate_evaluation_coverage: number | null;
  pass_rate_delta_pp: number | null;
  baseline_avg_latency_ms: number | null;
  baseline_latency_samples: number;
  candidate_avg_latency_ms: number | null;
  candidate_latency_samples: number;
  cost_usd: number | null;
  cost_note: string;
}

export interface Comparison {
  id: string;
  project_id: string;
  baseline_run_id: string;
  candidate_run_id: string;
  algorithm_version: string;
  immutable_summary_json: ComparisonSummary;
  created_by: string | null;
  created_at: string;
}

export interface ComparisonCaseResult {
  id: string;
  comparison_id: string;
  test_case_id: string;
  baseline_case_run_id: string | null;
  candidate_case_run_id: string | null;
  baseline_status: string | null;
  candidate_status: string | null;
  classification: RegressionClassification;
  criticality: string;
  sanitized_evidence_difference: {
    case_key?: string;
    category?: string;
    assertion_diffs?: Array<Record<string, unknown>>;
    new_critical_failures?: string[];
    attributions?: Array<{
      category: string;
      severity: string;
      rule_key: string;
      evidence_reference: string;
      observed_fact: string;
    }>;
  };
}

export interface ReleasePolicy {
  id: string;
  project_id: string;
  name: string;
  version_number: number;
  min_evaluation_coverage: number;
  min_decided_pass_rate: number;
  max_regressions: number;
  block_on_critical_failure: boolean;
  block_on_missing_critical_evidence: boolean;
  require_human_review_for_unresolved: boolean;
  require_release_sign_off: boolean;
  sha256: string;
  created_by: string | null;
  created_at: string;
}

export interface ReleaseDecision {
  id: string;
  project_id: string;
  comparison_id: string;
  release_policy_id: string;
  recommendation: GateRecommendation;
  reasons_json: Array<{ rule: string; status: string; message: string }>;
  review_snapshot_hash: string;
  sign_off_status: SignOffStatus;
  signed_off_by: string | null;
  sign_off_reason: string | null;
  signed_off_at: string | null;
  created_by: string | null;
  created_at: string;
}

export interface ReportRecord {
  id: string;
  project_id: string;
  comparison_id: string;
  release_decision_id: string | null;
  format: "json" | "html";
  content_hash: string;
  snapshot_json: Record<string, unknown>;
  created_by: string | null;
  created_at: string;
}
