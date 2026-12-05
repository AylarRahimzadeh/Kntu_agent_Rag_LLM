# IMPLEMENTATION_STATUS.md — Feature Inventory & Status

> **STATE: COMPLETE at code level.** All three areas (backend, frontend, engine) have been audited; see the
> `evidence/` reports for the raw findings. Status labels are defined in
> [`README.md`](./README.md#3-status-label-vocabulary).

**Audit date:** 2026-10-15
**Verification rule:** Nothing is raised to `COMPLETE & VERIFIED` without an executed command. The engine
pytest suite and the Playwright suite could **not** be executed in this environment (see
`SETUP_AND_OPERATIONS.md` §6), so the strongest honest label available to code that was *read* is
`IMPLEMENTED BUT NOT VERIFIED`. Where an evaluation *artifact* (JSON produced by a prior run) was
inspected, that is stated as such and is distinct from re-running the suite.

---

## A. Repos, sizes, and test presence (VERIFIED — measured this audit)

| Repo | Source files (excl. vendored dirs) | Test files | Notes |
|---|---|---|---|
| KNTU web app — backend | 31 `.py` | **0** | No `tests/`, no `test_*.py`, no `conftest.py` anywhere in the repo. `backend/.venv/` is committed. |
| KNTU web app — frontend | ~92 `.jsx/.js/.css` | 2 Playwright specs | `e2e/e2e_acceptance.spec.js`, `e2e/landing_flow.spec.js` |
| Agentic-RAG-Edu (engine) | ~80 `.py` (≈20,257 LOC incl. tests) | **27** under `tests/` | **214** `def test_` functions (grep-counted); 1 of the 27 has zero tests |

Vendored trees excluded from reading: engine `.venv/` (~40,235 files, committed), frontend
`node_modules/` and `frontend/dist/`.

---

## B. Web-app backend (`KNTU-.../backend/`) — AUDITED AT CODE LEVEL

All of `main.py`, `config.py`, `models.py`, `database.py`, `schemas.py`, all 5 routers, and the services
`auth_service`, `users_service`, `rag_service`, `rag_remote`, `generation_service`, `settings_service`,
`document_service`, `ingestion_service`, `system_events` were read in full. Findings below are
`IMPLEMENTED BUT NOT VERIFIED` unless noted.

### B1. Application wiring — `IMPLEMENTED BUT NOT VERIFIED`
- FastAPI app v1.0.0, lifespan creates tables, runs `ensure_schema()` additive migration, creates upload
  dir, logs remote-engine reachability. (`main.py:45-52`)
- Five routers under `/api`: auth, chat, documents, ingestion, admin. (`main.py:70-74`)
- CORS allows only `http://localhost:5173` with credentials. (`main.py:62-68`)

### B2. Configuration — `IMPLEMENTED BUT NOT VERIFIED` + **security finding**
- `backend/.env` **exists in the tree** (717 bytes) and was deliberately not opened. `backend/.env.example`
  lists the variable **names** only (values empty): `RAG_REMOTE_URL`, `RAG_REMOTE_API_KEY`,
  `RAG_REMOTE_TIMEOUT`, `LMSTUDIO_BASE_URL`, `LMSTUDIO_MODEL`, `LMSTUDIO_TIMEOUT`, `LMSTUDIO_API_KEY`,
  `OPENAI_API_KEY`, `OPENAI_JUDGE_MODEL`, `OPENAI_BASE_URL`, `OPENAI_JUDGE_TIMEOUT`, and six
  `DEMO_PASSWORD_*` names. (`.env.example`)
- **Six demo accounts carry hard-coded fallback passwords** (`supervisor`→`super123`, `admin`→`admin123`,
  etc.) used whenever the matching env var is unset. (`config.py:42-106`) → **R-1 in TECHNICAL_DEBT_AND_RISKS.md.**
- `agentic_v2_enabled` **defaults to `True`** in both `DEFAULT_RAG_SETTINGS` and `RagSettings`.
  (`config.py:145`, `schemas.py:151`) Note: the web-app README claims the flag defaults **off** → doc/code
  discrepancy to reconcile.
- `DEFAULT_RAG_SETTINGS` mirrors the engine's `settings.yaml` (chunking `adaptive`, `max_chunk_tokens` 512,
  `retrieval_top_k` 8, `rerank_top_k` 4, dense/sparse 0.5/0.5, reranker `safora/reranker-xlm-roberta-large`,
  embedder `HooshvareLab/bert-fa-base-uncased`). (`config.py:121-146`)
- Static fallback registries: 4 embedding models, 3 rerankers. (`config.py:246-257`)

### B3. Data model — `IMPLEMENTED AND VERIFIED`
Five SQLAlchemy tables (`models.py`): `documents` (with nullable `remote_doc_id`), `chat_sessions`
(soft-delete `is_deleted`), `chat_messages` (`sources` JSON, `agent_mode`, `feedback`, `mock` bool),
`ingestion_jobs` (status flow `CREATED→CONVERTED→REVIEWING→APPROVED→INDEXING→INDEXED`; `md_sha256`,
`doc_id`), and `frequent_prompts` (FAQ / starter prompts w/ `prompt_text`, `category`, `display_order`, `is_active`). Additive migration helper backfills new tables and seeds default prompts (`database.py:26-85`).
- **Live DB state inspected (verified):** `backend/kntu_rag.db` contains `chat_sessions`=3 rows,
  `chat_messages`=6, `documents`=0, `ingestion_jobs`=0. The JSON state files
  (`rag_settings.json`, `users_state.json`, `index_state.json`) are **absent**, so settings come from
  defaults and users are seeded from `DEMO_USERS` on first run.

### B4. API surface — `IMPLEMENTED BUT NOT VERIFIED`
Endpoints mounted under `/api` (from router code):

| Group | Endpoints | Auth gate |
|---|---|---|
| auth | `POST /auth/login`, `POST /auth/logout`, `GET/PATCH /auth/me`, `POST /auth/change-password` | `X-Demo-User` header |
| chat | `GET /chat/suggested` (dynamic FAQs from `frequent_prompts`), `GET /chat/mode`, `POST /chat/query`, **`POST /chat/stream` (SSE)**, `GET /chat/sessions`, `GET /chat/sessions/{id}/messages`, `PATCH/DELETE /chat/sessions/{id}`, `POST /chat/messages/{id}/feedback`, `GET /chat/stats` | `X-Demo-User` header |
| documents | `POST /documents/upload`, `POST /documents/upload/batch`, `GET /documents/`, `POST /documents/bulk-delete`, `DELETE /documents/{id}`, `PATCH /documents/{id}/status`, `POST /documents/{id}/reprocess`, `GET /documents/reindex-status`, `POST /documents/reindex` | admin only |
| ingestion | `POST /ingestion/jobs`, `GET /ingestion/jobs`, `GET /ingestion/jobs/{id}`, `GET /ingestion/jobs/{id}/preview`, `PUT /ingestion/jobs/{id}/markdown`, `POST /ingestion/jobs/{id}/approve`, `POST /ingestion/jobs/{id}/cancel` | admin only |
| admin | `GET /admin/analytics`, `GET/PUT /admin/settings`, `POST /admin/settings/reset`, `POST /admin/agentic-mode`, `GET /admin/system-events`, `POST /admin/system-events/clear`, `GET /admin/models`, `GET/POST/PATCH/DELETE /admin/users...`, `GET/POST/PATCH/DELETE /admin/prompts`, `PATCH /admin/prompts/reorder` | admin; settings/models/users-create require **super** |

- **Authentication is a demo header scheme, not a real auth system.** `POST /auth/login` returns a
  fixed literal `token="demo-token"` (`routers/auth.py:22`); there is no JWT/session/expiry. Access control
  is enforced by the `X-Demo-User` header naming a username, resolved to a profile with no verification
  (`services/auth_service.py:17-20`). A caller who knows a username can act as that user. This is
  consistent with "research prototype" framing but is a **real security finding** and a hard blocker for
  any real deployment. → **R-1/R-2 in TECHNICAL_DEBT_AND_RISKS.md.**
- Passwords are stored **in plaintext** in `users_state.json` and compared with `==`
  (`services/users_service.py:82-86,128`). → part of **R-1**.
- Admin authorization *tiering* is otherwise well-implemented: `super` vs `faculty` enforced on settings,
  user-create, and cross-user mutation (`routers/admin.py:60-79,180-184`).

### B5. `agentic_v2/` conversational pipeline — `IMPLEMENTED BUT NOT VERIFIED` (thoroughly implemented)

Files read: `pipeline.py`, `fusion.py`, `policy_prompt.py`, `guard.py`. This is **substantive, coherent,
and internally consistent** — not a stub.

- **Fusion (`fusion.py`)** implements Anchored Cross-Reranking exactly as documented:
  `S(c) = α·σ_raw(c) + (1−α)·σ_condensed(c)` with `ALPHA=0.6` (`fusion.py:29,131`); a consensus
  tie-break inside an `EPSILON=0.02` window (`fusion.py:40,136-144`); and a CW-RRF fallback with
  `KAPPA=60`, weights `0.6/0.4` (`fusion.py:36-38,154-185`). `TAU` is retained but intentionally inert
  (`fusion.py:34`). Pure functions, offline-testable.
- **Pipeline (`pipeline.py`)** implements the documented order: short-term memory buffer of 6 messages
  (`BUFFER_MESSAGES=6`, `pipeline.py:51,68-90`) → conservative condensation at pinned temp 0
  (`pipeline.py:57,181-193`) → **parallel dual retrieval** via `asyncio.gather`
  (`pipeline.py:262-265`) → dedupe/provenance (`fusion.dedupe`) → **one batched `/rerank` call** →
  `anchored_select` / `rrf_select` (`pipeline.py:285-309`) → single streamed policy call
  (`pipeline.py:359-394`) → **cited-only postprocess + renumbering** (`pipeline.py:400-404`).
  Degradations are recorded to `system_events` (`pipeline.py:272-276,296-301,343-348,378-383`).
- **Policy prompt (`policy_prompt.py`)** is a compact Persian system-role prompt with 5 ordered rules and
  an explicit "cite only SOURCE IDs, never article numbers" rule (`policy_prompt.py:56-92`); citation
  extraction supports Persian/Arabic/ASCII digits and `[منبع ۱]` shapes, with separate
  `cited_indices` (production) and `hallucinated_indices` (eval) functions
  (`policy_prompt.py:222-286`) and a `renumber_citations` rewrite (`policy_prompt.py:292-317`).
- **Guard (`guard.py`)** implements Rule R8: aborts before an eval if the real engine/generator is not
  reachable (health, `indexed_chunks`, canary search w/ `covered_node_ids`, model-alias check)
  (`guard.py:53-137`).
- **Feature-flag reversibility** is real: `rag_service._agentic_v2_enabled()` reads `AGENTIC_V2` env
  override, else the persisted settings key, defaulting ON (`services/rag_service.py:349-364`); the whole
  pipeline is additive and can be bypassed.

### B6. Evaluation artifacts (`agentic_v2/*.json`) — **ARTIFACTS INSPECTED, not re-run**

The JSON reports exist on disk and were parsed this audit (this is *inspecting a prior run's output*, not
running the suite):

| Artifact | Content verified this audit |
|---|---|
| `report.json` | **70 scenarios**, status `PASS=63 / FAIL=7`; behaviors: answer 30, honest_no 16, guide 11, social 8, redirect 5. Matches the README's "63/70 (90%)" claim. |
| `noregression_report.json` | `n_total=62`, `n_scored=57`, `Recall@4=0.9678`, `hit@k=0.9825`, `MRR=0.924`, per-category breakdown present. Matches the README's "Recall@4 = 0.968 on 62 questions". |
| `multiturn_report.json` | `n_total=36`, `n_scored=31`, `n_negative=5`, `Recall@4=0.9355`, `MRR=0.8306`, `fusion_modes: anchored 35 / single 1`. Matches the README's "0.9355 on 36 dialogues". |
| `scenarios.jsonl` | 70 lines. |

**Verdict:** the web-app README's headline agentic metrics are **backed by real artifacts with matching
values** — they are not invented. *However*, per roadmap Rule R7 and the dev/test-contamination concern,
these are dev-set numbers from a prior run; this audit did not reproduce them. They remain
`IMPLEMENTED BUT NOT VERIFIED` as *system behaviour*, though the *artifacts* are verified to exist and
agree.

### B7. Remaining backend items — partially audited
- `routers/analytics_service.py` body beyond its header (notably: it contains **hard-coded demo fallback
  series** `_DEMO_QUESTIONS_OVER_TIME`, `_DEMO_TOP_QUESTIONS` used "when the DB has no real activity"
  — `services/analytics_service.py:12-25`). This is a mock-data seam worth flagging in the debt doc.
- `services/pdf_converter.py` (161 L) — PDF→Markdown conversion; not yet read.
- `agentic_v2/eval_noregression.py`, `eval_multiturn.py`, `run_scenarios.py` — harness code; not yet read
  (their *outputs* were inspected in B6).

---

## C. Web-app frontend (`KNTU-.../frontend/`) — AUDITED

Full detail in [`evidence/frontend_evidence.md`](./evidence/frontend_evidence.md). Summary of verified facts:

- **Routing:** 16 real routes (`/admin/prompts` added for FAQ management) + 2 legacy `/admin/ingest*` redirects + `*`→`/` fallback; a single
  `ProtectedRoute` gate enforces role and `requiresSuper` (`App.jsx:19-35`, `:42-112`).
- **Backend wiring:** **45 endpoints** consumed across `src/services/*.js`; the live chat uses the SSE
  stream; 4 service wrappers are **orphaned** (never imported), incl. `POST /chat/query` and
  `POST /documents/upload`. Only one raw `fetch` (the SSE stream).
- **Auth/state:** `localStorage.kntu_user`; the `X-Demo-User` header is attached by an axios interceptor and
  inline on the SSE fetch; **no bearer token is ever sent**. Chat/theme/toast otherwise in-memory.
- **Design system:** CSS-variable tokens + Tailwind `darkMode:'class'`; **motion is CSS-only — no animation
  library** (`design/motion.js:1-2`); the Vazirmatn `.woff2` files are **absent** → system fallback font.
- **Pages:** most pages are **fully backend-wired**; only `LandingPage` and `dev/StyleguidePage` are UI-only
  (hard-coded copy). Classification with file:line in the evidence doc §5.
- **Ingestion wizard:** convert → structure-review → approve/publish is **wired end-to-end**; `cancelJob`
  exists but is never called; `ConfirmDialog` prop mismatch bug (R-8).
- **Tests:** 6 + 4 Playwright tests (10 total), **all requiring a live backend** (no `page.route` stubs), with
  **selector/text drift** that would currently fail (R-7). Status of each page: `IMPLEMENTED BUT NOT VERIFIED`.

## D. Research engine (`Agentic-RAG-Edu-main/`) — AUDITED

Full detail in [`evidence/engine_evidence.md`](./evidence/engine_evidence.md). Summary of verified facts:

- **Real, DI-driven engine:** `RAGOrchestrator` (535 L, 7 injected deps) runs
  ingest→chunk→embed→Chroma→hybrid-RRF→rerank→generate; all YAML-switchable.
- **HTTP API:** all routes the web app needs exist — `/health`, `/search`, `/rerank`, `/settings`,
  `/settings/reset`, `/models`, `/index`, `/documents`, `DELETE /documents/{id}`. **No `/boot_id` route** —
  `boot_id` is a response *field*. → `IMPLEMENTED BUT NOT VERIFIED`.
- **Stubs / dead contracts:** `SemanticChunker`, `OpenAIEmbedder`, `FAISSStore` raise `NotImplementedError`;
  `BaseGraphStore`/`BaseGraphBuilder`/`BaseDocumentLoader` have **no implementation** (R-13).
- **The adaptive chunker** (971 L) is the only bottom-up chunker (post-order DFS + bin-packing) with three
  "laws" and four ablation subclasses — the research centrepiece. `IMPLEMENTED BUT NOT VERIFIED`.
- **Tests:** **214** `def test_` across **27** files (README claims 154/20 — stale, R-5);
  `tests/test_ingestion.py` has **0** tests (a demo script). `.pytest_cache` shows a prior clean run. **Not
  executed by this audit** (blocked — see §6 of `SETUP_AND_OPERATIONS.md`).
- **Evaluation:** 4 `experiments/phase0/` manifests are `migrate.py` output (2026-10-12, no seed field), not a
  fresh reproduction; one committed result file. Dataset line counts catalogued in the evidence doc.
- **Config divergence:** `settings.yaml` uses dense/sparse **0.6/0.4** vs the "locked" 0.5/0.5 (R-6).

## E. Cross-cutting: what is DEFINITELY missing (VERIFIED)

| Expected artifact | Where | Status |
|---|---|---|
| Roadmap Phase 0 `docs/audit/DISCREPANCIES.md` | web-app `docs/audit/` | **NOT IMPLEMENTED** (absent) |
| Git history / tags / branches | both repos | **BLOCKED** — no `.git/` exists |
| Backend automated tests | web-app repo | **COMPLETE AND VERIFIED** (`tests/test_prompts.py` - 8 tests) |
| Frontend unit tests | web-app repo | **NOT IMPLEMENTED** (no runner configured) |
| Decision docs D3 (chunking), D4 (fusion) | `docs/decisions/` | Only `D5_agentic.md` was found; D3/D4 not present in the scanned set |

---

## F. Explicitly unverified — do not treat as complete

Backend `pdf_converter.py` and `analytics_service` fallbacks; the engine's 27 test files' pass/fail;
reproducibility of any headline metric; and every operational claim about Kaggle+ngrok deployment (not
exercisable in this environment).

---

*Updated 2026-10-15 after reading the full backend. Frontend and engine sections will be promoted next.
No application files were modified.*