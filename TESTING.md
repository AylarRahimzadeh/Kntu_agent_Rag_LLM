# Testing and verification

This document covers the automated suites and the manual smoke checks used for the release. Run
commands from the repository root unless stated otherwise.

---

## 1. Environment

| Suite | Interpreter / tool |
|---|---|
| Backend | Python 3.11, `KNTU-Agentic-RAG-Chatbot-main/backend/.venv` |
| Frontend | Node 18+, `KNTU-Agentic-RAG-Chatbot-main/frontend` |
| Engine | Python 3.12, `Agentic-RAG-Edu-main` virtualenv |
| Hardware | Python 3.11, `hardware` virtualenv |
| Dataset tools | the engine virtualenv (needs `pymupdf`, `chromadb`) |

Create the backend and frontend environments as described in `RUNNING.md`. For the engine:

```powershell
cd Agentic-RAG-Edu-main
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

---

## 2. Backend tests

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

The 25 test modules cover auth/login, chat guard and token budget, memory capture/injection, prompts,
documents, dataset metadata, calendar, announcements, notifications, audit log, and admin dashboard.
The tests use a temporary SQLite database and do not require the RAG engine or network.

If a single module is easier to debug:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_chat_guard.py -q
.\.venv\Scripts\python.exe -m pytest tests\test_dataset_admin.py -q
```

---

## 3. Frontend build and E2E

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\frontend
npm install
npm run build
npx playwright install chromium
npm run test:e2e
```

`npm run build` must complete without errors. The Playwright suite expects the backend on port 8000
and the Vite dev server on 5173; start both first (see `RUNNING.md`). Some specs are intentionally
demo-mode tests and use mocked API responses.

Quality checks that do not need a browser:

```powershell
node scripts\check-contrast.mjs
node scripts\check-no-hardcoded-colors.mjs
node scripts\test-markdown-tables.mjs
```

---

## 4. Engine tests

```powershell
cd Agentic-RAG-Edu-main
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

The 30 test modules cover chunking, hierarchy parsing, table layout, hybrid retrieval, reranking,
embedding presets, evaluation metrics, generation runners, and the agentic evaluation harness.
Model-download tests may be skipped when the weights are not cached; GPU-only paths are marked and
can be excluded with `-m "not gpu"` if your checkout uses markers.

---

## 5. Hardware tests and simulation

```powershell
cd hardware
python -m pytest -q
```

The Python tests generate/verify the UTF-8 and Persian mapper test vectors. RTL simulation:

```powershell
cd hardware
.\run_decoder_tests.ps1
.\run_frontend_tests.ps1
```

These scripts expect Vivado `xsim`/`xvlog` in `PATH`. Synthesis and SAIF power flows are documented
in `hardware/README.md` and `hardware/synth/`.

---

## 6. Dataset verification

Run from the repository root with the engine virtualenv active:

```powershell
python dataset-audit\verify_dataset.py
```

Expected invariants:

- 183 manifest rows and 183 unique `doc_id` values;
- every `md_path` and `source_path` resolves;
- 1,861 chunks, none with an empty `chunk_id` or `text`;
- 123 articles / 197 notes;
- one duplicate document is flagged, not silently removed.

Optional indexing/export checks:

```powershell
python dataset-audit\phase3_build_index.py --embedder chroma
python dataset-audit\phase3_verify.py
python dataset-audit\phase3_5_export.py --preflight
```

The local index is written to `dataset-audit/knowledge/phase3_index/` and is gitignored. It uses a
lightweight ONNX embedder for plumbing checks, not the production BGE-M3 model.

---

## 7. Manual smoke checklist (offline mock mode)

Start the backend and frontend, then verify:

1. **Login:** `student` / `student123` reaches `/chat`; `admin` / `admin123` reaches `/admin`.
2. **Role gating:** a student cannot open `/admin` or `/admin/users`.
3. **Chat:** send a Persian question; a mock answer appears with a visible `mock`/offline banner and
   source cards.
4. **Dataset browser:** as admin, open `/admin/dataset`; search, filter by degree/type, open a
   document, switch between article and Markdown views, and download the source PDF.
5. **Memory:** as `student`, send “من ترم ۶ هستم و ۴۰ واحد پاس کردم”; check `/profile` for inferred
   facts. A manual fact must not be overwritten by an inferred one.
6. **Calendar:** as admin, create a multi-day event, refresh, edit it, and confirm it persists.
7. **Announcements/notifications:** create an announcement; confirm the student notification list
   updates.
8. **Admin settings:** change a RAG setting, save, refresh; the value persists in
   `backend/rag_settings.json` (gitignored).
9. **Audit log:** perform an admin action and confirm a row appears in `/admin/audit`.
10. **Dark mode / RTL / mobile width:** check the landing, chat, and admin pages at 360 px and 1440 px.

---

## 8. API smoke commands

```powershell
$H = @{'X-Demo-User'='student'}
$admin = @{'X-Demo-User'='admin'}

# health
Invoke-RestMethod http://127.0.0.1:8000/

# dataset list + one document's Markdown (admin)
Invoke-RestMethod "http://127.0.0.1:8000/api/admin/dataset/documents?page=1&page_size=5" -Headers $admin
Invoke-RestMethod "http://127.0.0.1:8000/api/admin/dataset/documents/all-regulation-001/markdown" -Headers $admin

# chat (send Persian as UTF-8 bytes in PowerShell)
$body = '{"question":"حداکثر سنوات مجاز تحصیل در کارشناسی چند نیمسال است؟","agent_mode":"rag"}'
Invoke-RestMethod http://127.0.0.1:8000/api/chat/query -Method Post `
  -ContentType 'application/json; charset=utf-8' -Headers $H `
  -Body ([Text.Encoding]::UTF8.GetBytes($body))

# student memory facts
Invoke-RestMethod "http://127.0.0.1:8000/api/auth/facts" -Headers $H
```

Use UTF-8 bytes for Persian text; otherwise PowerShell may replace characters with `?`.

---

## 9. Capacity, JMeter, and promptfoo

These suites are optional and require a running backend:

```powershell
cd testing
.\scripts\run_all.ps1          # mock-mode smoke/load driver
.\scripts\run_jmeter.ps1       # JMeter plans under jmeter/plans/
.\scripts\run_promptfoo.ps1    # promptfoo structural/routing/real suites
```

See `testing/README.md` for the full matrix and `testing/reports/` for the retained results
(`CAPACITY_SUMMARY.md`, `ACADEMIC_CAPACITY_REPORT.md`, `FINAL_TEST_REPORT.md`,
`HARDWARE_SIZING.md`, `MEMORY_PER_USER.md`).

The JMeter suite uses `jmeter/data/oversized.pdf` for the 413 payload test. The promptfoo real suite
needs the engine/generation server; the structural and routing suites run against mock mode.

---

## 10. Known limitations

| Item | Why |
|---|---|
| Real LLM answers | Require LM Studio or the Kaggle generation server; offline mode returns mock answers by design |
| Real retrieval/reranking | Requires the GPU engine or a CPU run with model weights; not executed by the unit suite |
| Full ingestion wizard | Requires `GEMINI_API_KEY` for PDF→Markdown conversion |
| Model-heavy engine tests | Skipped when weights/GPU are unavailable |
| Hardware synthesis/power | Requires Vivado and the target part; simulation scripts are included |
| Load numbers | Machine-dependent; the retained reports record the exact host and date |
