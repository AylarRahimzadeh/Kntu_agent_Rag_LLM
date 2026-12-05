# Running the KNTU RAG application locally

This guide covers the **web application** (FastAPI backend + React/Vite frontend). The default
configuration is the offline mock mode: no GPU, no model download, no external API, and no network.

Repository root used below is the folder containing this file. All commands are written for
PowerShell on Windows; the same commands work in any shell with the obvious path changes.

---

## 1. Prerequisites

| Component | Requirement |
|---|---|
| Backend | Python 3.11 (tested with 3.11.16) |
| Frontend | Node.js 18+ (tested with Node 24), npm 10+ |
| Engine (optional) | Python 3.12 + CUDA GPU for the full retrieval stack |
| Hardware (optional) | Python 3.11 + pytest; Vivado/xsim for RTL simulation |

No virtualenv, `node_modules`, database, or secret is shipped. Create them from the lock/requirements
files.

---

## 2. Backend on port 8000

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `backend\.env` and confirm the mock-mode defaults:

```ini
RAG_REMOTE_URL=
GEMINI_API_KEY=
```

`RAG_REMOTE_URL` empty means "use the built-in mock responder". `GEMINI_API_KEY` is only needed for
the admin PDF→Markdown ingestion wizard; the chat, dataset browser, auth, calendar, and admin pages
work without it.

Start the server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

Expected startup messages include `Application startup complete` and
`RAG ENGINE: DISABLED ... answers are MOCK.` Check:

- <http://127.0.0.1:8000/> → `{"message":"KNTU RAG API is running"}`
- <http://127.0.0.1:8000/docs> → interactive API documentation

The SQLite database, user state, settings, index state, and uploaded documents are created under
`backend/` on first run and are gitignored.

---

## 3. Frontend on port 5173

In a second terminal:

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\frontend
npm install
npm run dev
```

Open <http://localhost:5173/>.

`vite.config.js` proxies `/api` and `/static` to `http://localhost:8000`; the backend must run on
that port unless you change the proxy target as well.

Optional: to show the one-click demo-login card during development, create
`frontend\.env.development` with:

```ini
VITE_DEMO_MODE=true
```

Production builds ignore that file. The login page also accepts the demo credentials directly.

---

## 4. Demo accounts

| Role | Username | Password |
|---|---|---|
| System supervisor | `supervisor` | `super123` |
| Education officer (Electrical Engineering) | `admin` | `admin123` |
| Education officer (Computer Engineering) | `admin_cs` | `cs123` |
| Student | `student` | `student123` |
| Student | `sara` | `sara123` |
| Student (disabled) | `ali` | `ali123` |

Override any password with `DEMO_PASSWORD_*` in `backend\.env`. This is a thesis demo shim, not a
production identity provider.

Useful routes: `/chat`, `/dashboard`, `/profile`, and for admins `/admin`,
`/admin/documents`, `/admin/dataset`, `/admin/settings`, `/admin/users`, `/admin/calendar`,
`/admin/audit`, `/admin/announcements`.

---

## 5. Full retrieval + generation mode

The backend is a thin client; the engine and generation server run elsewhere.

### 5.1 Engine

On the GPU host (Kaggle or a local CUDA machine), from `Agentic-RAG-Edu-main/`:

```powershell
python -m pip install -r requirements.txt
$env:RAG_PHASE3_CHUNKS = "<repo>\dataset-audit\knowledge\chunks.jsonl"
$env:RAG_INDEX_SEED = "1"
$env:RAG_DEVICE = "cuda"
$env:RAG_SERVICE_API_KEY = "<shared-secret>"
uvicorn serving.app:app --host 0.0.0.0 --port 8001
```

The engine seeds its Chroma/BM25 index from the frozen `chunks.jsonl`. The first seed embeds 1,861
chunks and can take several minutes on a GPU; subsequent boots reuse the work directory. For a CPU
smoke test, use `RAG_DEVICE=cpu` and expect it to be slow.

### 5.2 Generation server

Use LM Studio's OpenAI-compatible server (`http://localhost:1234/v1`) or the Kaggle
`llama-cpp-python` server described in `Agentic-RAG-Edu-main/serving_generation/kaggle_runbook.md`.
Set in `backend\.env`:

```ini
LMSTUDIO_BASE_URL=http://localhost:1234/v1
LMSTUDIO_MODEL=gemma-4-e4b
LMSTUDIO_API_KEY=
```

### 5.3 Connect the backend

```ini
RAG_REMOTE_URL=http://<engine-host>:8001
RAG_REMOTE_API_KEY=<shared-secret>
```

Restart the backend. Startup logs should say `RAG ENGINE: reachable OK`. If the engine or generation
server stops, answers fall back to mock mode; the UI remains usable.

The full Kaggle runbooks are in:

- `Agentic-RAG-Edu-main/serving/kaggle_runbook.md` (retrieval engine)
- `Agentic-RAG-Edu-main/serving_generation/kaggle_runbook.md` (generation server)

No ngrok URL, API key, or model weight is committed.

---

## 6. Resetting demo state

Stop the backend, then delete the generated files:

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
Remove-Item kntu_rag.db,kntu_rag.db-shm,kntu_rag.db-wal -ErrorAction SilentlyContinue
Remove-Item users_state.json,rag_settings.json,index_state.json -ErrorAction SilentlyContinue
Remove-Item uploaded_docs -Recurse -Force -ErrorAction SilentlyContinue
```

They are recreated on the next start. Dataset metadata overrides live in
`dataset-audit\knowledge\metadata_overrides.json`; delete that file to reset admin metadata edits.

---

## 7. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| UI loads but every request is 500 / `ECONNREFUSED` | Backend is not on port 8000 | Start it on 8000 or change the Vite proxy target |
| `[WinError 10048]` port already in use | A previous server is still running | Kill the process on port 8000/5173 |
| Answers are slow and show a `mock` banner | `RAG_REMOTE_URL` points to a dead tunnel | Empty `RAG_REMOTE_URL` and restart, or refresh the tunnel URL |
| `ModuleNotFoundError` | Wrong Python environment | Use `.\.venv\Scripts\python.exe -m ...` |
| PDF upload returns 503 | `GEMINI_API_KEY` is empty or the proxy is wrong | Set the key; set `GEMINI_PROXY_URL=` to connect directly |
| Dataset page is empty | `dataset-audit/` was moved | Restore the folder at the repository root, or set `KNTU_DATASET_DIR` |
| E2E tests cannot start | Playwright browser missing / backend down | `npx playwright install chromium`, start the backend first |
