import { apiRequest } from "./client";
import type { PaginatedResponse } from "../types/api";
import type {
  CaseRunDetail,
  CaseRunStatus,
  CaseRunSummary,
  Run,
  RunEventItem,
} from "../types/phase3";

export function listRuns(projectId: string): Promise<PaginatedResponse<Run>> {
  return apiRequest(`/api/v1/projects/${projectId}/runs`);
}

export type RunMode =
  | "OFFLINE_FIXTURE"
  | "FINSIGHT_REPLAY"
  | "FINSIGHT_LIVE_LOCAL"
  | "MOCK_AGENT_SANDBOX";

export function createRun(
  projectId: string,
  payload: {
    target_version_id: string;
    dataset_version_id: string;
    evaluator_config_id: string;
    mode?: RunMode;
    max_cases?: number;
    budget?: {
      fixture_key?: string;
      replay_key?: string;
      variant_key?: string;
      max_cases?: number;
    };
    idempotency_key?: string;
  }
): Promise<Run> {
  return apiRequest(`/api/v1/projects/${projectId}/runs`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getRun(runId: string): Promise<Run> {
  return apiRequest(`/api/v1/runs/${runId}`);
}

export function listRunCases(
  runId: string,
  status?: CaseRunStatus
): Promise<PaginatedResponse<CaseRunSummary>> {
  const q = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiRequest(`/api/v1/runs/${runId}/cases${q}`);
}

export function getCaseRunDetail(caseRunId: string): Promise<CaseRunDetail> {
  return apiRequest(`/api/v1/case-runs/${caseRunId}`);
}

export function listRunEvents(runId: string, afterId = 0): Promise<RunEventItem[]> {
  return apiRequest(`/api/v1/runs/${runId}/events?after_id=${afterId}`);
}

export interface WorkerHealth {
  run_id: string;
  run_status: string;
  job_status: string | null;
  worker_state: "unavailable" | "idle" | "running" | "stale" | "completed";
  last_heartbeat: string | null;
  active_stage: string | null;
  completed_cases: number;
  pending_cases: number;
  interrupted_cases: number;
}

export function getWorkerHealth(runId: string): Promise<WorkerHealth> {
  return apiRequest(`/api/v1/runs/${runId}/worker-health`);
}

export function cancelRun(runId: string): Promise<Run> {
  return apiRequest(`/api/v1/runs/${runId}/cancel`, { method: "POST" });
}
