# KNTU RAG Chatbot — Web Application

> **Bachelor's Thesis — Companion Web Application**
> K. N. Toosi University of Technology (KNTU), Department of Electrical and Computer Engineering
> Student-facing chat UI and admin console for the Agentic RAG engine below.

> **Deployment Notice (Roadmap Phase 7):** This application is a **research prototype** connected to Kaggle free GPU notebooks via ngrok tunnels. It is designed for demonstration and evaluation by 1–5 concurrent users. Operational limits include session timeouts (up to 12 hours) and rotating tunnel URLs upon server restarts; it is not intended as a production-grade 24/7 service.

This is the **product layer** of the thesis: a FastAPI backend and a React frontend that give students
and education staff a real chat interface over the university's Persian regulations and bylaws. It does
not implement retrieval or generation itself — it is a thin client that talks to the RAG engine and to a
GPU-hosted generation server over HTTP, and degrades gracefully to a mock responder when neither is
reachable, so the UI is always demoable on its own.

**Related components in this repository:**
- [`../Agentic-RAG-Edu-main`](../Agentic-RAG-Edu-main) - the retrieval engine (hierarchical chunking,
  hybrid retrieval, cross-encoder reranking, evaluation harness) that this application consumes via its
  `/search` and `/rerank` HTTP endpoints.
- `persian-rag-debugger` was a development-only visual inspector; it is not required to build, run, or
  evaluate this application and is not part of this release.

---

## Screenshots

| Architecture | Chat (streaming, citations) |
|---|---|
| ![architecture](docs/screenshots/webapp_architecture.jpg) | ![chat](docs/screenshots/webapp_chat_streaming1.png) |

| Source cards | Admin — RAG settings | Admin — document management |
|---|---|---|
| ![sources](docs/screenshots/webapp_chat_sources.png) | ![settings](docs/screenshots/webapp_settings_page1.png) | ![documents](docs/screenshots/webapp_documents_page.png) |

---

## Architecture

```
┌────────────────────┐        HTTPS /search, /rerank        ┌──────────────────────┐
│   React frontend    │ ───────────────────────────────────▶ │   RAG engine          │
│  (Vite + Tailwind)  │                                      │  (Agentic-RAG-Edu,     │
└─────────┬───────────┘                                      │   hosted separately)   │
          │ REST (/api)                                      └──────────────────────┘
          ▼
┌──────────────────────┐        OpenAI-compatible API        ┌──────────────────────┐
│  FastAPI backend      │ ───────────────────────────────────▶ │   Generation server    │
│  (this repo)          │                                      │   (Kaggle GPU,          │
│  - auth / chat /       │                                      │    Gemma-4-E4B via      │
│    documents / admin   │                                      │    llama-cpp-python,    │
│  - rag_remote.py       │                                      │    tunnelled via ngrok) │
│    (thin HTTP client)  │        no remote / unreachable       └──────────────────────┘
└──────────────────────┘ ─────────────────────────────────▶  built-in mock responder
                                 (keeps the demo runnable standalone)
```

The backend never loads a model itself: retrieval + reranking run on the RAG engine (GPU host), and
generation runs on a Kaggle-hosted `llama-cpp-python` server exposing an OpenAI-compatible API (see
[Running the Kaggle-hosted servers](#running-the-kaggle-hosted-servers) below). If either is unreachable,
`rag_service.py` degrades in place — offline notice with real sources if only generation is down, or a
keyword-based mock answer if the engine itself isn't configured. This means the frontend never has to
know which mode is active.

---

## Evidence-First Conversational Layer with Policy Routing (agentic_v2)

> **Terminology Note (Decision D5):** The conversational layer is an evidence-first RAG pipeline with a single LLM policy-routing step: it gathers evidence first, then chooses once among answering, clarifying, declining, and redirecting. It does not plan, loop, or select tools at run time. The directory name `backend/agentic_v2/` is retained for backwards compatibility.

This is where the project's conversational logic actually lives — entirely in `backend/agentic_v2/`
in this repo. The [RAG engine](https://github.com/Aidin-Sahneh/Agentic-RAG-Edu) contributes exactly one
supporting primitive to it (a generic batch cross-encoder scoring endpoint, `POST /rerank`); everything
else described below — orchestration, the fusion algorithm, the policy prompt, and the evaluation
harness — is implemented here.

### Why v2 exists: v1 ("Classify-First") failed

The first agentic attempt routed every message through a 3-layer classifier *before* retrieving anything,
then gated retrieval results behind a second LLM-judged sufficiency check (CRAG). Live testing surfaced 5
concrete failure patterns: heuristic-swallowed topics, missed mid-conversation greetings, over-strict false
abstention, and answer hallucination on follow-up questions. All five traced back to one root cause:
**deciding before gathering evidence**, using a 4B classifier/judge that the engine's own generation
benchmark had already shown was weak at exactly that kind of judgment call. v1 was fully reverted — zero
remaining code references, verified by a clean rebuild and route-count parity check.

### v2: gather evidence first, decide once

`backend/agentic_v2/pipeline.py::collect_evidence()` inverts the order:

1. **Condensation** (only if conversation history exists) — rewrite the message into a standalone query,
   temperature locked at 0.0, with hard rules against changing the actual information need.
2. **Dual retrieval** — the engine's existing `/search` endpoint is called **twice in parallel**
   (`asyncio.gather`): once with the raw message, once with the condensed query.
3. **Evidence fusion** (`backend/agentic_v2/fusion.py`) — both result sets are deduplicated, then a single
   batched call to the engine's `POST /rerank` scores every candidate chunk against both queries. The two
   score sets are combined with the **Anchored Cross-Reranking** formula:

   $$S(c) = \alpha \cdot \sigma_{\text{raw}}(c) + (1-\alpha) \cdot \sigma_{\text{condensed}}(c), \quad \alpha = 0.6$$

   anchored on the raw query as the ground truth of user intent, with a small tie window (`ε=0.02`)
   favoring chunks found by both searches. This produces *emergent* adaptivity with no explicit branching:
   purely-referential follow-ups ("what else?") make $\sigma_{\text{raw}}$ flatten across all chunks, so
   $\sigma_{\text{condensed}}$ naturally becomes the deciding signal — purely a consequence of the formula,
   not an if/else rule. A rank-based CW-RRF fallback (`κ=60`, weights 0.6/0.4) is used if `/rerank` is
   unreachable.
4. **Policy Prompt** (`backend/agentic_v2/policy_prompt.py`) — a single generation call over the fused
   evidence, with 5 ordered rules the model applies in one pass: greet/thank → answer with `[i]` citations
   → partially answer + clarify → honestly decline (no guessing, no adjacent-topic substitution) → redirect
   off-topic. This reuses the same generation call already proven strong in the engine's own benchmark —
   the model's job shrinks to synthesis over evidence it's *given*, not judgment calls made *before* seeing
   evidence.

### Evaluation

Dedicated harnesses (`agentic_v2/eval_noregression.py`, `eval_multiturn.py`, `run_scenarios.py`) read real
evaluation JSON — no hardcoded results:

| Suite | Result |
|---|---|
| Single-turn no-regression (62 questions, same gold set as the engine's own benchmark) | Recall@4 = 0.968, zero false abstention |
| Multi-turn (new 36-dialogue dataset: coreference, topic-pivot, cumulative, comparative) | Recall@4 = 0.9355 |
| Behavioral suite (70 scenarios, two-layer deterministic + LLM-judge scoring) | **63/70 (90%)** |

The behavioral suite's final number came from a full **dual-run manual audit**, not a single pass: of 21
initial failures, 14 were fixed purely by correcting a bug in the evaluation method itself (never real model
failures — including a citation-index bug that silently dropped hallucinated out-of-range citations from the
check), 7 were genuine model failures (one boundary-confusion pattern, human-confirmed:
near-domain-but-uncovered topics like student loans or library hours sometimes get a generic non-answer
instead of an explicit "I don't know"), and **zero were regressions** — direct evidence the fixes were
additive, not a trade-off. This audit methodology is itself a finding: hybrid deterministic + LLM-judge
evaluation is a major improvement over keyword matching, but still isn't a substitute for human review.

### Reversibility

All v2 code is isolated in `backend/agentic_v2/`, gated by a feature flag (`agentic_v2_enabled`, default
off, toggleable live from the admin settings page). Deleting the folder is a full revert to the linear
(pre-agentic) system with zero other code changes required.

---

## Tech stack

| Layer | Stack |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS, React Router, Axios, Heroicons |
| Backend | FastAPI, SQLAlchemy + SQLite, Pydantic v2, httpx |
| Generation | Kaggle-hosted `llama-cpp-python` server (OpenAI-compatible), tunnelled via ngrok — benchmark winner: Gemma-4-E4B, thinking off |
| Retrieval | Remote call to [Agentic-RAG-Edu](https://github.com/Aidin-Sahneh/Agentic-RAG-Edu)'s serving API |
| Eval-only | OpenAI (`gpt-4o-mini`) as an LLM judge for the agentic acceptance suite — never in the live chat path |

---

## Project structure

```text
.
├── backend/
│   ├── main.py                 # Entry point, router registration, startup remote-engine health check
│   ├── config.py               # Demo users, suggested questions, default RAG settings, env-driven URLs/keys
│   ├── models.py / schemas.py  # SQLAlchemy models + Pydantic schemas
│   ├── routers/                # Sub-routers: auth · chat · documents · ingestion · admin (incl. FAQs/prompts management)
│   ├── services/               # Core services: auth · rag_service (mock/remote) · rag_remote · generation_service · etc.
│   └── agentic_v2/             # Evidence-first pipeline: condensation, dual retrieval, fusion, policy prompt — see below
│
├── frontend/
│   └── src/
│       ├── context/            # Global states: Auth · Chat (streaming) · Theme (dark mode) · Toast
│       ├── components/         # UI parts: ui (base components) · layout · chat · admin
│       └── pages/              # Views & routing: student/ · admin/
│
├── notebooks/                  # Kaggle notebooks used to host the remote RAG/generation servers
└── docs/
    └── screenshots/            # System screenshots and images used in this README

```

---

## Getting started

### 1) Backend (port 8000)

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env   # fill in only what you need — every value is optional, see below
python -m uvicorn main:app --reload --port 8000
```

`backend/.env` is loaded automatically on startup (via `python-dotenv`) — no need to export anything
manually. Interactive API docs: `http://localhost:8000/docs`

### 2) Frontend (port 5173)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` requests to the backend).

### Environment variables

None of these have a committed default value — see `backend/.env.example`. With everything unset, the
app still runs fully standalone on the built-in mock responder.

| Variable | Purpose |
|---|---|
| `RAG_REMOTE_URL`, `RAG_REMOTE_API_KEY`, `RAG_REMOTE_TIMEOUT` | Points the backend at a running RAG engine instance (an ngrok tunnel printed by `notebooks/run-backend-rag-system.ipynb`) |
| `LMSTUDIO_BASE_URL`, `LMSTUDIO_MODEL`, `LMSTUDIO_TIMEOUT`, `LMSTUDIO_API_KEY` | Kaggle-hosted generation server (an ngrok tunnel printed by `notebooks/agentic-rag-generation-server.ipynb`; variable names kept from an earlier local-LM-Studio setup) |
| `OPENAI_API_KEY`, `OPENAI_JUDGE_MODEL`, `OPENAI_BASE_URL`, `OPENAI_JUDGE_TIMEOUT` | Used **only** by `agentic_v2/run_scenarios.py`'s LLM-as-judge evaluation — never touched by the live chat path |

---

## Running the Kaggle-hosted servers

Retrieval and generation both run on Kaggle GPU notebooks (see `notebooks/`), each tunnelled to the
internet with [ngrok](https://ngrok.com/) so this laptop-side backend can reach them.

1. **Kaggle Secrets** (Add-ons → Secrets, in each notebook's Kaggle editor) — create:
   - `NGROK_AUTH_TOKEN_RAG_Backend` / `NGROK_AUTH_TOKEN_GEN` — your ngrok authtoken (can be the same
     token under two names, or two separate ngrok accounts to run both tunnels simultaneously on the
     free tier).
   - `RAG_API_KEY` — a bearer token of your choice; must match `RAG_REMOTE_API_KEY` in `backend/.env`.
   - `KNTU_GEN_API_KEY` — a bearer token of your choice; must match `LMSTUDIO_API_KEY` in `backend/.env`.
   - `GITHUB_TOKEN` — a GitHub PAT with read access to the (private) `Agentic-RAG-Edu` repo, used by
     `run-backend-rag-system.ipynb` to clone the engine at runtime.
2. Run `notebooks/run-backend-rag-system.ipynb` on Kaggle → copy the printed `PUBLIC URL` into
   `RAG_REMOTE_URL` in `backend/.env`.
3. Run `notebooks/agentic-rag-generation-server.ipynb` on Kaggle → copy the printed `PUBLIC URL` into
   `LMSTUDIO_BASE_URL` (append `/v1`) in `backend/.env`.
4. Restart the backend (`uvicorn`) so it picks up the new `.env` values.

Both URLs rotate on every notebook restart (free ngrok tier) — step 4 needs repeating each session. If
you skip this entirely, the backend just falls back to the built-in mock responder.

---

## Demo accounts

| Role | Username | Password |
|---|---|---|
| Student | `student` | `student123` |
| Education officer | `admin` | `admin123` |
| System supervisor | `supervisor` | `super123` |

These are local, hardcoded demo accounts seeded by `config.py` for evaluating the app — not real
credentials. The login page also has one-click "quick login" buttons.

---

## Features

**Student:** streaming chat with Markdown rendering, suggested questions, support for both **single-pass RAG / agentic multi-step modes** (toggled globally via the admin console with live agent-step trace), source cards with similarity score and hierarchical document path, copy/regenerate/feedback, conversation history (rename/delete/date grouping), profile and display settings.

**Education officer / admin:** statistics dashboard, document upload and management (search/filter/
re-index/preview), a **RAG settings page** (chunking strategy, Top-K, reranker, retrieval weights,
temperature) that mirrors the engine's `config/settings.yaml`, and user management.

**Global:** dark mode, responsive layout (mobile/desktop), toasts, loading skeletons.

### User guides and site self-help

Role-specific Persian guides live under [`docs/guides/`](docs/guides/):

- [`student.md`](docs/guides/student.md) — student dashboard, chat, profile, memory and saved answers
- [`education-officer.md`](docs/guides/education-officer.md) — testing chat, document upload/approval, FAQs, announcements, calendar, users and audit log
- [`supervisor.md`](docs/guides/supervisor.md) — everything above plus technical RAG settings, dataset metadata editing and full user management

The chat pipeline also answers questions about the product itself (e.g. «راهنمای سایت»، «چطور سند آپلود کنم؟»، «تنظیمات فنی سامانه چیست؟») with role-aware deterministic answers from `backend/services/site_guide_service.py`, without consuming RAG retrieval or LLM calls.

---

## Dataset

The frozen KNTU corpus is included in this repository so the app runs end-to-end without a network
download:

- `../dataset-audit/manifest.csv` - 183 document records (one duplicate flagged);
- `../dataset-audit/knowledge/` - `articles.jsonl` (123 articles / 197 notes), `outline.jsonl`,
  `chunks.jsonl` (1,861 chunks), cross-references, and gold questions;
- `../final_database/` - 183 source PDFs;
- `../final_database_md/` - the corresponding Markdown and extracted assets.

The dataset is read-only at runtime. See the repository root `README.md` and `dataset-audit/README.md`
for layout, provenance, and verification commands.

---

## Academic context

Built as the web-application component of a Bachelor's thesis on Agentic Retrieval-Augmented Generation
for structured Persian educational documents, K. N. Toosi University of Technology. See the
[`../Agentic-RAG-Edu-main`](../Agentic-RAG-Edu-main) engine for the retrieval architecture, evaluation
methodology, and experimental results this application is built on.

## License

[MIT](LICENSE)
