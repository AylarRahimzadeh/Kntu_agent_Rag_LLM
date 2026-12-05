# PROJECT_SPECIFICATION.md — Vision, Requirements, Use Cases, Rules

> Reconstructed from the two READMEs, the roadmap, and the **code**. Where the documentation asserts
> something the code does not support, that is flagged. Nothing here is a new requirement — this describes
> what the project *claims to be* and what it *is*.

**Audit date:** 2026-10-15

---

## 1. Vision

A **Bachelor's thesis project** at K. N. Toosi University of Technology (KNTU), Department of Electrical
and Computer Engineering, comprising two codebases:

1. **Agentic-RAG-Edu** — the *research engine*: a Persian-language, hierarchy-aware retrieval pipeline
   (custom "adaptive hierarchical" chunker, hybrid BM25+dense retrieval, cross-encoder reranking) with a
   full evaluation harness, whose central research question is whether a lexicon/hierarchy-structure-driven
   chunker plus a tuned fusion strategy outperforms naive chunking baselines on Persian university
   regulations.
2. **KNTU-Agentic-RAG-Chatbot** — the *product layer*: a student-facing chat UI and an admin console that
   wraps the engine, and additionally contains the thesis's *conversational* contribution — the
   **"evidence-first" pipeline** (`backend/agentic_v2/`) that inverts the usual "classify-then-retrieve"
   order.

**Stated positioning:** explicitly a **research prototype for 1–5 concurrent users**, hosted on Kaggle
free-GPU notebooks tunnelled via ngrok, with rotating URLs and session limits — *not* a production service
(`README.md:7`).

**Core terminology decision (D5):** the conversational layer is **not** an "autonomous agent". It is
described as *"an evidence-first conversational RAG pipeline with a single LLM policy-routing step"* — it
gathers evidence first, then chooses once among answering / clarifying / declining / redirecting; it does
**not** plan, loop, or select tools at run time (`docs/decisions/D5_agentic.md`).

---

## 2. Intended users and use cases

| User | Goal | Entry point |
|---|---|---|
| **Student** | Ask natural-language questions about KNTU regulations (graduation units, conditional status, leave of absence, course deletion, transfer) and get grounded, cited answers | `/chat`, `/dashboard`, `/profile` |
| **Education officer (faculty admin)** | Manage student accounts, moderate the document base, run the regulation-ingestion wizard | `/admin/*`, `/officer/ingest` |
| **System supervisor (super admin)** | Configure the RAG engine (chunking, models, weights), toggle the agentic pipeline, view analytics | `/admin/settings` |
| **Thesis author / evaluator** | Run the evaluation harnesses, inspect per-question results, verify claims | the engine's `evaluation/` + `agentic_v2/eval_*.py` |

**Primary use case (student chat):** a student asks a Persian question → the system retrieves relevant
regulation clauses → generates a grounded answer with `[i]` citations pointing at source cards → the student
can give 👍/👎 feedback and see the conversation history.

**Primary use case (officer ingestion):** an education officer uploads a regulation PDF → the system converts
it to Markdown (deterministic `pypdf` + regex, not OCR/LLM) → the officer **reviews the parsed structure tree
and edits the Markdown if needed** → approves → the document is indexed into the engine and becomes
answerable. This "semi-automated, human-in-the-loop" nature is deliberate and documented
(`docs/audit/corpus_provenance.md`), and rescopes any "fully autonomous end-to-end" claim.

---

## 3. Functional requirements (as evidenced by code)

### 3.1 Chat (verified implemented)
- Streaming answers over SSE (`POST /api/chat/stream`) with `meta → token* → done` frames.
- Session CRUD, rename, soft-delete; per-message 👍/👎 feedback; suggested questions.
- Citation rendering: only sources the answer actually cites are shown as cards; in-text markers are
  renumbered to match (`policy_prompt.renumber_citations`).
- Two answering modes: single-pass `rag` and `multi` (returns an `agent_steps` trace for the UI).
- **Mock-mode honesty:** turns served by the fallback are flagged `mock: True` and visibly badged.

### 3.2 Documents (verified implemented)
- Upload `.md/.pdf/.txt/.docx`; only `.md` is indexed into the engine (others stored but not indexed —
  `document_service._read_markdown:33-45`).
- Delete (local + remote, with the rule that remote chunks are removed *before* the local row so the index
  is never left inconsistent), bulk delete, reprocess, "rebuild all", reindex-status banner.

### 3.3 Ingestion wizard (verified implemented)
- Steps: upload PDF → convert → structure review (editable) → approve/publish (atomic indexing).
- `IngestionJob` status flow `CREATED → CONVERTED → REVIEWING → APPROVED → INDEXING → INDEXED` (+ FAILED,
  REJECTED, CANCELLED). Stores `original.pdf`, `raw.md`, `approved.md` with a SHA-256.
- Structure preview detects level jumps, empty nodes, oversized nodes, and counts articles/notes (`تبصره`).

### 3.4 Admin (verified implemented)
- Analytics dashboard, RAG settings (chunking/model/weight knobs), model registry pickers,
  system-event (degradation) log, user management with a `super`/`faculty` tier, instant agentic-mode
  toggle for a live defense A/B demonstration, and FAQ / Frequent Prompts management (full CRUD, active/inactive toggle, category management, reordering).

### 3.5 Engine capabilities (verified implemented)
- 6 chunking strategies (adaptive, fixed, recursive, header, hierarchical, semantic-stub).
- Hybrid retrieval with weighted RRF; cross-encoder reranking with a batched `/rerank` endpoint.
- ChromaDB persistence with per-embedding-model collections; BM25 side-index.
- Local/HF/vLLM/API generators; evaluation harness with statistics (bootstrap CIs, Wilcoxon, McNemar,
  Holm), sweeps, and a per-question results schema.

---

## 4. Business rules and invariants (from code)

| # | Rule | Source |
|---|---|---|
| BR-1 | Switching the **embedding model** requires a full re-index (different vector space); switching the **reranker** is a hot swap | `settings_service.py:170-186` |
| BR-2 | Each embedding model has its own Chroma collection (`persian_rag__<slug>`) | `settings_service.collection_for:179` |
| BR-3 | A document's remote chunks must be deleted *before* its local row; if the engine is unreachable, keep the row and fail loudly (503) | `document_service.delete_document:139-163` |
| BR-4 | The web app's document table — **not** the engine's seed corpus — is the source of truth for "rebuild all" | `document_service.reindex_all:246-281` |
| BR-5 | When the engine restarts, its in-memory settings reset; the backend detects the new `boot_id` and re-pushes the admin's settings | `settings_service.note_engine_boot:69`, `rag_service._search_real:288` |
| BR-6 | Admin settings changes to embedding/chunking set a "reindex pending" flag (cleared only when all docs re-index cleanly) | `routers/admin.py:42-50`, `document_service.reindex_all:279` |
| BR-7 | Only `admin_level == "super"` may edit settings/models or create/mutate other admins | `routers/admin.py:60-79,180-184` |
| BR-8 | Students and faculty admins may self-edit only their display **name**; academic fields are admin-owned | `routers/auth.py:41-65` |
| BR-9 | Every degradation (fallback) must be recorded as a system event | `services/system_events.py`, used throughout `pipeline.py` |
| BR-10 | Evaluation must abort if the real engine/generator is not reachable (Rule R8) | `agentic_v2/guard.py` |
| BR-11 | Values are stored in JSON with `ensure_ascii=False` (Persian preserved literally) | `settings_service._persist:121`, `users_service._save_disk:38` |

---

## 5. Workflows

### 5.1 Student question → answer (live)
Browser → `POST /api/chat/stream` → `rag_service.answer_events` → (if agentic) `agentic_v2.pipeline`:
condense → dual `/search` → dedupe → `/rerank` → anchored fusion → one policy call → cited-only filter →
`done` frame with renumbered answer and cited sources. Falls back to mock/offline-notice on failure.

### 5.2 Officer PDF → indexed regulation
`POST /ingestion/jobs` (upload) → conversion to `raw.md` → `GET .../preview` (tree) →
`PUT .../markdown` (optional edits) → `POST .../approve` → creates a `Document` row + indexes into the
engine → `INDEXED`.

### 5.3 Admin engine configuration
`PUT /admin/settings` → saved locally → pushed to the engine → engine rebuilds (embedding change ⇒ full
re-index; chunking change ⇒ chunker rebuild) → `requires_reindex` → admin runs "rebuild all".

### 5.4 Evaluation (thesis)
Notebook-driven: index a corpus → run `BenchmarkRunner`/`sweep`/`model_sweep`/`generation_sweep` →
per-question JSONL → `python -m evaluation.stats compare` → CIs/p-values/effect sizes.

---

## 6. Non-functional requirements and constraints

- **Prototype scale:** 1–5 users; ngrok free tier; Kaggle T4; session limits up to ~12 h.
- **Persian-first:** UTF-8 throughout; `ensure_ascii=False`; a project normaliser (`hazm`) is the single
  text-normalisation path (roadmap Rule R14).
- **Degradation must be honest:** never present a fallback as a real answer (BR-9, `mock` flag).
- **Reproducibility is a stated requirement** (roadmap R6) — but see `ROADMAP_AUDIT.md`: the freeze it
  depends on is not present.

---

## 7. Assumptions (stated or implied by the project)

1. Retrieval and generation run on **separately tunnelled** hosts; both must be up for a fully real turn.
2. The regulation corpus is **small and curated** (9 seed documents per `corpus_provenance.md`), Persian,
   single-domain.
3. A demo can tolerate a mock responder when infrastructure is down (the app is "always demoable").
4. Evaluation numbers were produced on the same corpus/prompt/model they describe.

---

## 8. Unknowns and contested requirements

| # | Unknown | Why it matters |
|---|---|---|
| U-1 | Which `agentic_v2_enabled` default is intended — code says **ON**, README says **off** | Changes what the live app actually does by default (**R-2**) |
| U-2 | Which retrieval weights are canonical — `settings.yaml` 0.6/0.4 vs "locked" 0.5/0.5 | Affects reproducibility of reported results (**R-6**) |
| U-3 | Whether the thesis needs real authentication or only documented demo accounts | Determines whether R-1 is a limitation or a blocker |
| U-4 | Whether a frozen held-out **test** set exists (roadmap R4) | Without it, all reported numbers are dev-set and optimistically biased |
| U-5 | The intended backend port (8000 per README, 8888 per proxy) | Setup correctness (**R-3**) — resolved in release: both 8000 |
| U-6 | Scope of the graph interfaces (`BaseGraphStore` etc.) — planned or abandoned? | Architecture narrative accuracy |

---

## 9. Explicit non-goals (evidenced)

- **No production hardening**: no real auth, no rate limiting, no TLS termination, no containerisation.
- **No OCR**: PDF conversion is deterministic text extraction, not scanning/OCR.
- **No autonomous agent**: D5 explicitly rejects the "agentic" label in the autonomous sense.
- **Hash-based caching is an explicit non-goal** in the roadmap's Phase 10 (per the prior roadmap).
- **Graph-RAG**: the interfaces exist but have no implementation — effectively out of scope (R-13).

---

*Specification reconstructed from code + docs. Contested items are listed in §8 and expanded in
`OPEN_QUESTIONS.md`. No application files were modified.*