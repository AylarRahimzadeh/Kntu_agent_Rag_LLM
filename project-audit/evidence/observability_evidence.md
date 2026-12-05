# Observability Evidence (Phase 4)

Date: 2026-11-21  
Scope: chat path (`KNTU-Agentic-RAG-Chatbot-main/backend`).  
Status: Phase 4 implemented — structured stage logs, metrics endpoint, F8 stats optimization.

## 1. Structured logs

`services/observability.py` binds a `request_id` per chat slot and the `session_id`
once the session is resolved. Every stage emits one INFO line:

```text
INFO:kntu.observability:event=stage stage=condense duration_ms=2073.8 request_id=f7b0661f7694 session_id=104
INFO:kntu.observability:event=stage stage=search duration_ms=1985.8 request_id=4fb989d489af session_id=105 top_k=8
INFO:kntu.observability:event=stage stage=generation duration_ms=7982.4 request_id=4fb989d489af session_id=105 kept_sources=4
INFO:kntu.observability:event=stage stage=chat.total duration_ms=11529.3 request_id=4fb989d489af session_id=105
INFO:kntu.observability:event=stage stage=queue duration_ms=111.6 request_id=1ab6ac45a365 session_id=-
```

Stages: `queue`, `condense`, `search`, `search.condensed`, `rerank`, `generation`,
`chat.total`.

## 2. Metrics endpoint

`GET /api/admin/metrics` (admin header) returns:

```json
{
  "observability": {
    "counters": {"chat_requests": 4, "chat_success": 4},
    "latencies": {
      "queue": {"samples": 4, "p50_ms": 0.9, "p95_ms": 95.0, "p99_ms": 108.3},
      "condense": {"samples": 4, "p50_ms": 2322.0, "p95_ms": 2891.9, "p99_ms": 2937.3},
      "search": {"samples": 4, "p50_ms": 2704.5, "p95_ms": 3406.6, "p99_ms": 3478.5},
      "generation": {"samples": 4, "p50_ms": 9713.4, "p95_ms": 11272.8, "p99_ms": 11402.5},
      "chat.total": {"samples": 4, "p50_ms": 14766.0, "p95_ms": 17583.6, "p99_ms": 17825.8}
    },
    "tokens": {"prompt": 23932, "completion": 524, "turns": 4},
    "note": "in-process, single-worker snapshot; reset on restart"
  },
  "chat_guard": {"active": 0, "waiting": 0, "max_concurrency": 20}
}
```

Counters include `chat_requests`, `chat_success`, `chat_error`, `chat_mock`,
`chat_offline`, `chat_429`, `chat_503`, `tokens_prompt`, `tokens_completion`.
Queue metrics come from `chat_guard.stats()` (`active`, `waiting`, cap).

## 3. F8 — `/api/chat/stats` optimization

Before: three sequential queries (`COUNT` messages, `COUNT` sessions, `MAX/ORDER BY`
last session). After: one `outerjoin` aggregate with
`count(distinct session)`, `max(created_at)`, `count(messages)`.

Indexes added by `ensure_schema()`:

- `ix_chat_messages_session_role` on `chat_messages(session_id, role)`
- `ix_chat_sessions_user_deleted_created` on `chat_sessions(username, is_deleted, created_at)`

`GET /api/chat/stats` still returns the same contract and passed the HTTP smoke test.

## 4. Verification

- `backend/tests/test_observability.py` — counters, p50 latency, token totals, context.
- 4-concurrent real chat run, then `GET /api/admin/metrics` returned the sample above.
- Structured logs show matching `request_id`/`session_id` across queue → condense →
  search → generation → total.
- `test_token_budget.py`, `test_chat_guard.py`, `test_structure_analysis.py` pass.

## 5. Limitations

- Metrics are in-process; a restart resets them. Multi-worker deployments need
  Prometheus/OTel or a shared store.
- `GET /api/admin/metrics` is admin-only; no public dashboard yet.
- Queue depth is instantaneous (`active`/`waiting`), not a time series.
