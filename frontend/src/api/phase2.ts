import { apiRequest } from "./client";
import type { PaginatedResponse } from "../types/api";
import type {
  Dataset,
  DatasetImportPreview,
  DatasetVersion,
  EvaluatorConfig,
  EvaluatorRule,
  SeverityLevel,
  Target,
  TargetType,
  TargetVersion,
  TestCase,
  TestCaseCategory,
} from "../types/phase2";

// Targets
export function listTargets(
  projectId: string,
  includeArchived = false,
  targetType?: TargetType
): Promise<PaginatedResponse<Target>> {
  const params = new URLSearchParams();
  if (includeArchived) params.set("include_archived", "true");
  if (targetType) params.set("target_type", targetType);
  const q = params.toString();
  return apiRequest(`/api/v1/projects/${projectId}/targets${q ? `?${q}` : ""}`);
}

export function createTarget(
  projectId: string,
  payload: {
    name: string;
    description?: string;
    target_type: TargetType;
    adapter_key: string;
    allowed_config_json?: Record<string, unknown>;
    enabled?: boolean;
  }
): Promise<Target> {
  return apiRequest(`/api/v1/projects/${projectId}/targets`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getTarget(targetId: string): Promise<Target> {
  return apiRequest(`/api/v1/targets/${targetId}`);
}

export function archiveTarget(targetId: string): Promise<Target> {
  return apiRequest(`/api/v1/targets/${targetId}/archive`, { method: "POST" });
}

export function listTargetVersions(targetId: string): Promise<PaginatedResponse<TargetVersion>> {
  return apiRequest(`/api/v1/targets/${targetId}/versions`);
}

export function createTargetVersion(
  targetId: string,
  payload: {
    version_label: string;
    source_commit?: string;
    model_id?: string;
    prompt_hash?: string;
    config_json: Record<string, unknown>;
  }
): Promise<TargetVersion> {
  return apiRequest(`/api/v1/targets/${targetId}/versions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// Datasets
export function listDatasets(
  projectId: string,
  includeArchived = false
): Promise<PaginatedResponse<Dataset>> {
  const q = includeArchived ? "?include_archived=true" : "";
  return apiRequest(`/api/v1/projects/${projectId}/datasets${q}`);
}

export function createDataset(
  projectId: string,
  payload: { name: string; description?: string }
): Promise<Dataset> {
  return apiRequest(`/api/v1/projects/${projectId}/datasets`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getDataset(datasetId: string): Promise<Dataset> {
  return apiRequest(`/api/v1/datasets/${datasetId}`);
}

export function archiveDataset(datasetId: string): Promise<Dataset> {
  return apiRequest(`/api/v1/datasets/${datasetId}/archive`, { method: "POST" });
}

export function previewDatasetImport(
  datasetId: string,
  payload: { format: "jsonl" | "csv"; content: string }
): Promise<DatasetImportPreview> {
  return apiRequest(`/api/v1/datasets/${datasetId}/import/preview`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function importDatasetSnapshot(
  datasetId: string,
  payload: { format: "jsonl" | "csv"; content: string; label?: string }
): Promise<DatasetVersion> {
  return apiRequest(`/api/v1/datasets/${datasetId}/import`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listDatasetVersions(datasetId: string): Promise<PaginatedResponse<DatasetVersion>> {
  return apiRequest(`/api/v1/datasets/${datasetId}/versions`);
}

export function listTestCases(
  versionId: string,
  filters: { category?: TestCaseCategory; severity?: SeverityLevel; search?: string } = {}
): Promise<PaginatedResponse<TestCase>> {
  const params = new URLSearchParams();
  if (filters.category) params.set("category", filters.category);
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.search) params.set("search", filters.search);
  const q = params.toString();
  return apiRequest(`/api/v1/dataset-versions/${versionId}/cases${q ? `?${q}` : ""}`);
}

// Evaluator configs
export function listEvaluatorConfigs(
  projectId: string
): Promise<PaginatedResponse<EvaluatorConfig>> {
  return apiRequest(`/api/v1/projects/${projectId}/evaluators`);
}

export function createEvaluatorConfig(
  projectId: string,
  payload: { name: string; description?: string; rules: EvaluatorRule[] }
): Promise<EvaluatorConfig> {
  return apiRequest(`/api/v1/projects/${projectId}/evaluators`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
