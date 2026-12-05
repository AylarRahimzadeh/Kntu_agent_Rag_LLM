# Phase 6 benchmark harness

Status: **Phase 6.0** — base harness + `smoke` scenario. The full load matrix
(`scenarios.yaml`) is defined for Phase 6.1 but the special runners
(`burst` / `ramp` / `cancel` / `quota` / `admission` / `multiworker`) are not
implemented yet.

## One command

```powershell
cd D:\Thesis\final_match
KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe `
  project-audit\phase6\bench\run_scenario.py --scenario smoke
```

Outputs:

```
project-audit/phase6/bench/results/<run_id>/
  run.json      baseline + scenario + raw requests + all summaries
  run.md        rendered report (all numbers come from run.json)
  server.log    bench server log (scanned for locks / tracebacks)
  sandbox_path.txt
project-audit/phase6/bench/runs/<run_id>/sandbox-<stamp>/   # throw-away data
```

Re-render a report without re-running:

```powershell
KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe `
  project-audit\phase6\bench\report.py --latest
```

## Files

| file | role |
| --- | --- |
| `run_scenario.py` | closed-loop load, warmup + measurement, baseline capture, artifacts |
| `collect_metrics.py` | test-only `/__bench/*` routes, per-turn timing hooks, resource sampler |
| `report.py` | `run.json` -> `run.md` (tables, SLO verdict, Phase 4 comparison) |
| `scenarios.yaml` | smoke + B1..B8 matrix for 6.1 |

## Metric contract

All timings are milliseconds, measured with `time.perf_counter`.

| metric | definition |
| --- | --- |
| `latency_ms` (query) | client: request sent -> full JSON response read |
| `ttfb_ms` (stream) | client: request sent -> response headers received |
| `ttft_ms` (stream) | client: request sent -> first `token` SSE frame received |
| `server_ms` | server ASGI: request received -> response body finished |
| `queue_ms` | time waiting for an admission slot (`chat_guard.acquire`) |
| `db_ms` | wall time inside chat persistence helpers (`prepare_turn`, `save_assistant_message`, `update_assistant_message`, `set_turn_status`, `committed_usage`) |
| `rag_ms` | wall time inside `rag_service.answer_events` (retrieval + generation + harness delay) |
| `retrieval_ms` | engine search/rerank only (`_search_real` / v2 `collect_evidence`) |
| `inference_ms` | answer synthesis only (`_mock_answer`, `_generate_events`, v2 `_chat`/`_stream_chat`) |
| `simulated_ms` | artificial mock latency injected by this harness (subset of `rag_ms`) |
| `engine_other_ms` | `rag_ms - retrieval_ms - inference_ms - simulated_ms` |
| `overhead_ms` | `server_ms - queue_ms - db_ms - rag_ms` (HTTP/JSON/other) |
| `checkedout` | `engine.pool.checkedout()` sampled every `sample_interval_ms` |
| `open_transactions` | open SQLAlchemy transactions from `services/db_metrics.py` |
| `tx_ms` | transaction duration from `db_metrics` (max + p95) |
| `database is locked` | count of that literal in `server.log` |
| `rps_success` | successful (2xx) requests / measurement wall seconds |
| `proc_cpu_pct` | server process CPU, **1 logical core = 100%** (can exceed 100) |
| `proc_rss_mb` | server process working set |

Percentiles use linear interpolation on **successful** responses (same
estimator as `phase4/load_test.py`), so the two reports can be compared.

Error taxonomy is exact and mutually exclusive:
`success` (2xx), `4xx` (other than 429), `429`, `503`, `5xx`, `timeout`
(client timeout), `connection_error`, `unknown`.

## SLO (mock, Phase 6.0 proposal)

* query p95 `< 500 ms`
* stream TTFT p95 `< 300 ms`
* server 5xx `= 0`

Configured per scenario in `scenarios.yaml`; the verdict is in `run.json.slo`.

## Sandbox and data safety

* `phase0/sandbox_env.prepare` copies the live DB, `uploaded_docs/` and the
  three JSON state files before any app import; all writes go to the copy.
* The live DB is only opened with `mode=ro` for a fingerprint
  (`sha256`, `PRAGMA integrity_check`, table counts) before and after.
* `run.json.integrity.live_db_unchanged` must be `true`.
* `run.json.integrity.tracked_files_unchanged` compares the git digest of
  tracked modifications before/after (untracked artifacts are expected).

## Mock vs real

`mode: mock` (default) points `RAG_REMOTE_URL` at nothing and LM Studio at
`http://127.0.0.1:9/v1`, so:

* HTTP app, SQLite, pool, transactions, SSE, admission, quota, turn lifecycle:
  **real production code**;
* retrieval: **not exercised** (`retrieval_ms = 0`);
* generation: **mock keyword responder** (`inference_ms` is sub-millisecond);
* engine latency: **simulated** by `query_delay_ms` / `stream_delay_ms`.

Phase 6.3 uses `engine_mode: real` with real engine/LM Studio URLs, keeps the
same artifact schema, and adds VRAM/GPU sampling. VRAM is **not** measured here
(no model is loaded); the idle GPU is only probed once in the baseline.

## Known environmental notes

* Windows: the project venv's `python.exe` is a launcher shim. The resource
  sampler targets the PID reported by `/__bench/config` (the real interpreter),
  not `subprocess.Popen.pid`.
* `psutil` is not installed and was not added; sampling uses `ctypes`
  (Windows) / `/proc` (Linux).
* The `/__bench/metrics` poll itself issues one short read statement per
  sample (`sample_interval_ms`), so `statements` includes ~1 per sample.
* Each turn creates a new chat session; long soaks grow the sandbox DB. This is
  production behaviour, not a harness bug.
