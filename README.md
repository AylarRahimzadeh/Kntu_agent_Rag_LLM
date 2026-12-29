# KNTU Agentic RAG — Bachelor's Thesis Codebase

A complete, self-contained release of a Bachelor's thesis project at K. N. Toosi University of
Technology (KNTU): an evidence-first Agentic RAG system for Persian university regulations, with a
FastAPI + React product layer, a retrieval/generation engine, the frozen corpus, evaluation and
capacity analyses, and a simulation-only hardware extension.

The web application runs **offline in mock mode** with no GPU, no external API, and no network. The
full retrieval/generation stack is included and can be connected to a GPU host when needed.

> **Canonical state (Phase 0-2, 2026-12-29):** the live corpus build is `phase3-v3-table`:
> **1,889 base chunks** (`dataset-audit/knowledge_v3/chunks.jsonl`) plus **2,151 table chunks**,
> delivered as **4,040 indexed chunks** in `dataset-audit/knowledge_table_v2/chunks_table.jsonl`.
> Phase 2 node-aware retrieval/reranking is implemented in
> `KNTU-Agentic-RAG-Chatbot-main/backend/services/node_rerank.py` and enabled through the
> `NODE_AWARE_*` flags in `backend/.env` (see *Node-aware retrieval/reranking (Phase 2)* below).
> The updated thesis draft is `payannameh_draft/Thesis_v2.md` (Word/PDF alongside it); older
> `Thesis*` files and the historical 1,861-chunk baseline snapshot are kept for comparison.

---

## Contents

| Path | What it is |
|---|---|
| `KNTU-Agentic-RAG-Chatbot-main/` | Product layer: FastAPI backend, React/Vite frontend, agentic policy pipeline, auth, admin console, tests |
| `Agentic-RAG-Edu-main/` | Research engine: hierarchy-aware ingestion, adaptive chunking, hybrid retrieval, cross-encoder reranking, generation clients, evaluation harness |
| `dataset-audit/` | Frozen corpus manifest, historical `knowledge/` baseline + canonical Phase-1 `knowledge_v3/` and `knowledge_table_v2/` chunks, gold questions, audit and evaluation reports, verification/export tools |
| `final_database/` | 184 source PDFs (the original regulation/bylaw/curriculum documents) |
| `final_database_md/` | Markdown conversions of the corpus plus extracted images/assets |
| `testing/` | Capacity, JMeter, and promptfoo harnesses plus the consolidated test reports (including Phase 0-2 reports) |
| `project-audit/` | Architecture review, implementation status, risk register, professor-feedback gap analysis, phase reports, evidence |
| `hardware/` | SystemVerilog UTF-8 decoder, Persian mapper/tokenizer, testbenches, synthesis/power scripts, Python tooling |
| `payannameh_draft/` | Updated thesis draft for Phase 0-2 (`Thesis_v2.md`, `Thesis_v2.docx`, `Thesis_v2.pdf`, figures, build config) |
| `Report/` | Earlier thesis PDF/Markdown and the hardware report (historical; current draft under `payannameh_draft/`) |
| `deploy/` | Phase 1/2 deploy + rollback guides (`phase1_v3_20261228/`, `phase2_node_aware_20261229/`) and optional PostgreSQL compose file |

The canonical corpus (build `phase3-v3-table`) contains **184 manifest records** (one duplicate is
explicitly flagged), **183 chunked documents**, **139 articles / 197 notes**, **1,889 base chunks**
in `dataset-audit/knowledge_v3/chunks.jsonl`, and **2,151 table chunks**. The combined table-aware
file `dataset-audit/knowledge_table_v2/chunks_table.jsonl` contains **4,040 chunks** (1,889 base +
2,151 table). `dataset-audit/knowledge/chunks.jsonl` now has 1,879 chunks (1,861 historical base + 18 کهاد
additions); the older 1,861-chunk snapshot remains as the historical A/B baseline.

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
Frozen corpus: dataset-audit/knowledge_table_v2/chunks_table.jsonl
               (phase3-v3-table: 4,040 chunks)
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

### Node-aware retrieval/reranking (Phase 2)

`backend/services/node_rerank.py` adds opt-in node-aware retrieval and reranking on top of the
evidence-first pipeline: a deeper hybrid candidate pool, compact hierarchy-path context sent to the
remote cross-encoder, a small structural-intent boost (`NODE_AWARE_BOOST_ALPHA`), and
hierarchy-path deduplication. The flags are documented in `backend/.env.example` (default off) and
enabled in the local Phase 2 runtime as:

```ini
NODE_AWARE_RETRIEVAL=1
NODE_AWARE_POOL_K=32
NODE_AWARE_PATH_CONTEXT=1
NODE_AWARE_BOOST_ALPHA=0.05
NODE_AWARE_DEDUP=path
```

Deployment and one-line rollback (`NODE_AWARE_RETRIEVAL=0`, no reindex needed) are documented in
`deploy/phase2_node_aware_20261229/README.md`; final retrieval-only A/B metrics and the pending
Phase 2 end-to-end status are in `testing/reports/phase2_v3/PHASE2_REPORT.md` and
`testing/reports/phase2_prod_v3_path32_alpha005_20261228/scorecard.md`.

---

## Quick start - offline mock mode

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
# On the engine host - see Agentic-RAG-Edu-main/serving/kaggle_runbook.md
# Canonical Phase 1 table-aware corpus (4,040 chunks, build phase3-v3-table)
$env:RAG_PHASE3_CHUNKS = "<repo>\dataset-audit\knowledge_table_v2\chunks_table.jsonl"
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
same `.env`. The engine seeds directly from the frozen table-aware `chunks_table.jsonl` (4,040
chunks in build `phase3-v3-table`); it does not re-chunk the PDFs. For the production Kaggle
deployment, follow `deploy/phase1_v3_20261228/README.md` with `PHASE3_VECTOR_INCLUDE_HIERARCHY=concise`
and verify `GET /chunks/status?build_id=phase3-v3-table` returns `phase3_count = bm25_count = 4040`.
No model weights, tunnels, or API keys are shipped in this repository.

---

## Dataset

Runtime layout (paths are resolved relative to the repository root by
`KNTU-Agentic-RAG-Chatbot-main/backend/config.py`):

```
dataset-audit/
  manifest.csv                 one row per document, source of truth
  manifest_stats.json          counts by degree/type
  knowledge/                   frozen base corpus + metadata (admin browser / historical baseline)
    articles.jsonl             article/note structure
    outline.jsonl              outline for non-article documents
    chunks.jsonl               1,879 chunks (1,861 historical + 18 کهاد additions)
    cross_refs.jsonl           cross-reference graph
    gold_questions.jsonl       gold questions used by the audit
    forms_registry.json        sidecar form metadata (aliases, degrees, versions)
    stats.json                 corpus counts
  knowledge_v3/
    chunks.jsonl               1,889 base chunks (Phase 1; hierarchy_path populated)
  knowledge_table_v2/
    chunks_table.jsonl         4,040 chunks = 1,889 base + 2,151 table chunks (phase3-v3-table)
  *.md                         audit, conversion, and phase reports
final_database/                source PDFs, by degree/track
final_database_md/             Markdown conversions + assets
```

The admin document browser reads `manifest.csv`, `articles.jsonl`, `outline.jsonl`, the legacy
1,879-chunk `knowledge/chunks.jsonl`, `final_database/`, and `final_database_md/`. The retrieval
engine reads the canonical 4,040-chunk table-aware corpus
`knowledge_table_v2/chunks_table.jsonl` via `RAG_PHASE3_CHUNKS` (build `phase3-v3-table`).
Metadata edits from the admin UI are written to the ignored sidecar
`dataset-audit/knowledge/metadata_overrides.json`; the frozen files are never mutated. Phase 0/1
corpus validation and audit artifacts live under `testing/reports/node_alignment_phase0_20261228/`
and `testing/reports/phase1_v3/`.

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
python testing\build_phase1_corpus.py           # rebuild canonical knowledge_v3/ + knowledge_table_v2/
python dataset-audit\phase3_build_index.py --embedder chroma
python dataset-audit\phase3_verify.py           # local Chroma/BM25 acceptance checks
python dataset-audit\phase3_5_export.py --preflight
python dataset-audit\build_knowledge_base.py --write
```

`phase3_build_index.py` writes a local index under `dataset-audit/knowledge/phase3_index/` (ignored).
The production index is built by the GPU engine from the canonical table-aware chunk file
`dataset-audit/knowledge_table_v2/chunks_table.jsonl` (4,040 chunks, `build_id="phase3-v3-table"`,
`PHASE3_VECTOR_INCLUDE_HIERARCHY=concise`); it is not committed because it is model-dependent and
reproducible. Deployment/rollback steps are in `deploy/phase1_v3_20261228/README.md`.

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
| `testing/reports/node_alignment_phase0_20261228/` | Phase 0 node-alignment audit (173 gold references; strict/canonical/alias) |
| `testing/reports/phase1_v3/PHASE1_REPORT.md`, `PHASE1_PRODUCTION_AB.md` | Phase 1 v3 corpus/table index and production A/B results |
| `testing/reports/phase2_v3/PHASE2_REPORT.md` | Phase 2 node-aware retrieval/reranking implementation and evaluation (e2e pending) |
| `testing/reports/phase2_prod_v3_path32_alpha005_20261228/scorecard.md` | Final Phase 2 retrieval-only scorecard (147 positive / 20 negative questions) |
| `deploy/phase1_v3_20261228/README.md`, `deploy/phase2_node_aware_20261229/README.md` | Corpus/index and Phase 2 deploy + rollback instructions |
| `payannameh_draft/Thesis_v2.md` | Updated thesis draft for Phase 0-2 (Word/PDF alongside) |
| `Agentic-RAG-Edu-main/evaluation/results/` | Retrieval/generation evaluation outputs |
| `Agentic-RAG-Edu-main/experiments/phase0/` | Reproducible experiment manifests and per-question results |
| `Report/Thesis_Full_Master.pdf` | Earlier thesis snapshot (historical; latest draft in `payannameh_draft/Thesis_v2.*`) |
| `Report/Hardware/Hardware_Report.pdf` | Hardware extension report |

Historical working notes (handoffs, next-chat prompts, draft gold sets, old UI roadmaps) were removed
from this release; the reports and evidence above are the retained analyses.

---

## Tests

```powershell
# Backend (includes Phase 2 node-aware tests; 631 tests at the time of Phase 0-2)
cd KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe -m pytest -q
# If backend/.env has NODE_AWARE_RETRIEVAL=1 for the live Phase 2 runtime, force the
# default-off baseline for tests while keeping the runtime config intact:
# $env:NODE_AWARE_RETRIEVAL="0"; .\.venv\Scripts\python.exe -m pytest -q

# Phase 0-2 evaluation/report harness tests (run from repository root)
python -m pytest testing\tests -q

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
