# ARCHITECTURE.md — Actual Architecture and Data Flows

> Everything here was **read from code** during this audit. Where the documentation and the code disagree,
> the code is described and the disagreement is noted. Paths are relative to each repo root.

**Audit date:** 2026-10-15

---

## 1. System context

The project is **three runtimes in two repositories**, connected over HTTP. The laptop backend never loads
a model; the heavy work runs on two separately tunnelled Kaggle GPU notebooks.

```mermaid
flowchart LR
    subgraph Client
        B["Browser<br/>React 18 + Vite (5173)"]
    end
    subgraph Laptop["Laptop (this backend)"]
        API["FastAPI backend (8000)<br/>auth · chat · documents · ingestion · admin<br/>+ agentic_v2 pipeline"]
        DB[("SQLite<br/>kntu_rag.db")]
    end
    subgraph Kaggle["Kaggle GPU (two ngrok tunnels)"]
        ENG["Retrieval engine<br/>FastAPI serving/app.py"]
        GEN["Generation server<br/>llama-cpp + Gemma-4-E4B"]
    end
    B -- "REST /api (SSE for chat)" --> API
    API --> DB
    API -- "/search, /rerank, /health, /settings,<br/>/models, /documents, /index" --> ENG
    API -- "OpenAI-compatible /chat/completions" --> GEN
    API -. "on any remote failure:<br/>keyword mock / offline notice" .-> API
```

Key architectural facts:
- **The engine owns retrieval** (embedding + hybrid + rerank); the backend owns **orchestration, policy
  prompting, and the product layer**.
- **Generation is a separate service** from retrieval — two tunnels. The backend stitches them
  (`services/rag_service.py`, `services/generation_service.py`).
- **Graceful degradation is a first-class feature**, not a bug: every remote failure falls back and is
  recorded (`services/system_events.py`).

---

## 2. The two repositories

| Repo | Layer | Language | Source size |
|---|---|---|---|
| `KNTU-Agentic-RAG-Chatbot-main/` | Product + conversational layer | Python (FastAPI) + JS (React) | backend 31 `.py`; frontend ~92 files |
| `Agentic-RAG-Edu-main/` | Retrieval/research engine + evaluation | Python | ~80 `.py`, ≈20,257 LOC incl. tests |

Neither is a Git working copy (no `.git/`).

---

## 3. Web-app backend — module map

```mermaid
flowchart TD
    MAIN["main.py<br/>FastAPI app + lifespan"] --> ROUTERS
    subgraph ROUTERS["routers/"]
        A["auth.py"]
        C["chat.py<br/>/query + /stream (SSE)"]
        D["documents.py"]
        I["ingestion.py"]
        AD["admin.py"]
    end
    ROUTERS --> SERVICES
    subgraph SERVICES["services/"]
        AS["auth_service"]
        US["users_service<br/>(JSON store)"]
        RS["rag_service<br/>(the chat seam)"]
        RR["rag_remote<br/>(engine HTTP client)"]
        GS["generation_service<br/>(LM Studio client)"]
        SS["settings_service"]
        DS["document_service"]
        IS["ingestion_service"]
        PC["pdf_converter"]
        AN["analytics_service"]
        SE["system_events"]
    end
    RS --> AV2
    subgraph AV2["agentic_v2/ (the evidence-first pipeline)"]
        PL["pipeline.py<br/>collect_evidence + answer_events"]
        FU["fusion.py<br/>anchored_select / rrf_select"]
        PP["policy_prompt.py<br/>prompt + citation postprocess"]
        GD["guard.py<br/>R8 real-stack check"]
    end
    RS --> RR
    RS --> GS
    SERVICES --> MODELS["models.py (4 SQLAlchemy tables)"]
    MODELS --> DB[("SQLite")]
```

**Layer rules observed in code:** routers do HTTP/validation only; services hold logic; `rag_remote` is the
*single* seam to the engine (URL building, auth headers, timeouts, retries, error normalisation live only
there — `services/rag_remote.py:1-42`); `agentic_v2` is self-contained and deletable for rollback.

---

## 4. The conversational pipeline (the thesis core)

Two interchangeable pipelines live behind one event contract
(`("meta", …) → ("token", …)* → ("final", …)`), selected by the `agentic_v2_enabled` / `AGENTIC_V2` flag.

```mermaid
flowchart TD
    Q["User question"] --> FLAG{"agentic_v2<br/>enabled?"}
    FLAG -- yes --> MEM["1. load short-term memory<br/>last 6 messages (pipeline.py:68)"]
    MEM --> COND{"history<br/>exists?"}
    COND -- yes --> CONDR["2. condensation<br/>temp 0, max 128 tok (pipeline.py:181)"]
    COND -- no --> SINGLE
    CONDR --> DUAL["3. DUAL retrieval (asyncio.gather)<br/>raw ARM + condensed ARM (pipeline.py:262)"]
    DUAL --> DED["4. dedupe + provenance<br/>fusion.dedupe (fusion.py:54)"]
    DED --> RR{"5. /rerank reachable?"}
    RR -- yes --> ANC["anchored_select<br/>S = α·σ_raw + (1−α)·σ_cond, α=0.6<br/>(fusion.py:109)"]
    RR -- no --> CW["rrf_select<br/>CW-RRF κ=60, 0.6/0.4<br/>(fusion.py:154)"]
    ANC --> POL
    CW --> POL
    SINGLE["single-arm:<br/>engine rerank cut + floor + cap<br/>(pipeline.py:239)"] --> POL
    POL["6. ONE policy call (streamed)<br/>5 ordered rules (policy_prompt.py:56)"] --> CITE["7. cited-only filter<br/>+ citation renumbering<br/>(pipeline.py:400)"]
    CITE --> OUT["final: answer + cited sources"]
    FLAG -- no --> STABLE["Stable linear pipeline<br/>remote /search + LM Studio<br/>(rag_service.py:388)"]
    STABLE --> OUT2["final: answer + all sources"]
```

**Fusion math as implemented** (`agentic_v2/fusion.py`):
- Anchored Cross-Reranking: `S(c) = 0.6·σ_raw(c) + 0.4·σ_condensed(c)` (`fusion.py:131`), with a consensus
  tie-break inside an `ε = 0.02` window (`fusion.py:40,136-144`).
- CW-RRF fallback: `S'(c) = Σ w/(κ + rank)`, `κ=60`, `w_raw=0.6`, `w_cond=0.4` (`fusion.py:154-185`).
- `TAU` remains a named constant but is intentionally inert (`fusion.py:34`).

**Citation integrity is a real subsystem** (`policy_prompt.py:222-317`): separate functions for
production (`cited_indices`) vs eval (`hallucinated_indices`), Persian/Arabic/ASCII digits, and
`renumber_citations` to keep in-text markers aligned with the filtered source cards.

---

## 5. Engine — module map and pipeline

```mermaid
flowchart LR
    subgraph ING["Ingestion"]
        MP["markdown_parser.py"]
        HE["hierarchy_extractor.py"]
        NORM["persian_normalizer.py (hazm)"]
        IP["ingestion_pipeline.py (Facade)"]
    end
    subgraph CH["Chunking — 6 strategies"]
        AD["adaptive_hierarchical_chunker.py<br/>(971 L, 3 Laws)"]
        FX["fixed_size"]
        RC["recursive"]
        HD["header"]
        HI["hierarchical"]
        SEM["semantic (STUB)"]
    end
    IP --> AD
    AD --> EMB
    subgraph EMB["Embedding"]
        PB["parsbert_embedder"]
        ST["sentence_transformer_embedder"]
        OA["openai_embedder (STUB)"]
    end
    EMB --> VS
    subgraph VS["Vector store"]
        CHDB["chroma_store (real)"]
        FA["faiss_store (STUB)"]
    end
    VS --> RET
    subgraph RET["Retrieval"]
        HR["hybrid_retriever<br/>BM25 + dense, weighted RRF"]
        CER["cross_encoder_reranker<br/>+ score_texts() for /rerank"]
    end
    RET --> GEN
    subgraph GEN["Generation"]
        APG["api_generator"]
        LHF["local_hf_generator"]
        VL["vllm_generator"]
        RP["rag_prompt (CitationPromptBuilder)"]
    end
    ORCH["pipeline/rag_orchestrator.py<br/>RAGOrchestrator (7 injected deps)"] -.coordinates.-> ING
    ORCH -.-> CH
    ORCH -.-> RET
    ORCH -.-> GEN
```

- **`RAGOrchestrator`** (`pipeline/rag_orchestrator.py:40`) is a DI coordinator instantiated from
  `config/settings.yaml`, with `index_text`, `search`, `search_stages`, and `ask` as its public surface.
- **`AdaptiveHierarchicalChunker`** is the research centrepiece: the only *bottom-up* chunker
  (post-order DFS + left-to-right bin-packing) parameterised by three "laws" (absorption-depth limit,
  balanced split, context anchoring) plus four ablation subclasses.
- **Stubs/dead contracts** (see R-13): `SemanticChunker`, `OpenAIEmbedder`, `FAISSStore` raise
  `NotImplementedError`; `BaseGraphStore`/`BaseGraphBuilder`/`BaseDocumentLoader` have no implementation.

---

## 6. HTTP contract between the parts

**Engine exposes** (verified in `serving/app.py`):

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness + `indexed_chunks` + `boot_id` (unauthenticated) |
| POST | `/search` | ranked sources |
| POST | `/rerank` | batched cross-encoder scores (the primitive `agentic_v2` depends on) |
| GET/PUT | `/settings` | read / apply engine settings |
| POST | `/settings/reset` | factory defaults |
| GET | `/models` | model registry for admin pickers |
| POST | `/index` | drop + rebuild active collection |
| POST | `/documents` | index one document |
| DELETE | `/documents/{doc_id}` | remove one document |

**Backend exposes** `/api/*`: `auth`, `chat` (`/query`, **`/stream` SSE**), `documents`, `ingestion`,
`admin`. Full table in `IMPLEMENTATION_STATUS.md` §B4.

**Key cross-cutting contract:** `boot_id` is a field on `/health`, `/search`, `/rerank` — *not* a route.
The backend uses it to detect an engine restart and re-push admin settings
(`services/settings_service.py:69-76`, `services/rag_service.py:288-293`).

---

## 7. Data model

```mermaid
erDiagram
    CHAT_SESSIONS ||--o{ CHAT_MESSAGES : contains
    CHAT_SESSIONS {
        int id PK
        string username
        string title
        bool is_deleted "soft delete"
    }
    CHAT_MESSAGES {
        int id PK
        int session_id FK
        string role "user|assistant"
        text content
        json sources
        string agent_mode "rag|multi"
        string feedback "up|down|NULL"
        bool mock "Phase 7.4 fallback marker"
    }
    DOCUMENTS {
        int id PK
        string filename "uuid stored name"
        string original_name
        string file_type "markdown|pdf"
        string status
        string remote_doc_id "engine content hash, nullable"
    }
    INGESTION_JOBS {
        int id PK
        string status "CREATED..INDEXED"
        int current_step
        string md_sha256
        string doc_id
    }
    FREQUENT_PROMPTS {
        int id PK
        string prompt_text
        string category
        int display_order
        bool is_active
        datetime created_at
        datetime updated_at
    }
```

Plus three **JSON files** (not tables): `rag_settings.json`, `users_state.json`, `index_state.json`
(all currently absent → defaults/seed used). Schema changes are applied by `ensure_schema()`, an additive
`ALTER TABLE ADD COLUMN` migrator with scalar backfill (`database.py:26-63`).

---

## 8. Authentication & authorization (actual)

- **Authentication = the `X-Demo-User` header.** No token is verified. `POST /auth/login` returns a fixed
  string `"demo-token"` (`routers/auth.py:22`). See **R-1**.
- **Authorization is a two-tier admin model** (`super` vs `faculty`), enforced correctly in code:
  settings/models/super-user operations require `admin_level == "super"` (`routers/admin.py:60-66`), and
  faculty admins cannot mutate other admin accounts (`admin.py:69-79`).
- The frontend attaches the header from `localStorage.kntu_user.username` via an axios interceptor and
  inline on the SSE fetch (`frontend/src/config/api.js:9-20`, `chatService.js:41-46`).

---

## 9. Error handling & resilience

Three distinct degradation levels, all intentional and all recorded:

1. **Engine unreachable** → keyword mock answer (flagged `mock: True`) + `engine_unreachable_mock` event.
2. **Generation unreachable, retrieval OK** → offline notice listing the **real** retrieved sources
   (`rag_service._offline_generation_answer:243`).
3. **`/rerank` unreachable** → CW-RRF rank fusion (`pipeline.py:295-303`) + `rerank_fallback_rrf` event.

`rag_remote` normalises all transport failures into `RemoteUnavailable`, retries transient TLS/transport
errors up to 3× with backoff, and (notably) builds a custom SSL context with `OP_LEGACY_SERVER_CONNECT` to
survive mid-stream TLS renegotiation on filtered networks (`services/rag_remote.py:66-82`).

---

## 10. Testing architecture (actual)

| Layer | Engine repo | Web-app repo |
|---|---|---|
| Unit tests | **214** `def test_` across 27 files; `.pytest_cache` shows a prior clean run (`lastfailed={}`) | **none** |
| Integration/eval | `evaluation/` harnesses (runner, sweeps, stats, judges, node resolver) | `agentic_v2/eval_*.py`, `run_scenarios.py` |
| E2E | — | 2 Playwright specs (10 tests), require live backend |
| Static checks | — | `check-contrast.mjs`, `check-no-hardcoded-colors.mjs` (both **ran and PASSED** this audit) |

Notable asymmetry: the research engine is well-tested; the product layer and the thesis's own conversational
pipeline are not (see **R-4**).

---

## 11. Deployment architecture (as designed)

- **No containerisation, no CI, no lockfiles** (`requirements.lock` is a Phase-0 task that does not exist).
- Deployment = two Kaggle notebooks + two ngrok tunnels + a laptop running uvicorn and Vite.
- `serving/kaggle_runbook.md` (278 lines) and `serving_generation/kaggle_runbook.md` (205 lines) are the
  operational recipes. Both READMEs explicitly label this a **research prototype for 1–5 users** with
  rotating URLs and up to 12-hour session limits.

---

## 12. Constraints and structural risks

1. **No Git history** → no reproducibility manifests, no tags (**R-11**).
2. **Settings live in memory on the engine** → reset on restart; mitigated by `boot_id` re-sync.
3. **Two tunnels must both be up** for a fully real turn; otherwise the app silently degrades (**R-14**).
4. **The `agentic_v2/` layer sits inside the product repo**, not the engine repo — a deliberate choice (D5)
   that keeps it deletable, but it means the thesis's core logic is coupled to the web-app deployment.
5. **`config/settings.yaml` weights (0.6/0.4) diverge** from the locked 0.5/0.5 used in reported sweeps
   (**R-6**).

---

*Architecture described from source; see `IMPLEMENTATION_STATUS.md` for per-feature status and
`TECHNICAL_DEBT_AND_RISKS.md` for the tracked defects. No application files were modified.*