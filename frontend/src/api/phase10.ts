import { apiRequest } from "./client";

export interface LiveStatus {
  enable_live_eval: boolean;
  enable_live_judge: boolean;
  enable_finsight_live: boolean;
  groq_configured: boolean;
  groq_model: string | null;
  gemini_configured: boolean;
  max_live_model_calls: number;
  max_run_cost_usd: string;
  request_timeout_seconds: number;
}

export type ExecutionCostMode = "OFFLINE_SIMULATION" | "VERIFIED_FREE_QUOTA" | "PAID_LIVE";
export type RateCardVerificationStatus = "SYNTHETIC_TEST" | "UNVERIFIED" | "VERIFIED_PROVIDER";

export interface RateCard {
  id: string;
  project_id: string;
  provider: string;
  model_id: string;
  currency: string;
  input_price_per_million: string | null;
  output_price_per_million: string | null;
  pricing_source: string;
  verification_status: RateCardVerificationStatus;
  verified_on: string | null;
  effective_version: string;
}

export interface BudgetPreview {
  allowed: boolean;
  violations: string[];
  execution_mode: ExecutionCostMode;
  is_simulation: boolean;
  enforcement_note: string;
  planned_model_calls: number;
  planned_judge_calls: number;
  estimated_input_tokens: number;
  estimated_output_tokens: number;
  estimated_cost_usd: string | null;
  cost_status: string;
}

export interface RoleUsageSummary {
  usage_record_count: number;
  total_input_tokens: number | null;
  total_output_tokens: number | null;
  estimated_cost_usd: string | null;
}

export interface UsageAnalytics {
  usage_record_count: number;
  total_input_tokens: number | null;
  total_output_tokens: number | null;
  estimated_cost_usd: string | null;
  cost_status: string;
  has_unknown_cost_records?: boolean;
  by_role?: {
    TARGET?: RoleUsageSummary;
    JUDGE?: RoleUsageSummary;
  };
  attempt_latency: {
    sample_count: number;
    min_ms: number | null;
    max_ms: number | null;
    mean_ms: number | null;
    p50_ms: number | null;
    p95_ms: number | null;
    small_sample_warning: boolean;
  };
}

export function getLiveStatus(projectId: string): Promise<LiveStatus> {
  return apiRequest(`/api/v1/projects/${projectId}/analytics/status`);
}

export function listRateCards(projectId: string): Promise<RateCard[]> {
  return apiRequest(`/api/v1/projects/${projectId}/rate-cards`);
}

export function createRateCard(
  projectId: string,
  payload: {
    provider: string;
    model_id: string;
    input_price_per_million: string | null;
    output_price_per_million: string | null;
    pricing_source: string;
    verification_status: RateCardVerificationStatus;
    verified_on: string | null;
  }
): Promise<RateCard> {
  return apiRequest(`/api/v1/projects/${projectId}/rate-cards`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewBudget(
  projectId: string,
  payload: {
    planned_cases: number;
    planned_judge_calls: number;
    estimated_input_tokens_per_call: number;
    estimated_output_tokens_per_call: number;
    rate_card_id?: string;
    execution_mode: ExecutionCostMode;
  }
): Promise<BudgetPreview> {
  return apiRequest(`/api/v1/projects/${projectId}/budget-preview`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getUsageAnalytics(projectId: string): Promise<UsageAnalytics> {
  return apiRequest(`/api/v1/projects/${projectId}/analytics/usage`);
}
