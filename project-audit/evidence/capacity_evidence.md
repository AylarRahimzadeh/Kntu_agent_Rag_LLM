# Capacity & Concurrency Evidence

Date: 2026-11-21  
Scope: web-app chat path (`KNTU-Agentic-RAG-Chatbot-main/backend`), remote RAG engine and generation endpoint.  
Status: **Phases 1-a, 1, 2 and 3 complete** — empty streamed answers fixed, DB/admission control bounded, token budget/quota implemented, real-engine capacity measured.

Legend: **VERIFIED** = observed in a live run; **INFERRED** = conclusion from code/measurements, not directly asserted.

---

## 1. Environment

| Component | Value |
|---|---|
| Backend | FastAPI + Uvicorn, **single process**, Windows |
| Database | SQLite, WAL, `busy_timeout=10000`, default pool (5 + 10 overflow) |
| RAG engine | Kaggle, `BAAI/bge-m3`, 22 documents / **380 chunks** |
| Generation | `gemma-4-e4b` behind an LM Studio/ngrok tunnel |
| Auth | `X-Demo-User: student` |
| Chat pipeline | Agentic V2 enabled (`agentic_v2_enabled=true`) |

---

## 2. Method

Tool: `testing/scripts/capacity_real.py` (self-contained; creates and removes test sessions).

- Fixed question: «مدت مجاز تحصیل در دوره کارشناسی پیوسته چند نیمسال است؟»
- Closed-loop: each worker sends the next request immediately after a response.
- Levels: 1, 2, 4, 8 concurrent workers; 60 seconds per level.
- Each worker had a session with a 4-message history (multi-turn path, not first-turn-only).
- Valid response = HTTP 200 **and** `mock=false` **and** non-empty answer.
- `sources=0` on an empty answer is expected in V2: sources are revealed on `final`
  only after citation filtering; it is a symptom, not a retrieval failure.

---

## 3. Results — before the fix

| Concurrency | Requests | Valid | Empty | HTTP errors | Mock | Throughput | p50 | p95 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6 | 6 | 0 | 0 | 0 | 0.093 req/s | 10.67s | 11.40s |
| 2 | 12 | 3 | 9 | 0 | 0 | 0.044 req/s | 9.09s | 13.68s |
| 4 | 24 | 3 | 21 | 0 | 0 | 0.043 req/s | 8.78s | 14.70s |
| 8 | 32 | 2 | 30 | 0 | 0 | 0.025 req/s | 17.94s | 19.11s |

Evidence: `testing/reports/capacity_20261121-161915/` (`README.md`, `results.json`).

**Observed failure mode:** HTTP 200 + `mock=false` but an empty answer. This is a
silent failure, worse than a 5xx because the UI may render a blank turn.

---

## 4. Root-cause isolation

Three independent probes were run:

| Probe | 1 | 2 | 4 | 8 | Conclusion |
|---|---:|---:|---:|---:|---|
| Engine `/search` (sources returned) | 8 | 8 | 8 | 8 | Healthy; serialized, 1.6→6.9s |
| LM Studio **non-stream** (content present) | 1/1 | 2/2 | 4/4 | 8/8 | Healthy |
| LM Studio **stream (SSE)** (content present) | 1/1 | 1/2 | 1/4 | 3/8 | **Empty bodies under concurrency** |

**Root cause (VERIFIED):** the app’s chat path consumed `_stream_chat`; concurrent
SSE calls to the current LM Studio/ngrok setup frequently returned HTTP 200 with zero
tokens. Retrieval and non-streaming generation were not the bottleneck at these levels.

---

## 5. Code changes (Phase 1-a)

| File | Change |
|---|---|
| `backend/services/generation_service.py` | added `generate_nonstream()` — one non-streaming completion, `GenerationUnavailable` on transport/HTTP failure |
| `backend/services/rag_service.py` | `_generate_events(..., stream=True)` and `answer_events(..., stream=True)`; `get_answer()` (used by `POST /api/chat/query`) now uses `stream=False`; empty stream falls back to non-streaming before any offline notice |
| `backend/agentic_v2/pipeline.py` | `answer_events(..., stream=True)`; non-streaming path for query; if a stream yields **zero tokens**, retry via `_chat()` (non-stream); if that is empty/unavailable, return a source-grounded offline notice instead of a blank answer |
| `testing/scripts/capacity_real.py` | self-contained capacity harness (session creation/cleanup, level/duration arguments, JSON report) |

Behavioral contract:

- `POST /api/chat/query` (legacy/non-streaming) → reliable non-streaming generation.
- `POST /api/chat/stream` (SSE) → streaming first; automatic non-streaming fallback when
  the stream produces no tokens. The user never receives an empty answer from this path.

---

## 6. Results — after the fix

| Concurrency | Requests | Valid | Empty | HTTP errors | Mock | Throughput | p50 | p95 | p99 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6 | 6 | 0 | 0 | 0 | 0.092 req/s | 10.67s | 11.92s | 12.02s |
| 2 | 9 | 9 | 0 | 0 | 0 | 0.121 req/s | 14.90s | 19.08s | 19.23s |
| 4 | 16 | 16 | 0 | 0 | 0 | 0.218 req/s | 16.37s | 20.61s | 20.62s |
| 8 | 24 | 24 | 0 | 0 | 0 | **0.302 req/s** | 24.82s | 29.30s | 29.31s |

Evidence: `testing/reports/capacity_20261121-163359/` (`README.md`, `results.json`).

Streaming smoke test (`/api/chat/stream`, 4 concurrent): **4/4 valid**, `mock=false`,
2 sources each, 10.2–16.5s. This verifies the fallback on the actual SSE path.

**Improvement:** 8-concurrency valid responses 2/32 → **24/24**; throughput 0.025 → **0.302 req/s**
(~12× at that level; ~3.3× versus the 1-concurrency baseline).

---

## 7. Interpretation

- The empty-answer defect is fixed; reliability no longer collapses at concurrency 2.
- Throughput scales sub-linearly with concurrency while p95 rises (29.3s at 8):
  requests queue on the serialized engine and the generation endpoint.
- The next limiting factors are **DB connection handling** (V2 opens a second
  `SessionLocal` in `_load_history`, default 5+10 pool) and **no backpressure/queue**
  in the web backend. Neither was the cause of the empty answers.

---

## 8. Reproduce

Prerequisites: backend on `127.0.0.1:8000`, engine `/health` OK with a non-empty
collection, generation `/v1/models` reachable.

```powershell
cd D:\Thesis\final_match
KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe `
  testing\scripts\capacity_real.py --levels 1,2,4,8 --duration 60
```

Raw reports are written to `testing/reports/capacity_<timestamp>/`.

---

## 8.1 Phase 1 — DB pool + admission control (complete)

Changes:

- `_load_history` reuses the request-scoped SQLAlchemy session (no second
  `SessionLocal` per turn).
- SQLAlchemy pool: `pool_size=10`, `max_overflow=20`, `pool_timeout=10`.
- `chat_guard` admits at most `CHAT_MAX_CONCURRENCY=20` turns, queues up to 30s,
  then returns a controlled `503`; per-user limit `120/min` returns `429`.
- The admission dependency is declared before `get_db`, so queued requests do
  not hold a DB connection while waiting.

Results (60s levels; 5s acceptance levels):

| Concurrency | Valid/Total | Errors | Empty | Throughput | p95 |
|---:|---:|---:|---:|---:|---:|
| 1 | 6/6 | 0 | 0 | 0.089 | 12.2s |
| 2 | 9/9 | 0 | 0 | 0.117 | 28.3s |
| 4 | 16/16 | 0 | 0 | 0.213 | 22.1s |
| 8 | 24/24 | 0 | 0 | 0.300 | 29.1s |
| 20 | **20/20** | 0 | 0 | 0.379 | 51.5s |
| 50 | 28/50 | **22×503 controlled** | 0 | 0.315 | 86.2s |

- No HTTP 500, 30s client timeout, `database is locked`, `QueuePool limit`, or
  Windows accept-loop failure at 50 concurrent writers.
- Some LLM calls disconnected at 50 concurrency; the non-streaming fallback
  returned a source-grounded notice, never a blank answer.
- Unit tests: `backend/tests/test_chat_guard.py` (queue 503, rate-limit 429).

Reports: `testing/reports/capacity_20261121-164847/`,
`capacity_20261121-165356/`, `capacity_20261121-165627/`,
`testing/reports/PHASE1_CONCURRENCY.md`.

Remaining: health/readiness endpoint; token budget/reservation (Phase 2).

---

## 8.2 Phase 3 — real-engine capacity (complete)

Environment: RAG collection 22 docs / 380 chunks, `gemma-4-e4b`, backend single
worker, 4-message history per worker, 60s closed-loop levels.

| Concurrency | Valid/Total | Errors | Empty | Offline | Throughput | p50 | p95 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6/6 | 0 | 0 | 0 | 0.095 | 10.62s | 10.70s |
| 2 | 10/10 | 0 | 0 | 0 | 0.136 | 14.15s | 17.05s |
| 4 | 16/16 | 0 | 0 | 0 | 0.210 | 17.50s | 22.45s |
| 8 | 24/24 | 0 | 0 | 0 | **0.299** | 25.03s | 29.62s |
| 16 | 32/32 | 0 | 0 | 0 | 0.287 | 54.26s | 65.95s |

Engine `/search` alone (retrieval + rerank, 8 sources):

| Concurrency | Wall | Mean | Max |
|---:|---:|---:|---:|
| 1 | 2.21s | 2.21s | 2.21s |
| 2 | 2.83s | 2.37s | 2.83s |
| 4 | 4.80s | 3.08s | 4.80s |
| 8 | 8.56s | 5.06s | 8.56s |
| 16 | 15.98s | 8.84s | 15.98s |

Interpretation: throughput saturates around **8 concurrent (~0.30 req/s)**;
16 still succeeds but p95 doubles to ~66s. Retrieval is ~9s of the 54s p50 at
16; generation/LLM queue dominates. Recommended safe concurrency: **8**.

Real token accounting check: one real turn persisted `prompt_tokens=5880`
(cap 10000), `completion_tokens=131` (cap 1024), `mock=false`, 2 sources.

Report: `testing/reports/capacity_20261121-194834/`.

---

## 9. Limitations

- One environment, one tunnel, one model; absolute numbers depend on the Kaggle GPU and
  the ngrok path.
- A 4-message history was deliberately active; first-turn-only traffic is cheaper.
- Token accounting/reservation per chat is implemented in Phase 2 (see
  `project-audit/evidence/token_budget_evidence.md`); counts are estimated
  unless a provider usage block is available.
- `POST /api/chat/stream` remains a fallback path, not a fix for the upstream concurrent
  SSE behavior; a proper parallel generation server is still preferable for scale.

---

## 10. Next step

Phase 1 (DB concurrency) and Phase 2 (token budget/reservation) are complete.
Remaining: health/readiness endpoint, a real tokenizer, and a fresh real-engine
capacity run when the RAG tunnel is stable. See `testing/README.md (roadmap archived)`.
