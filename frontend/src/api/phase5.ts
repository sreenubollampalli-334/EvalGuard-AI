import { apiRequest, getAccessToken } from "./client";
import type { PaginatedResponse } from "../types/api";
import type {
  Comparison,
  ComparisonCaseResult,
  RegressionClassification,
  ReleaseDecision,
  ReleasePolicy,
  ReportRecord,
} from "../types/phase5";

export function listComparisons(projectId: string): Promise<PaginatedResponse<Comparison>> {
  return apiRequest(`/api/v1/projects/${projectId}/comparisons`);
}

export function createComparison(
  projectId: string,
  payload: { baseline_run_id: string; candidate_run_id: string }
): Promise<Comparison> {
  return apiRequest(`/api/v1/projects/${projectId}/comparisons`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getComparison(comparisonId: string): Promise<Comparison> {
  return apiRequest(`/api/v1/comparisons/${comparisonId}`);
}

export function listComparisonCases(
  comparisonId: string,
  classification?: RegressionClassification
): Promise<PaginatedResponse<ComparisonCaseResult>> {
  const q = classification ? `?classification=${encodeURIComponent(classification)}` : "";
  return apiRequest(`/api/v1/comparisons/${comparisonId}/cases${q}`);
}

export function listReleasePolicies(projectId: string): Promise<PaginatedResponse<ReleasePolicy>> {
  return apiRequest(`/api/v1/projects/${projectId}/release-policies`);
}

export function createReleasePolicy(
  projectId: string,
  payload: {
    name: string;
    min_evaluation_coverage: number;
    min_decided_pass_rate: number;
    max_regressions: number;
  }
): Promise<ReleasePolicy> {
  return apiRequest(`/api/v1/projects/${projectId}/release-policies`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createReleaseDecision(
  comparisonId: string,
  releasePolicyId: string
): Promise<ReleaseDecision> {
  return apiRequest(`/api/v1/comparisons/${comparisonId}/release-decisions`, {
    method: "POST",
    body: JSON.stringify({ release_policy_id: releasePolicyId }),
  });
}

export function listReleaseDecisions(comparisonId: string): Promise<ReleaseDecision[]> {
  return apiRequest(`/api/v1/comparisons/${comparisonId}/release-decisions`);
}

export function signOffDecision(
  decisionId: string,
  payload: { sign_off_status: "APPROVED" | "REJECTED"; reason: string }
): Promise<ReleaseDecision> {
  return apiRequest(`/api/v1/release-decisions/${decisionId}/sign-off`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createReport(
  comparisonId: string,
  payload: { format: "json" | "html"; release_decision_id?: string }
): Promise<ReportRecord> {
  return apiRequest(`/api/v1/comparisons/${comparisonId}/reports`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function downloadReportContent(reportId: string): Promise<{ text: string; filename: string }> {
  const token = getAccessToken();
  const headers: Record<string, string> = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const resp = await fetch(`/api/v1/reports/${reportId}/download`, {
    method: "GET",
    headers,
    credentials: "include",
  });
  if (!resp.ok) throw new Error(`Download failed (${resp.status})`);
  const disp = resp.headers.get("content-disposition") || "";
  const match = disp.match(/filename="([^"]+)"/);
  return { text: await resp.text(), filename: match ? match[1] : `report-${reportId.slice(0, 8)}` };
}
