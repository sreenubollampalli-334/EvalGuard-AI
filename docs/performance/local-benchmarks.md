# EvalGuard AI — Local Performance Benchmarks

Measured locally on a CPU-only laptop (not a production load test).

## Environment

- **CPU:** Intel Core i3-10110U (2 cores / 4 logical threads, 2.10 GHz)
- **RAM:** 7.8 GB
- **OS / Runtime:** Windows 11, Python 3.12.10, Node v22.23.2, npm 10.9.8, MySQL 8.0.45
- **Methodology:** 5 warm-up requests followed by 30 sequential requests via FastAPI `TestClient`.

## Measured Results

| Endpoint / Artifact | Samples | Min | Mean | P50 | P95 | Max |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| `GET /health` | 30 | `5.31 ms` | `9.68 ms` | `9.51 ms` | `16.07 ms` | `18.92 ms` |
| `GET /ready` (MySQL + Alembic check) | 30 | `8.41 ms` | `13.38 ms` | `12.68 ms` | `22.28 ms` | `26.85 ms` |
| Frontend JS bundle (`index-BaJcpE2R.js`) | — | — | — | — | — | `316,558 bytes` |
| Frontend CSS bundle (`index-BuJJbUK2.css`) | — | — | — | — | — | `12,179 bytes` |

External LLM provider latency was **not** measured (`ENABLE_LIVE_EVAL=false`).
