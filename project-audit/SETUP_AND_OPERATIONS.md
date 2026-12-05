# SETUP_AND_OPERATIONS.md — Setup, Environment, and Commands

> **Secret policy:** This document lists environment **variable names** only. No secret values are
> reproduced. `backend/.env` exists in the tree and was deliberately not opened. The variable names
> below were read from `backend/.env.example` (values blank).

**Audit date:** 2026-10-15

---

## 1. Prerequisites (as declared by the projects)

| Component | Declared runtime | Evidence |
|---|---|---|
| Web-app backend | Python (3.11 implied by the committed `backend/.venv/Lib/.../python3.11`) | `backend/requirements.txt`; `.venv/Include/site/python3.11` |
| Web-app frontend | Node + Vite 5, React 18 | `frontend/package.json` (`"type":"module"`, vite ^5.2) |
| Engine | Python 3.12 on Kaggle (per notebook comments; `hazm==0.12.1` "verified on Python 3.12") | `requirements.txt:2-3`; `serving/kaggle_runbook.md` |

No `runtime.txt`, `Dockerfile`, `docker-compose`, or CI config was found in either repo.

---

## 2. Web app — backend

Documented commands (`README.md:181-190`):

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env          # optional; every value is optional
python -m uvicorn main:app --reload --port 8000
```

- Interactive docs documented at `http://localhost:8000/docs` (`README.md:190`).
- `.env` is auto-loaded by `python-dotenv` at import time (`backend/config.py:11`).
- On startup the app creates SQLite tables, runs the additive migration, creates the upload dir, and logs
  remote-engine reachability (`backend/main.py:45-52`).
- **Dependencies** (`backend/requirements.txt`, 9 pins): fastapi 0.111.0, uvicorn[standard] 0.29.0,
  sqlalchemy 2.0.30, pydantic 2.7.1, python-multipart 0.0.9, aiofiles 23.2.1, httpx 0.28.1,
  python-dotenv 1.0.1, pypdf 4.2.0.

### ⚠️ Port inconsistency (verified)
At audit time the README used **port 8000** while the Vite proxy sent `/api` to
**`http://localhost:8888`**. In the release both the README/`RUNNING.md` and
`frontend/vite.config.js` use **port 8000**, so this historical finding no longer applies. It is
retained as provenance; see **R-3** in `TECHNICAL_DEBT_AND_RISKS.md`.

---

## 3. Web app — frontend

```bash
cd frontend
npm install
npm run dev            # Vite dev server on http://localhost:5173  (README.md:196-201)
```

Package scripts (`frontend/package.json:6-11`): `dev`, `build`, `preview`, `test:e2e`.
- `npm run build` → `vite build` → outputs `frontend/dist/` (the committed `dist/` is build output).
- `npm run preview` → serves the built app; **used as the e2e `webServer`** (`frontend/playwright.config.js`).
- `npm run test:e2e` → `playwright test` (Playwright ^1.64; `channel: chrome`; three RTL viewport projects).
- **No unit-test runner** (no Vitest/Jest) is configured.

Frontend env (`frontend/.env.example`): `VITE_DEMO_MODE` (default `false`) — gates the login page's
one-click demo buttons.

---

## 4. Engine — local and Kaggle

```bash
cd Agentic-RAG-Edu-main
pip install -r requirements.txt          # or requirements.local.txt (see below)
```

- The engine is driven from Kaggle notebooks, not a local server. `serving/kaggle_runbook.md` is the
  authoritative recipe: clone repo → pin `hazm==0.12.1` / `numpy==1.26.4` / `chromadb==0.5.0` + **restart
  the kernel** → verify hazm → set env → `create_app()` → run uvicorn in a thread → open an ngrok tunnel →
  smoke-test `/health` and `/search`.
- `serving/app.py` exposes `create_app(...)`; `app` is `None` unless `RAG_AUTOBUILD=1` (`serving/app.py:215-217`).
- Engine HTTP API (verified present): `GET /health`, `POST /search`, `POST /rerank`, `GET/PUT /settings`,
  `POST /settings/reset`, `GET /models`, `POST /index`, `POST /documents`, `DELETE /documents/{doc_id}`.
- **`requirements.txt` vs `requirements.local.txt`:** the local file's header claims a *one-line* diff, but
  the real diff is **two** package changes — it adds `langchain-text-splitters>=1.1.0` and bumps
  `tqdm` 4.66.4 → 4.67.3. The comment also states the committed pins are not frozen "until Phase 0.2"
  (`requirements.local.txt:1-6`).

---

## 5. Environment variables (names only — no values)

These are the **only** configuration inputs; all have in-code fallbacks except the tunnelled services,
which simply disable when unset.

| Variable | Consumer | Effect when unset |
|---|---|---|
| `RAG_REMOTE_URL` | `config.py:166` | remote retrieval disabled → keyword mock |
| `RAG_REMOTE_API_KEY` | `config.py:167` | no bearer header on engine calls |
| `RAG_REMOTE_TIMEOUT` | `config.py:168` | default 30 s |
| `LMSTUDIO_BASE_URL` | `config.py:195` | default `http://localhost:1234/v1` |
| `LMSTUDIO_MODEL` | `config.py:196` | default `gemma-4-e4b` |
| `LMSTUDIO_TIMEOUT` | `config.py:197` | default 120 s |
| `LMSTUDIO_API_KEY` | `config.py:200` | no bearer header on generation calls |
| `OPENAI_API_KEY` | `config.py:223` | judge disabled (eval only; **never** in chat path) |
| `OPENAI_JUDGE_MODEL` | `config.py:224` | default `gpt-4o-mini` |
| `OPENAI_BASE_URL` | `config.py:225` | default official API |
| `OPENAI_JUDGE_TIMEOUT` | `config.py:226` | default 30 s |
| `DEMO_PASSWORD_SUPERVISOR` / `_ADMIN` / `_ADMIN_CS` / `_STUDENT` / `_SARA` / `_ALI` | `config.py:44-104` | **fall back to committed plaintext defaults** (see R-1) |
| `AGENTIC_V2` | `services/rag_service.py:358` | overrides the settings flag; else default ON |
| `RAG_AUTOBUILD` | `serving/app.py:215` (engine) | engine app object stays `None` |
| `RAG_SERVICE_API_KEY` | `serving/app.py:128` (engine) | engine bearer gate becomes a no-op |
| `RAG_INDEX_SEED`, `RAG_DOCS_DIR`, `RAG_WORK_DIR` | engine Kaggle runbook | seed indexing / corpus path |
| `VITE_DEMO_MODE` | frontend | demo quick-login buttons hidden |

**Kaggle secrets required by the notebooks** (names from `README.md:206-217`): `NGROK_AUTH_TOKEN_RAG_Backend`,
`NGROK_AUTH_TOKEN_GEN`, `RAG_API_KEY`, `KNTU_GEN_API_KEY`, `GITHUB_TOKEN`.

---

## 6. Commands actually executed during this audit

The audit ran whatever was runnable in the sandbox. Full honesty table:

| Command | Result | Notes |
|---|---|---|
| `node scripts/check-contrast.mjs` (frontend) | ✅ **RAN — PASS** (exit 0) | 8/8 contrast pairs pass (body light 10.98:1, etc.) |
| `node scripts/check-no-hardcoded-colors.mjs` (frontend) | ✅ **RAN — PASS** (exit 0) | "no hard-coded colors outside allowlist" |
| Python spot-checks of `evaluation/stats/compare.py` | ✅ **RAN — correct** | `bootstrap_mean_ci` 1..5 → mean 3.0, CI (1.80, 4.20); `exact_mcnemar(0,0)=1.0`; `wilcoxon` all-positive → p≈0.036; `holm` parses; `wilson(0,10)` upper≈0.278 |
| Import `evaluation.stats.compare`, `evaluation.metrics.retrieval_metrics`, `evaluation.fusion_systems` | ✅ imports OK | pure-Python + numpy/pandas only |
| `pip install pytest scipy` | ❌ **FAILED** | network blocked: `ProxyError … 403 Forbidden` — **cannot install anything** |
| Engine `pytest tests/` | ⛔ **NOT RUNNABLE** | pytest absent (installs blocked); committed `.venv/` is a **Windows** venv (`Scripts/*.exe`), unusable on Linux; heavy deps (torch, chromadb, transformers, sentence-transformers, rank_bm25, hazm) all absent |
| `python -c "import main"` (backend) | ❌ FAILED | `ModuleNotFoundError: fastapi` — backend deps absent |
| Frontend `npm run test:e2e` (Playwright) | ⛔ **NOT RUN** | requires installed Playwright browsers + a running backend + `npm run preview`; not attempted |

**Consequence for status labels:** no pytest suite and no end-to-end/Playwright suite could be executed, so
no feature can be labelled `COMPLETE & VERIFIED` on the strength of a test run. The two static frontend
checks genuinely passed, and the stats functions were genuinely exercised — those specific results are
facts. Everything else is `IMPLEMENTED BUT NOT VERIFIED`.

### Evidence of a prior clean test run (not this audit)
A committed `.pytest_cache/` in the engine repo holds **214 cached test node IDs** and
`lastfailed = {}` — i.e. a previous session ran the (then-current) suite with **no failures recorded**.
This is *history*, not a run performed here; it corroborates that the suite was green at some point but is
not proof of current status.

---

## 7. Operational workflow (as designed)

The intended live topology (both READMEs, corroborated by `rag_remote.py` docstring) is:

1. Start the **Kaggle retrieval engine** notebook → ngrok URL → set `RAG_REMOTE_URL` on the laptop.
2. Start the **Kaggle generation server** notebook (llama-cpp + Gemma-4-E4B Q4_K_M) → ngrok URL → set
   `LMSTUDIO_BASE_URL`.
3. Run the laptop backend (uvicorn) and frontend (Vite).
4. Requests: browser → Vite (`/api`) → FastAPI → engine `/search` (+ `/rerank`) → LM Studio `/chat/completions`.

Graceful degradation is a designed feature, recorded through `system_events` (`services/system_events.py`)
and surfaced on the admin settings page:
- engine unreachable → keyword mock (each event flagged `mock: True`);
- generation unreachable but retrieval worked → offline notice that still lists real sources;
- `/rerank` unreachable → CW-RRF rank fusion fallback.

**Not exercisable in this audit:** the Kaggle+ngrok path (needs GPU, Kaggle secrets, live tunnels). The
README itself labels this a *research prototype* for 1–5 concurrent users with rotating tunnel URLs
(`README.md:7`).

---

*Setup facts are read from the repos; only the commands listed in §6 were executed, with the stated
results. No application files were modified.*