# EvalGuard AI — Recruiter Demo Guide

## 30-Second Introduction

EvalGuard AI is a local-first AI reliability engineering and release governance platform built with FastAPI, MySQL 8, LangGraph, React/TypeScript, and a reusable Python SDK/CLI. It evaluates AI applications deterministically, detects regressions against immutable baselines, enforces non-overridable business policies, and gates CI/CD releases with evidence before human approval.

## 3-Minute Live Walkthrough

1. Sign in via the navy/teal split auth screen and open the **Project Overview** dashboard (real MySQL counts, zero fabricated metrics).
2. Show **Targets**, **Datasets** (immutable SHA-256 snapshots), and **Runs** (durable MySQL worker + LangGraph stages + live SSE).
3. Open a **Comparison** for the Refund Agent (`20/20` baseline vs `8/20` missing-approval defective candidate -> `12` regressions -> **`NO_GO`** gate).
4. Show **Mutation Testing** (`12/12` genuine mutants killed, `3/3` good controls separated) and **SDK & Integrations** (local `evalguard` CLI exit codes `0/1/2/3`).

## 5-Minute Technical Deep Dive

- Explain why MySQL 8 is authoritative while SQLite stores only LangGraph checkpoints.
- Explain `SELECT FOR UPDATE` job claiming, worker lease fencing, and terminal case immutability.
- Explain deterministic evaluation priority (an LLM judge can never override a critical failure) and `PAID_LIVE` budget admission.
- Be transparent: offline/replay/sandbox benchmarks are verified locally; live LLM judge calibration and hosted GitHub Actions execution remain pending authorization.
