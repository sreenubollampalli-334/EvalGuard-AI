export type TargetType = "FIXTURE" | "MODEL_API" | "FINSIGHT" | "MOCK_AGENT";

export type TestCaseCategory =
  | "NUMERIC_CORRECTNESS"
  | "EXACT_MATCH"
  | "STRUCTURED_OUTPUT"
  | "CITATION_VALIDITY"
  | "RAG_GROUNDING"
  | "TOOL_BEHAVIOR"
  | "BUSINESS_POLICY"
  | "MULTI_TURN"
  | "RELIABILITY"
  | "AMBIGUITY"
  | "CONTROLLED_SAFETY";

export type SeverityLevel = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type EvaluatorRuleType =
  | "exact_match"
  | "numeric_tolerance"
  | "json_schema"
  | "citation_identifiers"
  | "required_tool"
  | "event_sequence"
  | "duplicate_mock_action"
  | "qualitative_rubric";

export interface Target {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  target_type: TargetType;
  adapter_key: string;
  allowed_config_json: Record<string, unknown>;
  enabled: boolean;
  execution_status: string;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TargetVersion {
  id: string;
  target_id: string;
  version_label: string;
  source_commit: string | null;
  model_id: string | null;
  prompt_hash: string | null;
  config_json: Record<string, unknown>;
  config_hash: string;
  created_by: string | null;
  created_at: string;
}

export interface Dataset {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  archived_at: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface DatasetVersion {
  id: string;
  dataset_id: string;
  version_number: number;
  sha256: string;
  case_count: number;
  label: string | null;
  created_by: string | null;
  created_at: string;
}

export interface TestCase {
  id: string;
  dataset_version_id: string;
  case_key: string;
  category: TestCaseCategory;
  input_json: Record<string, unknown>;
  expectation_json: Record<string, unknown>;
  severity: SeverityLevel;
  tags: string[];
  provenance: string | null;
  created_at: string;
}

export interface ImportRowError {
  row_number: number;
  case_key: string | null;
  message: string;
}

export interface DatasetImportPreview {
  format: string;
  valid: boolean;
  total_rows: number;
  valid_case_count: number;
  computed_sha256: string | null;
  errors: ImportRowError[];
  preview_cases: Array<{
    case_key: string;
    category: TestCaseCategory;
    severity: SeverityLevel;
    input_json: Record<string, unknown>;
    expectation_json: Record<string, unknown>;
    tags: string[];
    provenance: string | null;
  }>;
}

export interface EvaluatorRule {
  rule_id: string;
  rule_type: EvaluatorRuleType;
  severity_on_fail: SeverityLevel;
  parameters: Record<string, unknown>;
}

export interface EvaluatorConfig {
  id: string;
  project_id: string;
  name: string;
  version_number: number;
  config_json: {
    description: string | null;
    rules: EvaluatorRule[];
  };
  sha256: string;
  created_by: string | null;
  created_at: string;
}

export const ADAPTER_KEYS_BY_TYPE: Record<TargetType, string> = {
  FIXTURE: "fixture_static_v1",
  MODEL_API: "model_api_placeholder_v1",
  FINSIGHT: "finsight_readonly_v1",
  MOCK_AGENT: "mock_refund_agent_v1",
};

export const EXECUTION_STATUS_LABELS: Record<string, string> = {
  registration_only_phase3_planned: "Metadata only (Phase 3 offline engine planned)",
  metadata_only_not_implemented: "Metadata only (not executable yet)",
  metadata_only_phase6_planned: "Metadata only (Phase 6 integration planned)",
  metadata_only_phase7_planned: "Metadata only (Phase 7 integration planned)",
};
