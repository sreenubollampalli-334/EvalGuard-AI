# EvalGuard AI — Phase 2 API Reference

All routes are mounted under `/api/v1`. Project membership is enforced on every nested resource lookup; non-members receive `404`.

## Targets & Immutable Target Versions

| Method | Path | Allowed Roles | Description |
| --- | --- | --- | --- |
| `POST` | `/projects/{project_id}/targets` | `OWNER`, `DEVELOPER` | Register target metadata (server-controlled `adapter_key` whitelist; rejects URLs/credentials) |
| `GET` | `/projects/{project_id}/targets` | Any member | Paginated target list (`include_archived`, `target_type`) |
| `GET` | `/targets/{target_id}` | Any member | Retrieve target details and accurate Phase 2 `execution_status` |
| `PATCH` | `/targets/{target_id}` | `OWNER` | Update non-archived target metadata |
| `POST` | `/targets/{target_id}/archive` | `OWNER` | Soft-archive target |
| `POST` | `/targets/{target_id}/versions` | `OWNER`, `DEVELOPER` | Register immutable version with canonical SHA-256 `config_hash` |
| `GET` | `/targets/{target_id}/versions` | Any member | Paginated version history |
| `GET` | `/target-versions/{version_id}` | Any member | Retrieve single immutable version |

## Datasets, Import, Snapshots & Test Cases

| Method | Path | Allowed Roles | Description |
| --- | --- | --- | --- |
| `POST` | `/projects/{project_id}/datasets` | `OWNER`, `DEVELOPER` | Create logical dataset |
| `GET` | `/projects/{project_id}/datasets` | Any member | Paginated dataset list (`include_archived`) |
| `GET` | `/datasets/{dataset_id}` | Any member | Retrieve dataset metadata |
| `PATCH` | `/datasets/{dataset_id}` | `OWNER`, `DEVELOPER` | Update non-archived dataset metadata |
| `POST` | `/datasets/{dataset_id}/archive` | `OWNER` | Soft-archive dataset |
| `POST` | `/datasets/{dataset_id}/import/preview` | `OWNER`, `DEVELOPER` | Validate JSONL/CSV without creating DB records |
| `POST` | `/datasets/{dataset_id}/import` | `OWNER`, `DEVELOPER` | Validate and publish immutable snapshot atomically |
| `POST` | `/datasets/{dataset_id}/versions` | `OWNER`, `DEVELOPER` | Publish validated snapshot from JSON payload atomically |
| `GET` | `/datasets/{dataset_id}/versions` | Any member | Paginated immutable snapshot history |
| `GET` | `/dataset-versions/{version_id}` | Any member | Retrieve snapshot metadata (`sha256`, `case_count`) |
| `GET` | `/dataset-versions/{version_id}/cases` | Any member | Filterable paginated test cases (`category`, `severity`, `search`) |
| `GET` | `/test-cases/{case_id}` | Any member | Retrieve single immutable test case |

### Canonical Dataset Hash & CSV Format

- **Canonical hash (`sha256`):** Computed over `{"schema_version": 1, "cases": [...]}` with cases sorted by `case_key`, tags deduplicated/sorted lowercase, keys sorted recursively, compact separators, `Decimal` normalized to exact strings, and `NaN`/`Infinity` rejected. Excludes DB IDs and timestamps.
- **CSV columns:** Required: `case_key`, `category`, `severity`, `input_json` (JSON string), `expectation_json` (JSON string). Optional: `tags` (JSON array or comma-separated), `provenance`.

## Declarative Evaluator Configurations

| Method | Path | Allowed Roles | Description |
| --- | --- | --- | --- |
| `POST` | `/projects/{project_id}/evaluators` | `OWNER`, `DEVELOPER` | Register immutable versioned declarative evaluator config (no code execution) |
| `GET` | `/projects/{project_id}/evaluators` | Any member | Paginated evaluator config list |
| `GET` | `/evaluator-configs/{config_id}` | Any member | Retrieve single immutable evaluator config |
