import { apiRequest } from "./client";

export interface RubricVersion {
  id: string;
  project_id: string;
  rubric_key: string;
  version_number: number;
  name: string;
  description: string | null;
  dimensions_json: Array<{ key: string; label: string; description: string }>;
  min_pass_score: number;
  sha256: string;
  created_at: string;
}

export interface CalibrationRun {
  id: string;
  project_id: string;
  rubric_version_id: string;
  judge_mode: string;
  dataset_label: string;
  label_provenance: string;
  total_examples: number;
  metrics_json: {
    total_examples: number;
    raw_agreement_rate: number | null;
    decided_case_coverage: number | null;
    decided_agreement_rate: number | null;
    abstention_rate: number | null;
    false_pass_rate: number | null;
    false_fail_rate: number | null;
    critical_false_passes: number;
    precision_fail_class: number | null;
    recall_fail_class: number | null;
    f1_fail_class: number | null;
    cohens_kappa: number | null;
  };
  confusion_matrix_json: Record<string, Record<string, number>>;
  created_at: string;
}

export function listRubrics(projectId: string): Promise<RubricVersion[]> {
  return apiRequest(`/api/v1/projects/${projectId}/rubrics`);
}

export function createRubric(
  projectId: string,
  payload: {
    rubric_key: string;
    name: string;
    dimensions: Array<{ key: string; label: string; description: string }>;
    min_pass_score: number;
  }
): Promise<RubricVersion> {
  return apiRequest(`/api/v1/projects/${projectId}/rubrics`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listCalibrations(projectId: string): Promise<CalibrationRun[]> {
  return apiRequest(`/api/v1/projects/${projectId}/calibrations`);
}

export function runCalibration(
  projectId: string,
  payload: {
    rubric_version_id: string;
    judge_mode: "SIMULATED_FIXTURE" | "LIVE_GROQ";
    dataset_label: "CALIBRATION_DEV" | "HELD_OUT";
  }
): Promise<CalibrationRun> {
  return apiRequest(`/api/v1/projects/${projectId}/calibrations`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
