# EvalGuard AI Python SDK & CLI (`evalguard-sdk`)

Lightweight, typed Python SDK and command-line interface communicating exclusively through supported EvalGuard HTTP APIs (no direct database imports).

## Local Editable Installation

```bash
pip install -e sdk
```

## Authentication

Set credentials through environment variables (never pass passwords or tokens as CLI flags):

```bash
export EVALGUARD_BASE_URL="http://127.0.0.1:8000"
export EVALGUARD_EMAIL="you@example.com"
export EVALGUARD_PASSWORD="your-password"
# or reuse a short-lived token:
export EVALGUARD_ACCESS_TOKEN="<jwt>"
```

## CLI Exit Code Contract

| Code | Meaning |
| --- | --- |
| `0` | Release gate `ELIGIBLE` (or utility command succeeded). Automated eligibility only — **not** human release sign-off. |
| `1` | Release gate `NO_GO` (regression, critical failure, or unmet mandatory criteria). |
| `2` | `REVIEW_NEEDED` or incomplete required evidence. |
| `3` | Configuration, authentication, connection, timeout, or execution error. |

## Common Commands

```bash
evalguard health --json
evalguard projects list --json
evalguard targets list --project-id <id>
evalguard datasets list --project-id <id>
evalguard runs wait <run_id> --max-wait 120
evalguard evaluate --config evaluation/examples/ci_eval_config.json --json
```
