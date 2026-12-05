# Chat Token Budget & Quota Evidence

Date: 2026-11-21  
Scope: web-app chat (`KNTU-Agentic-RAG-Chatbot-main/backend`).  
Status: **Phase 2 implemented and verified on the real engine** — explicit budgets, reservation, daily quota, per-message accounting.

---

## 1. Configuration

| Variable | Default | Meaning |
|---|---:|---|
| `TOKEN_ESTIMATE_CHARS_PER_TOKEN` | 2.0 | conservative Persian estimator (previous `len/4` under-estimated) |
| `CHAT_MAX_INPUT_TOKENS` | 10000 | admitted input budget (template + sources + history + facts + question) |
| `CHAT_MAX_OUTPUT_TOKENS` | 1024 | hard cap on the model's answer; also caps the admin setting |
| `CHAT_MAX_QUESTION_CHARS` | 2000 | request validation; over-limit → HTTP 422 |
| `CHAT_DAILY_TOKEN_QUOTA` | 1,000,000 | per-user/day; `0` disables |
| `CHAT_MAX_CONCURRENCY` | 20 | admission (Phase 1) |
| `CHAT_QUEUE_TIMEOUT_SECONDS` | 30 | bounded wait before 503 (Phase 1) |
| `CHAT_RATE_LIMIT_PER_MINUTE` | 120 | per-user rate limit (Phase 1) |

Prompt components remain bounded:
- retrieved sources: `_MAX_CONTEXT_TOKENS = 6000` with atomic source dropping;
- history: last 6 messages, each truncated to 300 chars;
- student facts: declared profile values (small);
- question: max 2000 chars (schema);
- answer: `min(admin max_tokens, 1024)`.

---

## 2. Reservation and settlement

`services/token_budget.py`:

1. `reserve(db, username, amount)` runs under an `asyncio.Lock`. On the first
   request of the UTC day it seeds today's usage from `chat_messages`
   (`prompt_tokens + completion_tokens`, joined to `chat_sessions`).
2. It admits only when `used + in_flight_reservations + amount <= quota`;
   otherwise raises **429** with `Retry-After` until UTC midnight.
3. The chat endpoints reserve `CHAT_MAX_INPUT_TOKENS + CHAT_MAX_OUTPUT_TOKENS`
   **before** the LLM call.
4. `settle(username, reserved, actual)` runs in `finally` (including SSE) and
   replaces the reservation with actual/estimated usage.

This is separate from `gemini_rate_limiter`: that limiter reserves the shared
Gemini key's RPM/TPM for PDF→Markdown conversion only; it does not account for
chat tokens.

---

## 3. Persistence

New additive columns on `chat_messages` (auto-migrated by `ensure_schema()`):

| Column | Meaning |
|---|---|
| `prompt_tokens` | estimated prompt tokens (system + user + sources + history) |
| `completion_tokens` | estimated answer tokens |
| `token_model` | active generation model |
| `token_estimated` | `True` when the numbers are estimates (no provider usage block) |

`ChatMessageOut` exposes the same fields for the API/history. Existing rows are
backfilled by SQLAlchemy defaults; old rows have `NULL` token counts.

---

## 4. Validation and tests

- `ChatQueryRequest` now enforces `question` length 1..2000 and
  `agent_mode ∈ {rag, multi}`. Empty/overlong/bogus requests return **422**
  (also fixes earlier findings F4/F5).
- `backend/tests/test_token_budget.py`:
  - estimate `"abcd"` = 2 tokens; empty = 0;
  - reserve 100 of quota 150; a second 60 reservation → 429;
  - settle to actual 10, then 60 can be reserved again;
  - `usage_from_result(None, ...)` falls back to estimates.
- HTTP smoke (mock fallback while the RAG tunnel was down):
  - non-stream `/api/chat/query` persisted an assistant row with
    `prompt_tokens=27`, `completion_tokens=216`, `token_model=gemma-4-e4b`,
    `token_estimated=1`;
  - `/api/chat/stream` persisted the same fields and released the reservation
    (`done` received; no quota leak observed).
- The real-engine path was verified after the tunnel recovered: one query returned
  `mock=false`, 2 sources, and persisted `prompt_tokens=5880` (cap 10000),
  `completion_tokens=131` (cap 1024), `token_model=gemma-4-e4b`,
  `token_estimated=1`.

---

## 5. Limitations / next

- Token counts are **estimated** (2 chars/token), not tokenizer-exact. A real
  tokenizer (or the provider's `usage` block, including `stream_options`)
  should replace the estimator when available.
- Daily quota is per process (in-memory reservation) plus committed DB rows;
  multi-worker deployments need Redis/Postgres-backed counters.
- The question cap and output cap may reject/truncate unusually long inputs by
  design; document this in the student UI if needed.
- Next: run the real-engine capacity test with the engine online and compare
  token estimates against a tokenizer/provider usage.
