# KNTU Agentic RAG — Bachelor's Thesis Codebase

A complete, self-contained release of a Bachelor's thesis project at K. N. Toosi University of
Technology (KNTU): an evidence-first Agentic RAG system for Persian university regulations, with a
FastAPI + React product layer, a retrieval/generation engine, the frozen corpus, evaluation and
capacity analyses, and a simulation-only hardware extension.

The web application runs **offline in mock mode** with no GPU, no external API, and no network. The
full retrieval/generation stack is included and can be connected to a GPU host when needed.

---

## Contents

| Path | What it is |
|---|---|
| `KNTU-Agentic-RAG-Chatbot-main/` | Product layer: FastAPI backend, React/Vite frontend, agentic policy pipeline, auth, admin console, tests |
| `Agentic-RAG-Edu-main/` | Research engine: hierarchy-aware ingestion, adaptive chunking, hybrid retrieval, cross-encoder reranking, generation clients, evaluation harness |
| `dataset-audit/` | Frozen corpus manifest, article/outline/chunk JSONL, gold questions, audit and evaluation reports, verification/export tools |
| `final_database/` | 183 source PDFs (the original regulation/bylaw/curriculum documents) |
| `final_database_md/` | Markdown conversions of the corpus plus extracted images/assets |
| `testing/` | Capacity, JMeter, and promptfoo harnesses plus the consolidated test reports |
| `project-audit/` | Architecture review, implementation status, risk register, professor-feedback gap analysis, phase reports, evidence |
| `hardware/` | SystemVerilog UTF-8 decoder, Persian mapper/tokenizer, testbenches, synthesis/power scripts, Python tooling |
| `Report/` | Full thesis PDF/Markdown and the hardware report |
| `deploy/` | Optional PostgreSQL compose file for multi-worker deployment |

The corpus contains **183 manifest records** (one duplicate is explicitly flagged), **182 unique
documents**, **123 articles / 197 notes**, and **1,861 retrieval chunks**. Dataset size is about
117 MB; the whole repository is about 150 MB.

---

## Architecture

```
React frontend (Vite + Tailwind)
        |
        | REST /api (Vite dev proxy)
        v
FastAPI backend (this repository)
  - auth / roles / student memory / calendar / announcements
  - document ingestion + admin dataset browser
  - agentic_v2 evidence-first policy pipeline
        |
        | HTTP /search, /rerank              HTTP OpenAI-compatible /chat
        v                                          v
Agentic-RAG-Edu engine                     Generation server
(embedding + hybrid retrieval +            (LM Studio locally, or a
 cross-encoder reranking; GPU host)         Kaggle llama-cpp-python tunnel)
        ^
        |
Frozen corpus: dataset-audit/knowledge/chunks.jsonl
```

If the engine or generation server is unreachable, the backend degrades transparently to a
keyword-based mock responder and marks answers as `mock: true`. That is the intended offline demo
mode, not a failure.

### Agentic layer

`KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/` is an **evidence-first** conversational layer:
it gathers evidence first and then makes one policy decision among answer, clarify, decline, and
redirect. It does not plan, loop, or select tools at run time. See
`Agentic-RAG-Edu-main/docs/decisions/D5_agentic.md` and the component README for the design and
evaluation.

---

## Quick start — offline mock mode

Prerequisites: Python 3.11 for the backend, Node.js 18+ (tested with Node 24), and PowerShell on
Windows (the commands are portable to any shell with small adjustments).

### 1. Backend (port 8000)

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# For running the test suite, also install:
# .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Keep RAG_REMOTE_URL empty for mock mode.
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

Sanity check: <http://127.0.0.1:8000/> should return
`{"message":"KNTU RAG API is running"}` and <http://127.0.0.1:8000/docs> shows the API.

`GEMINI_API_KEY` is only needed for the admin PDF-upload converter. It can stay empty for the chat
demo and dataset browser.

### 2. Frontend (port 5173)

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\frontend
npm install
npm run dev
```

Open <http://localhost:5173/>. The Vite proxy is hard-wired to `http://localhost:8000`; if you change
the backend port, update `vite.config.js` too.

### 3. Demo accounts

| Role | Username | Password |
|---|---|---|
| System supervisor | `supervisor` | `super123` |
| Education officer (EE) | `admin` | `admin123` |
| Education officer (CS) | `admin_cs` | `cs123` |
| Student | `student` | `student123` |
| Student | `sara` | `sara123` |
| Student (disabled) | `ali` | `ali123` |

These are demo defaults and can be overridden in `backend/.env` (`DEMO_PASSWORD_*`). Auth is a
prototype shim, not production authentication.

---

## Full retrieval + generation mode (optional)

The backend never loads a model. Start the engine on a GPU host (Kaggle T4/P100 or a local CUDA
machine) and point the backend at it:

```powershell
# On the engine host — see Agentic-RAG-Edu-main/serving/kaggle_runbook.md
$env:RAG_PHASE3_CHUNKS = "<repo>\dataset-audit\knowledge\chunks.jsonl"
$env:RAG_INDEX_SEED = "1"
$env:RAG_DEVICE = "cuda"
$env:RAG_SERVICE_API_KEY = "<shared-secret>"
uvicorn serving.app:app --host 0.0.0.0 --port 8001
```

Then set in `KNTU-Agentic-RAG-Chatbot-main/backend/.env`:

```ini
RAG_REMOTE_URL=http://<engine-host>:8001
RAG_REMOTE_API_KEY=<shared-secret>
```

Generation is an OpenAI-compatible server (LM Studio at `http://localhost:1234/v1`, or the Kaggle
`llama-cpp-python` server). Set `LMSTUDIO_BASE_URL`, `LMSTUDIO_MODEL`, and `LMSTUDIO_API_KEY` in the
same `.env`. The engine seeds directly from the frozen `chunks.jsonl`; it does not re-chunk the PDFs.
No model weights, tunnels, or API keys are shipped in this repository.

---

## Dataset

Runtime layout (paths are resolved relative to the repository root by
`KNTU-Agentic-RAG-Chatbot-main/backend/config.py`):

```
dataset-audit/
  manifest.csv                 one row per document, source of truth
  manifest_stats.json          counts by degree/type
  knowledge/
    articles.jsonl             article/note structure
    outline.jsonl              outline for non-article documents
    chunks.jsonl               1,861 Phase-3 retrieval chunks
    cross_refs.jsonl           cross-reference graph
    gold_questions.jsonl       gold questions used by the audit
    forms_registry.json        sidecar form metadata (aliases, degrees, versions)
    stats.json                 corpus counts
  *.md                         audit, conversion, and phase reports
final_database/                source PDFs, by degree/track
final_database_md/             Markdown conversions + assets
```

The admin document browser reads `manifest.csv`, `articles.jsonl`, `outline.jsonl`, `chunks.jsonl`,
`final_database/`, and `final_database_md/`. The engine reads `chunks.jsonl` via
`RAG_PHASE3_CHUNKS`. Metadata edits from the admin UI are written to the ignored sidecar
`dataset-audit/knowledge/metadata_overrides.json`; the frozen files are never mutated.

### Forms in chat

The 27 forms in the corpus (`doc_type=form`) are first-class chat attachments. `backend/services/
forms_service.py` reads `dataset-audit/knowledge/forms_registry.json` and applies two deterministic
rules after evidence retrieval: a direct form request sends the file immediately (short-circuiting
generation), while an informational question related to a form appends an offer card the student
can accept with one click. When two versions of the same form exist, the newer one is sent first and
the older edition is exposed as an additional download link. Files are streamed by the authenticated
`GET /api/forms/{doc_id}/file` endpoint. Form metadata was built and validated separately
(`python dataset-audit/build_forms_registry.py`, `python dataset-audit/verify_forms_retrieval.py`:
27/27 forms retrieved top-5 on the live engine) and then promoted into `manifest.csv` /
`chunks.jsonl` with `dataset-audit/promote_forms_metadata.py`.

### Verify or rebuild the dataset

Run these from the repository root with the engine virtualenv active:

```powershell
python dataset-audit\verify_dataset.py          # coverage + integrity, read-only
python dataset-audit\build_manifest.py          # rebuild manifest.csv from final_database*
python dataset-audit\scan_duplicates.py         # duplicate/similarity audit
python dataset-audit\phase3_build_index.py --embedder chroma
python dataset-audit\phase3_verify.py           # local Chroma/BM25 acceptance checks
python dataset-audit\phase3_5_export.py --preflight
python dataset-audit\build_knowledge_base.py --write
```

`phase3_build_index.py` writes a local index under `dataset-audit/knowledge/phase3_index/` (ignored).
The production index is built by the GPU engine from the same `chunks.jsonl`; it is not committed
because it is model-dependent and reproducible.

The corpus is read-only at runtime. If you add or replace a regulation, rebuild `manifest.csv`, the
Markdown layer, and `chunks.jsonl` through the documented scripts, then rebuild the engine index.

---

## Analyses and evidence

| Document | What it answers |
|---|---|
| `project-audit/ARCHITECTURE.md` | End-to-end architecture and component contracts |
| `project-audit/IMPLEMENTATION_STATUS.md` | What is implemented vs. planned |
| `project-audit/TECHNICAL_DEBT_AND_RISKS.md` | Known risks and mitigations |
| `project-audit/PROFESSOR_FEEDBACK_GAP_ANALYSIS.md` | Thesis feedback mapped to evidence |
| `project-audit/ROADMAP_AUDIT.md` | Prior roadmap vs. actual implementation |
| `project-audit/evidence/*.md` | Capacity, engine, frontend, observability, token-budget evidence |
| `project-audit/phase*/PHASE*_REPORT.md` | Phase-by-phase engineering/audit reports |
| `testing/reports/CAPACITY_SUMMARY.md` | Capacity/concurrency results |
| `testing/reports/ACADEMIC_CAPACITY_REPORT.md` | Persian academic write-up of the capacity study |
| `testing/reports/FINAL_TEST_REPORT.md` | Consolidated test results |
| `testing/reports/HARDWARE_SIZING.md`, `MEMORY_PER_USER.md` | Resource sizing |
| `dataset-audit/report.md`, `phase*_report.md`, `phase7_eval_*.md` | Corpus audit and retrieval evaluations |
| `Agentic-RAG-Edu-main/evaluation/results/` | Retrieval/generation evaluation outputs |
| `Agentic-RAG-Edu-main/experiments/phase0/` | Reproducible experiment manifests and per-question results |
| `Report/Thesis_Full_Master.pdf` | Full thesis |
| `Report/Hardware/Hardware_Report.pdf` | Hardware extension report |

Historical working notes (handoffs, next-chat prompts, draft gold sets, old UI roadmaps) were removed
from this release; the reports and evidence above are the retained analyses.

---

## Tests

```powershell
# Backend (25 test modules; some cover integration paths)
cd KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe -m pytest -q

# Frontend build + Playwright end-to-end suite
cd KNTU-Agentic-RAG-Chatbot-main\frontend
npm run build
npx playwright install chromium
npm run test:e2e

# Engine (30 test modules; model-heavy tests may skip without weights/GPU)
cd Agentic-RAG-Edu-main
python -m pytest -q

# Hardware simulation helpers
cd hardware
python -m pytest -q
```

Capacity, JMeter, and promptfoo suites are documented in `testing/README.md`; they expect a running
backend and are optional for code review. The Vivado/xsim flows are described in
`hardware/README.md`.

---

## Configuration, policies, and safety

- All tunables are documented in `KNTU-Agentic-RAG-Chatbot-main/backend/.env.example`: concurrency,
  request queue, rate limit, token budget, daily quota, remote engine, generation server, Gemini
  conversion, and demo passwords.
- Conversation policy lives in code, not in a hidden service:
  `backend/agentic_v2/policy_prompt.py`, `backend/agentic_v2/guard.py`,
  `backend/services/chat_guard.py`, `backend/services/prompt_service.py`, `backend/prompts/`, and
  `Agentic-RAG-Edu-main/modules/generation/rag_prompt.py`.
- Student memory behaviour is documented in `KNTU-Agentic-RAG-Chatbot-main/docs/MEMORY.md`; the
  design decisions are in `docs/decisions/D5_agentic.md`.
- No `.env`, API key, database, uploaded document, tunnel URL, or runtime state is committed. The
  demo passwords in `config.py` are public defaults, not secrets; override them for any deployment.
- The app is a research prototype: single-node SQLite by default, optional PostgreSQL for multiple
  workers (`deploy/postgres/docker-compose.yml`), and free-tier Kaggle GPU sessions for the full
  pipeline.

---

## Hardware extension

`hardware/` is a simulation-only SystemVerilog extension for Persian text normalization/tokenization:
a streaming UTF-8 decoder, Persian character mapper, tokenizer, testbenches, synthesis scripts, and
SAIF power/throughput measurement. It is independent of the web app and is documented in
`hardware/README.md`; the thesis discussion is in `Report/Hardware/`.

---

## License and data

The two application codebases are MIT-licensed (see their `LICENSE` files). The corpus is a frozen
snapshot of publicly available KNTU regulations, bylaws, curricula, and forms prepared for this
thesis; it contains no student records. `final_database/` is included to make the dataset browser and
evaluation reproducible. If you republish the corpus, keep the original document provenance and the
`manifest.csv` checksums intact.
