# EvalGuard AI — Security Boundaries

> **Status:** Initial security design documented in Phase 0. Authentication, authorization, and runtime enforcement begin in Phase 1.

## 1. Threat Model & Trust Boundaries

1. **Untrusted Target Outputs and Traces:** All responses, tool arguments, tool results, and logs returned by evaluated AI applications (including FinSight AI and the Refund Agent) are treated as **untrusted data**.
   - Never execute or `eval()` code derived from target outputs.
   - Never interpolate raw target text into SQL queries or shell commands.
   - Sanitize/escape target outputs before rendering in the frontend UI.
   - Guard against prompt injection when passing target outputs to any optional LLM judge in Phase 9.
2. **Authorized Targets Only:** EvalGuard AI must only send evaluation requests to explicitly registered, authorized local or test endpoints. Live FinSight integration (`ENABLE_FINSIGHT_LIVE`) is disabled by default.
3. **Synthetic Data Only:** No real customer PII, real financial account details, or real payment transactions are permitted in fixtures, datasets, traces, or tests.

## 2. Secrets & Credential Handling

- Never commit `.env` files, API keys, JWT secrets, or database passwords.
- Store local secrets exclusively in `.env` (covered by `.gitignore`).
- Keep `.env.example` free of real secrets and provider model IDs.
- Use separate strong random values for `APP_SECRET_KEY` and `JWT_SECRET`.
- Do not log secret values, authorization headers, or database passwords.

## 3. Database Security (MySQL 8)

- Use a dedicated least-privilege MySQL user (e.g., `evalguard_app`) scoped strictly to the `evalguard` database.
- Do not run the application with the MySQL `root` account.
- Use parameterized queries via SQLAlchemy 2.x; avoid raw string-interpolated SQL.

### Local Database Setup Steps (Manual — User Run)

Run the following as a MySQL administrator in MySQL Workbench, MySQL Shell, or `mysql -u root -p` (replace the placeholder password with a strong local secret and store it only in `.env`):

```sql
CREATE DATABASE IF NOT EXISTS evalguard
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'evalguard_app'@'127.0.0.1'
  IDENTIFIED BY '<REPLACE_WITH_STRONG_LOCAL_PASSWORD>';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, DROP, REFERENCES
  ON evalguard.*
  TO 'evalguard_app'@'127.0.0.1';

FLUSH PRIVILEGES;
```

Do not commit the chosen password. Copy it only into your local git-ignored `.env` file under `MYSQL_PASSWORD`.

## 4. Authentication & Authorization (Implemented — Phase 1)

- Password hashing with **Argon2id** (`argon2-cffi`).
- Short-lived signed access tokens via **JWT** (`PyJWT`, HS256, `typ="access"`, `iss="evalguard-ai"`) stored strictly in frontend memory (never `localStorage`).
- Rotating opaque refresh tokens stored only as SHA-256 hashes in MySQL (`refresh_tokens`), delivered via `HttpOnly` cookie with `SameSite=Lax`, `Secure` forced in production, Origin/Referer CSRF verification on cookie endpoints, and full token-family revocation on replay detection.
- Bounded in-memory login rate limiter (`LoginRateLimiter`). **Limitation:** per-process only; resets on restart and is not shared across multiple workers.
- Explicit membership and role checks (`OWNER`, `DEVELOPER`, `REVIEWER`) on every project resource; non-members receive `404` to avoid project enumeration; last `OWNER` cannot be demoted or removed; archived projects reject modifications.
- CORS restricted to explicit configured origins (`CORS_ORIGINS`; wildcard `*` rejected at startup).

## 5. Cost & Execution Abuse Controls

- Live evaluation disabled by default (`ENABLE_LIVE_EVAL=false`).
- Default paid API budget set to zero (`MAX_RUN_COST_USD=0`).
- Bounded concurrency (`MAX_CONCURRENT_CASES=1`), request timeouts (`30s`), retries (`1`), live model call caps (`20`), and run wall-clock caps (`300s`).

## 6. Known Phase 1 Dependency Advisories & Local-Dev Limitations

Phase 1 has achieved **local functional acceptance**, not production security readiness.

### Backend (`pip-audit` on `backend/requirements.txt`)
- **Runtime dependencies:** 0 known vulnerabilities reported.
- **Dev/test dependency:** `pytest==8.4.2` (`PYSEC-2026-1845`, fixed in `pytest 9.0.3` major upgrade). Test-runner only; not used at API runtime.

### Frontend (`npm audit` / `npm audit --omit=dev`)
- **Production dependency:** `react-router` (`6.0.0 - 7.18.2`) via `react-router-dom@^6.28.0` (1 moderate, 1 high; fix in `react-router-dom@7.18.8`). Low-moderate risk in Phase 1 (client-side SPA with no SSR hydration, hardcoded internal `<Link>`/`useNavigate` paths, 4 static routes). Plan a controlled v7 upgrade before production deployment.
- **Dev-only dependencies:** `tinypool <=2.1.1` (critical, via `vitest`), `parse5` / `jsdom` (high), `@vitest/mocker <=4.1.11` (moderate), `esbuild <=0.24.2` / `vite <=6.4.5` (moderate). Not shipped in `dist/` production bundle; bound to `127.0.0.1` for local development.

### Operational Limitations (Local Single-Instance)
- Login rate limiter is in-memory per process (resets on restart; not shared across multiple workers).
- Local HTTP dev runs with `COOKIE_SECURE=false` (`APP_ENV=production` automatically enforces `Secure=True`).
- Cookie CSRF origin check permits requests that omit both `Origin` and `Referer` headers to support non-browser API clients (modern browsers always send `Origin` on cross-site POSTs).
