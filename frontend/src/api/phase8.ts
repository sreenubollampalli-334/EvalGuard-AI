import { apiRequest } from "./client";
import type { PaginatedResponse } from "../types/api";

export interface MutationSpec {
  id: string;
  project_id: string;
  target_id: string;
  mutation_key: string;
  name: string;
  description: string | null;
  mutation_category: string;
  severity: string;
  applicable_case_keys: string[];
  controlled_variant_key: string;
  is_control?: boolean;
  configuration_hash: string;
  created_at: string;
}

export interface MutationMetrics {
  total_mutations: number;
  attempted_mutations: number;
  killed: number;
  survived: number;
  unresolved: number;
  invalid: number;
  equivalent: number;
  mutation_score_pct: number | null;
  evaluated_coverage_pct: number | null;
  critical_killed?: number;
  critical_denominator?: number;
  critical_detection_rate_pct: number | null;
  controls_total?: number;
  controls_passed?: number;
  controls_failed?: number;
  control_acceptance_rate_pct?: number | null;
}

export interface MutationCampaign {
  id: string;
  project_id: string;
  baseline_target_version_id: string;
  dataset_version_id: string;
  evaluator_config_id: string;
  baseline_run_id: string | null;
  mode: string;
  status: string;
  max_mutants: number;
  max_case_executions: number;
  config_hash: string;
  created_at: string;
  completed_at: string | null;
  metrics: MutationMetrics;
}

export interface MutationResultItem {
  id: string;
  campaign_id: string;
  mutation_spec_id: string;
  mutation_key: string;
  name: string;
  mutation_category: string;
  severity: string;
  controlled_variant_key: string;
  is_control?: boolean;
  baseline_run_id: string | null;
  mutant_run_id: string | null;
  outcome:
    | "KILLED"
    | "SURVIVED"
    | "UNRESOLVED"
    | "INVALID"
    | "EQUIVALENT"
    | "CONTROL_PASSED"
    | "CONTROL_FAILED";
  reason: string;
  evidence_json: Record<string, unknown>;
  excluded_by: string | null;
  exclusion_reason: string | null;
  created_at: string;
}

export interface RepeatGroup {
  id: string;
  project_id: string;
  target_version_id: string;
  dataset_version_id: string;
  evaluator_config_id: string;
  mode: string;
  status: string;
  repetition_count: number;
  case_scope_json: string[] | null;
  member_run_ids: string[];
  created_at: string;
  completed_at: string | null;
}

export interface ConsistencyRow {
  case_key: string;
  repetition_count: number;
  passed: number;
  failed: number;
  unresolved: number;
  planned_pass_rate: number | null;
  decided_pass_rate: number | null;
  verdict_consistency: number | null;
  tool_selection_consistency: number | null;
  numeric_min: string | null;
  numeric_max: string | null;
  p50_latency_ms: number | null;
  p95_latency_ms: number | null;
  critical_failure_occurrences: number;
  repetitions: Array<{
    repetition_index: number;
    run_id: string;
    status: string;
    latency_ms: number | null;
    critical_failed_count: number;
  }>;
}

export function listMutationSpecs(projectId: string): Promise<PaginatedResponse<MutationSpec>> {
  return apiRequest(`/api/v1/projects/${projectId}/mutations`);
}

export function createMutationSpec(
  projectId: string,
  payload: {
    target_id: string;
    mutation_key: string;
    name: string;
    mutation_category: string;
    severity: string;
    applicable_case_keys: string[];
    controlled_variant_key: string;
    is_control?: boolean;
  }
): Promise<MutationSpec> {
  return apiRequest(`/api/v1/projects/${projectId}/mutations`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listMutationCampaigns(projectId: string): Promise<PaginatedResponse<MutationCampaign>> {
  return apiRequest(`/api/v1/projects/${projectId}/mutation-campaigns`);
}

export function createMutationCampaign(
  projectId: string,
  payload: {
    baseline_target_version_id: string;
    dataset_version_id: string;
    evaluator_config_id: string;
    mode: "OFFLINE_FIXTURE" | "FINSIGHT_REPLAY" | "MOCK_AGENT_SANDBOX";
    mutation_spec_ids: string[];
    baseline_variant_key?: string;
    max_mutants?: number;
    max_case_executions?: number;
  }
): Promise<MutationCampaign> {
  return apiRequest(`/api/v1/projects/${projectId}/mutation-campaigns`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getMutationCampaignResults(campaignId: string): Promise<MutationResultItem[]> {
  return apiRequest(`/api/v1/mutation-campaigns/${campaignId}/results`);
}

export function cancelMutationCampaign(campaignId: string): Promise<MutationCampaign> {
  return apiRequest(`/api/v1/mutation-campaigns/${campaignId}/cancel`, { method: "POST" });
}

export function listRepeatGroups(projectId: string): Promise<PaginatedResponse<RepeatGroup>> {
  return apiRequest(`/api/v1/projects/${projectId}/repeat-groups`);
}

export function createRepeatGroup(
  projectId: string,
  payload: {
    target_version_id: string;
    dataset_version_id: string;
    evaluator_config_id: string;
    mode: "OFFLINE_FIXTURE" | "FINSIGHT_REPLAY" | "MOCK_AGENT_SANDBOX";
    repetition_count: number;
    variant_key?: string;
    replay_key?: string;
    fixture_key?: string;
    max_cases?: number;
  }
): Promise<RepeatGroup> {
  return apiRequest(`/api/v1/projects/${projectId}/repeat-groups`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getRepeatGroupResults(groupId: string): Promise<ConsistencyRow[]> {
  return apiRequest(`/api/v1/repeat-groups/${groupId}/results`);
}

export function cancelRepeatGroup(groupId: string): Promise<RepeatGroup> {
  return apiRequest(`/api/v1/repeat-groups/${groupId}/cancel`, { method: "POST" });
}
