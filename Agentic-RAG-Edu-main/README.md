# Advanced Agentic RAG for Structured Persian Educational Documents

> **Bachelor's Thesis** — K. N. Toosi University of Technology (KNTU)
> Department of Electrical and Computer Engineering

A full **Retrieval-Augmented Generation** pipeline purpose-built for structured Persian legal and
educational documents (university regulations, bylaws, academic policy). Every layer — hierarchy-aware
ingestion, adaptive chunking, hybrid retrieval, cross-encoder reranking, citation-grounded generation, and
an evidence-first agentic conversation layer — is implemented, benchmarked, and evaluated with real
numbers, not assumptions. This repository is the engineering artefact backing that evaluation.

**Related components in this repository:**
- [`../KNTU-Agentic-RAG-Chatbot-main`](../KNTU-Agentic-RAG-Chatbot-main) - the product layer (FastAPI
  backend + React frontend) that consumes this engine's `/search` and `/rerank` HTTP endpoints to give
  students and education staff a real chat interface.
- `persian-rag-debugger` was a development-only visual inspector for hierarchy extraction and chunking;
  it is not required to build, run, or evaluate the engine and is not part of this release.

---

## Key results

| Question | Finding |
|---|---|
| Does structure-aware chunking beat naive chunking? | Only partly — the adaptive chunker beats a real naive (fixed-size) baseline in **all 5 retriever settings, but only with a reranker**; without one, the naive baseline wins, and the other structure-aware chunker (Hierarchical) is the weakest of all three in nearly every setting — a 30-variant, 3-chunker sweep |
| What's the retrieval ceiling with the right reranker? | **Recall@5 = 0.994, nDCG@5 = 0.930** on a 57-question gold set, after a 9-variant embedder×reranker sweep |
| Does a small local LLM need a large model to be viable? | On our questions, the 4B model reached **0.869 [0.83, 0.90]** composite score vs **0.888 [0.85, 0.92]** for the 27B model (paired diff **0.021 [0.001, 0.041]**, ratio **97.9% [95.2%, 99.9%]**). This holds for this corpus, prompt, retrieval setup, and judge only. |
| Does the agentic conversation layer regress single-turn quality? | No — **Recall@4 = 0.968** single-turn (unchanged) and **0.9355** multi-turn, with **zero false abstention** |
| How reliable is the full evidence-first pipeline under real dialogue? | **63/70 (90%)** on a two-layer (deterministic + LLM-judge) behavioral suite, with only **7 confirmed real model failures** and **zero regressions** after a full dual-run human audit |

Full methodology and every intermediate number are in [Evaluation & benchmarks](#evaluation--benchmarks) below.

---

## Architecture

```
Markdown doc
     │
     ▼
┌─────────────────────┐   ┌──────────────────────┐   ┌───────────────────────┐
│  IngestionPipeline    │──▶│  PersianNormalizer     │──▶│  AdaptiveHierarchical  │
│  Parser → Extractor   │   │  (hazm, breadcrumb      │   │  Chunker ("3 Laws")    │
│  (level-based, #-depth)│   │   rebuild, token refresh)│   │                        │
└─────────────────────┘   └──────────────────────┘   └───────────┬───────────┘
                                                                    ▼
                                                       ┌────────────────────────┐
                                                       │  ParsBERT / bge-m3       │
                                                       │  Embedder → ChromaDB     │
                                                       └───────────┬────────────┘
                                                                    ▼
   Query ──▶ Hybrid Retriever (BM25 + dense, weighted RRF) ──▶ Cross-Encoder Reranker
                                                                    │
                                                                    ▼
                                                   Citation-grounded generation (APIGenerator /
                                                   llama-cpp-python, numbered [i] source prompt)
```

`RAGOrchestrator` wires every layer together via constructor dependency injection — no layer imports
another's concrete implementation, only its `core/interfaces/base_*.py` contract.

### Layer map

| Layer | Module | Notes |
|---|---|---|
| Ingestion | `modules/ingestion/markdown_parser.py`, `hierarchy_extractor.py`, `ingestion_pipeline.py` | Level-based (`#`-depth), not keyword-based — language-agnostic hierarchy taxonomy (`H1→Document … H8→Item`) |
| Normalization | `modules/preprocessing/persian_normalizer.py`, `persian_tokenizer.py` | Pre-order DFS over the whole tree; hazm-based; breadcrumb rebuilt post-normalization |
| Chunking | `modules/chunking/adaptive_hierarchical_chunker.py` | Bottom-up sliding DFS, "3 Laws" (Absorption Depth Limit, Balanced Split, Context Anchoring) — see [Novel contributions](#novel-contributions) |
| Embedding | `modules/embedding/parsbert_embedder.py`, `sentence_transformer_embedder.py` | ParsBERT (768-dim) or `bge-m3` / e5-family via a shared preset registry |
| Vector storage | `modules/vector_store/chroma_store.py` | ChromaDB `PersistentClient`, upsert-idempotent, embedding-model-aware recreation |
| Retrieval | `modules/retrieval/hybrid_retriever.py` | BM25 (`rank-bm25`) + dense cosine, fused via weighted Reciprocal Rank Fusion |
| Reranking | `modules/retrieval/cross_encoder_reranker.py` | `sentence_transformers.CrossEncoder`, config-driven model swap |
| Generation | `modules/generation/api_generator.py`, `vllm_generator.py` | Streaming-first, numbered `[i]` citation prompt, atomic chunk dropping, 3-layer graceful degradation |
| Orchestration | `pipeline/rag_orchestrator.py` | DI coordinator; `search()` (retrieval-only) / `ask()` (full chat) |
| Serving | `serving/app.py` | FastAPI wrapper exposing `/search`, `/rerank`, `/settings`, `/documents` — the contract the web app consumes |
| Agentic v2 | `backend/agentic_v2/` *(web-app repo)* | Evidence-first conversation layer — see [Agentic conversation layer](#agentic-conversation-layer) |

---

## Evaluation & benchmarks

Evaluation is **node-level**, not chunk-level: gold relevance is defined against the document's structural
nodes (`covered_node_ids`), which stay valid across chunking-strategy changes — a chunk-level ground truth
would silently invalidate itself every time the chunking strategy changes. RAGAS and BERTScore were
evaluated and explicitly rejected (see `evaluation/` docstrings) — RAGAS is blind to node/tree hierarchy
and English-centric; BERTScore can score two *logically opposite* Persian sentences (e.g. "switching majors
is prohibited" vs "...is permitted") as ~90% similar due to shared tokens.

### Phase 1 — Retrieval ablation (30 variants)

Chunker (**Adaptive** vs **Hierarchical** vs a naive **Fixed**-size baseline, 512 tokens / 64 overlap) ×
retrieval weight (sparse-only → dense-only) × reranker (on/off), on a 57-question gold subset.

| # | Chunker | Retriever | Reranker | Recall@5 | nDCG@5 |
|---|---|---|---|---|---|
| best overall | **Adaptive** | hybrid-64 | SaforA | **0.959** | **0.835** |
| — | Fixed (naive baseline) | hybrid-46 | SaforA | 0.942 | 0.790 |
| — | Hierarchical | hybrid-46 | SaforA | 0.889 | 0.773 |
| best, no reranker | **Fixed (naive baseline)** | sparse | — | **0.904** | **0.726** |
| — | Adaptive | hybrid-64 | — | 0.558 | 0.440 |
| worst overall | Hierarchical | dense | — | 0.287 | 0.221 |

**Findings:** *without* a reranker, the naive Fixed chunker beats *both* structure-aware chunkers in every
retriever setting — its large overlapping windows blanket more of the corpus and inflate raw recall without
judging actual relevance. *With* a reranker, this fully reverses: Adaptive wins in all 5 retriever settings,
because cross-encoder scoring rewards precise, context-anchored chunks over bulky redundant windows.
**Hierarchical is the weakest of all three chunkers in nearly every setting** — refuting "any
structure-aware chunking beats naive" as a general claim; only the adaptive 3-law design reliably wins, and
only in the presence of a reranker. Hybrid retrieval still beats both dense-only and sparse-only; the best
weighting for Adaptive is `hybrid-64` ($w_\text{dense}{=}0.6$), edging out the previously-assumed
`hybrid-55` (nDCG@5 0.835 vs 0.825) — `config/settings.yaml`'s `dense_weight` has actually been `0.6` since
the very first commit, so the live default already matches this finding.

*(A 20-variant, 2-chunker version of this sweep ran first and only ever compared Adaptive against
Hierarchical — never against a real naive baseline, so it couldn't actually answer "does structure-aware
chunking beat naive chunking." `FixedSizeChunker` was added and the sweep re-run at 30 variants specifically
to close that gap.)*

### Phase 2 — Embedding × reranker sweep (9 variants)

Fixed config = Adaptive chunker + hybrid-55 retrieval (`evaluation/model_sweep.py` hardcodes this — it was
locked *before* the 30-variant re-sweep above found `hybrid-64` marginally better), 57 queries. The gap
between the two is under 1.5% nDCG@5, and the reranker was independently shown, in this same phase, to
erase most retriever-weight differences — so the numbers below still hold.

| Embedder | Reranker | Recall@5 | nDCG@5 |
|---|---|---|---|
| bge-m3 / e5-large / persian-e5 | **bge-reranker-v2-m3** | **0.994** | **0.930** |
| bge-m3 / e5-large / persian-e5 | SaforA XLM-R-Large | 0.924 | 0.831 |
| bge-m3 / e5-large / persian-e5 | MiniLM-L12 (English-only) | 0.298–0.316 | 0.223–0.233 |

**Findings:** the embedding model barely matters — all three give near-identical results per reranker;
`bge-reranker-v2-m3` is a clear +7–10% winner over the Phase-1 baseline reranker; an English-only reranker
(MiniLM) is catastrophic on Persian, scoring *below* sparse-retrieval-with-no-reranker at all.

**Final locked retrieval architecture:** AdaptiveHierarchicalChunker + `bge-m3` + `bge-reranker-v2-m3` →
**Recall@5 = 0.994, nDCG@5 = 0.930** (benchmarked at hybrid-55; `hybrid-64` is now known to be marginally
better — see Phase 1 above).

### Phase 3 — Generation benchmark (13 variants)

Every candidate scored by an LLM judge (`gpt-4o-mini`, temperature 0) on faithfulness, correctness,
citation F1, and abstention behavior over 57 positive + 5 negative (unanswerable) questions.

| Rank | Model | Composite quality | Citation F1 | Abstention | False-abstention |
|---|---|---|---|---|---|
| 1 | Qwen3.6-27B (thinking off) | 0.888 | 0.874 | 1.00 | 0.00 |
| 3 | **Gemma-4-E4B (thinking off)** | **0.869** | 0.819 | 0.80 | 0.00 |
| — | dorna2-8b | 0.778 | 0.402 | **0.00** ⚠ | 0.00 |
| — | qwen3.5-9b (thinking on) | 0.800 | 0.411 | 1.00 | **1.00** ⚠ |

**Findings:** thinking-mode hurts this task across almost every model (citation F1 drops, output length
balloons 5–16×) — Gemma-4-E4B is the sole exception where thinking *improves* citation F1, but thinking-off
is still faster and was chosen for deployment. `dorna2-8b` fabricates answers to every out-of-scope
question (abstention=0.00) and was eliminated regardless of its Persian specialization.
**Central result (scoped with CI):** On our held-out regulation questions, the 4B model's composite judge score (0.869 [95% CI: 0.832, 0.902]) was close to the 27B model's (0.888 [95% CI: 0.854, 0.918]); the paired difference was 0.021 (95% CI [0.001, 0.041]), yielding a ratio of 97.9% [95% CI: 95.2%, 99.9%]. This holds for this specific corpus, prompt, retrieval setup, and judge only, and reflects the evaluated quantizations (AWQ vs bnb-4bit; see `docs/generation_runtime_matrix.md`). It does not establish general capability equivalence between the models.

### Testing

**154 automated tests** across 20 files (`tests/`), covering node resolution, chunk-coverage manifests,
ChromaDB list-field bridging, retrieval/generation metrics, and the benchmark runner — all offline,
pure-Python where possible (no GPU dependency for the metrics harness itself).

---

## Conversational pipeline with policy routing

> **Terminology Note (Decision D5):** The conversational layer is an evidence-first RAG pipeline with a single LLM policy-routing step: it gathers evidence first, then chooses once among answering, clarifying, declining, and redirecting. It does not plan, loop, or select tools at run time. The directory name `backend/agentic_v2/` is retained for backwards compatibility.

This engine powers an **evidence-first conversational RAG pipeline with LLM policy routing**: the deployed system doesn't just
answer isolated questions, it holds multi-turn Persian conversations, deciding in a single pass whether to
greet, answer with citations, ask a clarifying question, honestly decline, or redirect an off-topic
message — all grounded in retrieved evidence gathered *before* any decision is made, rather than a
pre-retrieval classifier guessing intent first (an earlier "Classify-First" design was tried, failed for
exactly that reason, and was fully reverted — see the companion repo for the full story).

**This repository's only direct contribution to that layer** is a small, agentic-agnostic capability added
to support it: `CrossEncoderReranker.score_texts()` and the `POST /rerank` endpoint
(`{queries, passages} → {scores}`), which batch-scores arbitrary query–passage pairs so a caller can fuse
multiple retrieval passes itself. This engine has no notion of "raw vs. condensed query," policy prompts, or
conversation state — it just exposes a generic, reusable scoring primitive over HTTP.

The actual conversation logic — dual retrieval orchestration, the evidence-fusion formula built on top of
`/rerank`, the policy prompt, and its full evaluation (Recall@4 = 0.968 single-turn / 0.9355 multi-turn,
63/70 on a 70-scenario behavioral suite, zero regressions after a full human audit) — is implemented and
documented in detail in
[**KNTU-Agentic-RAG-Chatbot**](https://github.com/Aidin-Sahneh/KNTU-Agentic-RAG-Chatbot#agentic-v2--evidence-first-conversation-layer).

---

## Deployment: hybrid edge-cloud (research prototype)

> **Deployment Status (Roadmap Phase 7):** The deployed system is a **research prototype** hosted on Kaggle free-tier GPU notebooks with ngrok tunnels. It was evaluated with 1 to 5 concurrent users and is intended for thesis research evaluation and demonstration, not as a continuous, high-availability production service. Operational constraints include Kaggle GPU session length limits (max 12h), weekly GPU quotas (30h/week on T4), and tunnel URLs that rotate upon notebook restart.

A local 8GB-VRAM laptop test (LM Studio) hit real limits — 30-60s time-to-first-token, insufficient VRAM
headroom. **Decision:** the laptop is only the orchestrator; both heavy compute loads move to Kaggle GPU
notebooks, each tunnelled over a separate ngrok endpoint:

```
Laptop (FastAPI + orchestration)
   │── /search, /rerank ──▶  Kaggle #1 — retrieval (embedding + BM25 + reranker)
   └── /chat/completions ──▶  Kaggle #2 — generation (llama-cpp-python + Gemma-4-E4B GGUF)
```

The generation client requires **zero code changes** to switch targets — only 3 environment variables.
Server-Sent Events stream tokens end-to-end; the frontend never needs to know which backend mode is active.

---

## Tech stack

| Layer | Library / Model |
|---|---|
| Persian NLP | [hazm](https://github.com/roshan-research/hazm) 0.12.1 |
| Embedding | `HooshvareLab/bert-fa-base-uncased` (ParsBERT), `BAAI/bge-m3` (final choice) |
| Reranking | `BAAI/bge-reranker-v2-m3` (final choice), via `sentence-transformers` |
| Vector store | ChromaDB (persistent client) |
| Sparse retrieval | `rank-bm25` (BM25Okapi) |
| Generation (deployed) | `google/gemma-4-e4b-it`, GGUF Q4_K_M, served via `llama-cpp-python` |
| Generation (benchmarked) | Qwen3.6-27B, Qwen3.5-9B, Aya-Expanse-{8B,32B}, Dorna2-8B, Gemma-4-{E2B,E4B,12B} |
| Judge (eval only) | `gpt-4o-mini` — the only paid external API call in the whole project |
| Serving | FastAPI, `httpx`, ngrok |
| Experiment environment | Kaggle notebooks (Tesla T4 / 2×T4) |

---

## Dataset

The frozen KNTU corpus is included in this repository:

- `../dataset-audit/manifest.csv` - 183 document records (one duplicate flagged);
- `../dataset-audit/knowledge/chunks.jsonl` - 1,861 Phase-3 chunks across 182 unique documents;
- `../dataset-audit/knowledge/articles.jsonl` / `outline.jsonl` - article and outline structure;
- `../final_database/` and `../final_database_md/` - source PDFs and Markdown conversions.

The production engine seeds directly from `dataset-audit/knowledge/chunks.jsonl` through
`RAG_PHASE3_CHUNKS`; the pipeline does not need to re-chunk the source PDFs. See the repository root
`README.md` and `dataset-audit/README.md` for the full layout.

---

## Project structure

```
Project/
├── core/               # Interfaces (ABCs) + dataclasses — the dependency-inversion contracts
├── modules/
│   ├── ingestion/       # Markdown parsing + hierarchy extraction
│   ├── preprocessing/   # Persian normalization + tokenization
│   ├── chunking/        # HierarchicalChunker + AdaptiveHierarchicalChunker (3 Laws)
│   ├── embedding/       # ParsBERT / SentenceTransformer embedders
│   ├── vector_store/    # ChromaDB store
│   ├── retrieval/       # HybridRetriever (BM25 + dense + RRF)
│   └── generation/      # APIGenerator, VLLMGenerator, citation prompt builder
├── pipeline/
│   └── rag_orchestrator.py   # DI coordinator
├── serving/             # FastAPI app exposing /search, /rerank, /settings, /documents
├── serving_generation/  # Kaggle llama-cpp-python generation server runbook
├── evaluation/          # Gold datasets, node resolver, retrieval/generation metrics, benchmark runners
├── config/settings.yaml
├── tests/               # 154 tests, 20 files
└── notebooks/
```

---

## Getting started

```python
from modules.ingestion.ingestion_pipeline import IngestionPipeline
from modules.chunking.adaptive_hierarchical_chunker import AdaptiveHierarchicalChunker

pipeline = IngestionPipeline()
chunker = AdaptiveHierarchicalChunker()

with open("regulation.md", encoding="utf-8") as f:
    tree = pipeline.run(f.read())

for chunk in chunker.chunk(tree):
    print(chunk.hierarchy_path, "→", chunk.text[:80])
```

To run the full retrieval + generation service, see `serving/kaggle_runbook.md` and
`serving_generation/kaggle_runbook.md` for the two Kaggle-hosted server setups.

```bash
pip install -r requirements.txt
pytest tests/
```

---

## Novel contributions

1. **Level-based, language-agnostic hierarchy extraction** — pure `#`-depth mapping instead of
   keyword-matching (which broke on inconsistent note placement, missing metadata, and regex fragility
   across 9 real documents during development).
2. **`AdaptiveHierarchicalChunker`'s 3 Laws** (Absorption Depth Limit, Balanced Split, Context
   Anchoring) — a bottom-up sliding-DFS chunker that beats a real naive fixed-size baseline in all 5
   retriever settings, but only in the presence of a reranker (see Phase 1 above).
3. **Node-level relevance with `covered_node_ids` manifests** — an evaluation methodology that stays
   valid across chunking-strategy changes and quantifies context noise, unlike chunk-level IR metrics or
   RAGAS.
4. **Combined deterministic + LLM-judge evaluation with mandatory human cross-run audit** — a
   methodology that explicitly distinguishes measurement bugs from real model failures rather than
   trusting either a keyword matcher or an LLM judge alone.

Two further system-level contributions — the **Anchored Cross-Reranking** evidence-fusion formula and the
**evidence-first agentic architecture** — are built on top of this engine's `/rerank` primitive but
implemented in the companion web-app repo; see
[Agentic conversation layer](#agentic-conversation-layer) above.

---

## Developer tooling: visual debugger

The hierarchy-extraction and chunking layers are the hardest to debug by reading raw text — their output is
a tree and a set of chunks, and a mis-leveled node or a chunk silently exceeding a model's token cap is
nearly invisible in a terminal. [**persian-rag-debugger**](https://github.com/Aidin-Sahneh/persian-rag-debugger)
is a standalone React app (no backend, runs entirely client-side) that mirrors this engine's parsing logic
to make that transformation visible: a **Parse mode** renders the hierarchy tree with a per-node inspector
(breadcrumb, type, char/token counts), and a **Chunks mode** renders an exported chunk manifest labeled by
the rule that produced each chunk (merge / split / normal) with a token-outlier panel. It caught real bugs
during development, including a parent-title-injection issue in the chunker's Context Anchoring rule.
Publicly deployed at
[persian-markdown-rag-debugger-kntu.netlify.app](https://persian-markdown-rag-debugger-kntu.netlify.app/).

![Parse mode of the visual debugger](docs/screenshots/debugger_parse_tab.png)

---

## Academic context

Bachelor's thesis investigating whether structure-aware, hierarchy-preserving retrieval — combined with an
evidence-first agentic conversation layer — can make a small, locally-deployable LLM competitive with much
larger models for grounded question-answering over structured Persian educational documents. Target corpus:
real KNTU regulations, bylaws, and academic policy documents.

## License

[MIT](LICENSE)
