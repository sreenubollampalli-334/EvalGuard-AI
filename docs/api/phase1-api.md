# EvalGuard AI — Phase 1 API Reference

Base prefix: `/api/v1` (except operational endpoints `/`, `/health`, `/ready`).

Interactive OpenAPI / Swagger UI is served at `http://127.0.0.1:8000/docs` and ReDoc at `http://127.0.0.1:8000/redoc`.

## Operational Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/` | Public | Service metadata and docs link |
| `GET` | `/health` | Public | Liveness probe |
| `GET` | `/ready` | Public | Readiness probe (MySQL connectivity + Alembic head check); returns `503` when unavailable |

## Authentication Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Public | Register user (Argon2id hashing, email normalization) |
| `POST` | `/api/v1/auth/login` | Public (rate-limited) | Return short-lived JWT access token and set HttpOnly refresh cookie |
| `POST` | `/api/v1/auth/refresh` | HttpOnly cookie + CSRF Origin check | Rotate refresh token atomically; revokes token family on reuse |
| `POST` | `/api/v1/auth/logout` | HttpOnly cookie + CSRF Origin check | Revoke refresh token and clear cookie |
| `GET` | `/api/v1/auth/me` | Bearer access token | Return authenticated user profile |

## Project & Membership Endpoints

| Method | Path | Required Role | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/projects` | Authenticated | Create project and assign creator `OWNER` atomically |
| `GET` | `/api/v1/projects` | Authenticated | List authorized projects (`include_archived`, `page`, `page_size`) |
| `GET` | `/api/v1/projects/{project_id}` | Any member | Fetch project details (`404` for non-members) |
| `PATCH` | `/api/v1/projects/{project_id}` | `OWNER` | Update non-archived project |
| `POST` | `/api/v1/projects/{project_id}/archive` | `OWNER` | Soft-archive project (`archived_at`) |
| `GET` | `/api/v1/projects/{project_id}/members` | Any member | List project members (`page`, `page_size`) |
| `POST` | `/api/v1/projects/{project_id}/members` | `OWNER` | Add existing registered user to project |
| `PATCH` | `/api/v1/projects/{project_id}/members/{user_id}` | `OWNER` | Update member role (protects last `OWNER`) |
| `DELETE` | `/api/v1/projects/{project_id}/members/{user_id}` | `OWNER` | Remove member (protects last `OWNER`) |

## Project Permission Matrix

| Action | `OWNER` | `DEVELOPER` | `REVIEWER` | Non-member |
| --- | :---: | :---: | :---: | :---: |
| View project & members | Yes | Yes | Yes | `404` |
| Update project | Yes (unarchived) | `403` | `403` | `404` |
| Archive project | Yes (unarchived) | `403` | `403` | `404` |
| Add/update/remove members | Yes (unarchived) | `403` | `403` | `404` |

## Structured Error Format

```json
{
  "error": {
    "code": "error_code",
    "message": "Safe human-readable message.",
    "request_id": "uuid-or-client-request-id",
    "details": []
  }
}
```
