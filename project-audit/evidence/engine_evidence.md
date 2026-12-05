# Engine Evidence — Agentic-RAG-Edu

Repo root: `D:\Thesis\final_match\Agentic-RAG-Edu-main\`
(VM path: `/sessions/eloquent-keen-ramanujan/mnt/final_match/Agentic-RAG-Edu-main/`)
Audit scope: `core/ modules/ pipeline/ serving/ serving_generation/ evaluation/ tests/ utils/ config/ docs/`,
plus the loose files. `.venv/` was ignored throughout. Every `path:line` below is relative to the repo root.

---

## 1. Module map

| Dir | What it implements | Core interface satisfied |
|---|---|---|
| `core/` | Abstract contracts (ABCs) + frozen dataclasses; zero business logic | — (the contracts themselves) |
| `modules/ingestion/` | Markdown parse → heading-level hierarchy tree (Facade: parser+extractor+normalizer) | `BaseMarkdownParser` (`markdown_parser.py:23`), `BaseHierarchyExtractor` (`hierarchy_extractor.py:183`) |
| `modules/preprocessing/` | Persian hazm normalisation + token counting | `BaseNormalizer` (`persian_normalizer.py:113`), `BaseTokenizer` (`persian_tokenizer.py:8`) |
| `modules/chunking/` | 6 chunker files / 10 classes (5 adaptive-law variants + 4 baselines + 1 stub) | `BaseChunker` |
| `modules/embedding/` | ParsBERT / SentenceTransformer / OpenAI embedders | `BaseEmbedder` |
| `modules/vector_store/` | ChromaDB persistent store (real); FAISS (stub) | `BaseVectorStore` |
| `modules/retrieval/` | Hybrid BM25+dense RRF retriever + cross-encoder reranker | `BaseRetriever`, `BaseReranker` |
| `modules/generation/` | OpenAI-compatible API gen, local HF, vLLM batch gen, Persian prompt builder, thinking-trace splitter | `BaseGenerator` |
| `pipeline/` | `RAGOrchestrator` DI coordinator + `build_chunker`/`build_generator` factories | — (consumer of all interfaces) |
| `serving/` | FastAPI retrieval/engine HTTP service (Kaggle + ngrok) | — (wraps `RAGOrchestrator`) |
| `serving_generation/` | Docs-only dir: `kaggle_runbook.md` for the llama-cpp generation server | — (no `.py`) |
| `evaluation/` | Gold datasets, node resolver, metrics, runners, sweeps, stats, cache | — |
| `utils/` | YAML config loader + logger factory | — |

VERIFIED: `serving_generation/` contains only `kaggle_runbook.md` (205 lines); no Python. `modules/graph*` / `modules/loader*` do NOT exist — see §2 gap.

---

## 2. Core interfaces

`core/interfaces/__init__.py` exports 10 ABCs + `GraphBuildResult`. Note it does **not** re-export `BaseMarkdownParser` or `BaseHierarchyExtractor`, and `BaseGenerator` is absent from `__all__` too (only 10 names listed, `__init__.py:13-24`) — but the files exist and are imported directly by implementations.

| Interface | File | Key abstract methods |
|---|---|---|
| `BaseChunker` | `base_chunker.py:9` | `chunk(tree: HierarchyTree) -> list[Chunk]` (`:29`); `get_config() -> dict` (`:49`) |
| `BaseEmbedder` | `base_embedder.py:7` | `embed(text)->np.ndarray`; `embed_batch(texts)->np.ndarray`; props `embedding_dim`, `model_name` |
| `BaseGenerator` | `base_generator.py:9` | `generate_stream(question, chunks) -> Iterator[str]` (`:29`) |
| `BaseGraphBuilder` | `base_graph_builder.py:27` | `build(tree) -> GraphBuildResult` (`:39`) |
| `BaseGraphStore` | `base_graph_store.py:8` | `add_node`, `add_edge`, `get_node`, `get_children`, `get_parent`, `get_ancestors`, `persist`, `load` |
| `BaseHierarchyExtractor` | `base_hierarchy_extractor.py:9` | `extract(document)->HierarchyTree`; `_parse_heading`; `_estimate_tokens` |
| `BaseDocumentLoader` | `base_loader.py:7` | `load(path)->Document`; `load_batch(paths)` |
| `BaseMarkdownParser` | `base_markdown_parser.py:6` | `parse(raw)->Document`; `extract_frontmatter(raw)->dict` |
| `BaseNormalizer` | `base_normalizer.py:8` | `normalize`, `normalize_batch`, `normalize_tree(tree)->None` (in-place) |
| `BaseReranker` | `base_reranker.py:8` | `rerank(query, chunks)->list[Chunk]` (`:17`) |
| `BaseRetriever` | `base_retriever.py:8` | `retrieve(query, top_k=5)->list[Chunk]`; non-abstract `add_chunks()` no-op hook (`:28`) |
| `BaseTokenizer` | `base_tokenizer.py:6` | `tokenize(text)`, `count_tokens(text)` |
| `BaseVectorStore` | `base_vector_store.py:10` | `add`, `search(query_emb, top_k, filters)`, `delete`, `persist` |

**core/models/** (all `@dataclass`):
- `Document` (`document.py:9`): `doc_id, source_path, raw_text, metadata`.
- `Chunk` (`document.py:26`): `chunk_id, doc_id, text, hierarchy_path, level, node_id, metadata, vector_text, embedding`. `vector_text` = `breadcrumb_path + ":\n" + text` (what is embedded); `embedding` excluded from `repr`.
- `NodeType` enum H1→H8 = DOCUMENT…ITEM (`hierarchy.py:32-39`); `LEVEL_TO_NODE_TYPE` (`:44`); `MAX_HEADING_DEPTH=8`.
- `LegalNode` (`hierarchy.py:60`): required `node_id, node_type, title, content`; optional `children, parent_id, depth, has_direct_content, direct_token_count, breadcrumb_path, breadcrumb_token_count`.
- `HierarchyTree` (`:135`): `doc_id, root`.
- `EdgeRelationType` (PARENT_OF/CHILD_OF), `GraphNode`, `GraphEdge` (`graph.py`).
- `StreamedRAGAnswer` (`rag_answer.py:10`): `stream: Iterator[str]`, `sources: list[Chunk]`.

**Gap (VERIFIED):** No concrete `BaseGraphStore`/`BaseGraphBuilder` implementation exists anywhere in `modules/` — grep for `networkx` returns zero matches outside the docstrings in `base_graph_store.py:11,116`. Both interfaces are dead contracts. Likewise `BaseDocumentLoader` has **no** implementation (`grep -rl BaseDocumentLoader modules` = empty).

---

## 3. Concrete implementations

**The 6 chunker files** (`modules/chunking/`):
1. `fixed_size_chunker.py` — `FixedSizeChunker` (`:44`). RQ1 naive baseline: flattens tree pre-order into an `_Entry` stream, hazm-word-tokenises, slides a fixed `max_chunk_tokens` window with `overlap_tokens`. `vector_text == text` (no breadcrumb, `:358`). Real.
2. `recursive_chunker.py` — `RecursiveChunker` (`:201`). LangChain `RecursiveCharacterTextSplitter` port over offset-carrying `_Span`s (`DEFAULT_SEPARATORS = ["\n\n","\n"," ",""]`). Real; `split_text_with_spans` is reused by HeaderChunker.
3. `header_chunker.py` — `HeaderChunker` (`:17`). Markdown-header split (8 ATX levels) + recursive size cap; `with_breadcrumb` variant flag. Real.
4. `hierarchical_chunker.py` — `HierarchicalChunker` (`:25`). Legacy top-down pre-order DFS. Real.
5. `adaptive_hierarchical_chunker.py` (971 lines) — `AdaptiveHierarchicalChunker` (`:67`) + 4 ablation subclasses. Real.
6. `semantic_chunker.py` — `SemanticChunker` (`:7`). **STUB**: `__init__`, `chunk`, `get_config` all `raise NotImplementedError` (`:39,42,45`); docstring still says "to be implemented". Not imported by `modules/chunking/__init__.py` or `build_chunker`.

Also `span_mapper.py` — `SpanMapper` (`:20`) helper used to map external-splitter spans back to `LegalNode`s; not a chunker.

**What makes `adaptive_hierarchical_chunker.py` different (971 lines):** it is the only *bottom-up* chunker — post-order DFS where children resolve before parents (`_bottom_up_group:281`), then horizontal left-to-right bin-packing (`_bin_pack:379`). It is parameterised by three "laws" that exist nowhere else: **Law 1** absorption depth limit (block re-bubbling once a node absorbed children, `:119`, `_enable_law1` checked `:435`), **Law 2** balanced split (minimum-N equal contiguous groups via `_balanced_split:546`, vs the `_greedy_split:600` ablation baseline), **Law 3** context anchoring (parent-label header injected into merged chunks, `_make_merged_chunk:712`, budgeted in `_merged_tokens:809`). It also carries the richest internal value types (`_EffNode:29`, `_PendingNode:50` with `covered` provenance) and a `mode: auto|manual` min/overlap derivation (`:200-216`) that no other chunker has. The four ablation subclasses force `enable_lawN=False` (`:939-971`).

**modules/embedding/**: `ParsBERTEmbedder` (`parsbert_embedder.py:14`, AutoModel mean/CLS pooling), `SentenceTransformerEmbedder` (`:11`, E5 query/passage prefixes), `OpenAIEmbedder` — **STUB** (all methods `raise NotImplementedError`, `openai_embedder.py:32-46`).

**modules/retrieval/**: `HybridRetriever` (`hybrid_retriever.py:36`) — real dense search + `rank_bm25.BM25Okapi` sparse search fused with weighted RRF `score = dense_w/(k+rank) + sparse_w/(k+rank)` (`_reciprocal_rank_fusion:430`); persists BM25 to pickle. `CrossEncoderReranker` (`cross_encoder_reranker.py:22`) — real `sentence_transformers.CrossEncoder`; adds `score_texts()` (`:243`) for the `/rerank` endpoint.

**modules/vector_store/**: `ChromaDBStore` (`chroma_store.py:16`) — real `chromadb.PersistentClient`, cosine collection, JSON-encodes list metadata (`_encode_list_fields:150`) to bridge Chroma's scalar-only metadata. `FAISSStore` (`faiss_store.py:7`) — **STUB**, every method `raise NotImplementedError` (`:37-62`).

**modules/generation/**: `APIGenerator` (`api_generator.py:36`) real OpenAI-compatible streaming; `LocalHuggingFaceGenerator` (`local_hf_generator.py:37`) real, 4-bit bnb; `VLLMGenerator` (`vllm_generator.py:79`) real batch generator (used by generation sweep); `rag_prompt.py` `CitationPromptBuilder` (`:53`) real; `thinking.py` `split_thinking`/`strip_thinking` (`:103,158`). `modules/generation/__init__.py` is 0 bytes.

**modules/ingestion/**: `IngestionPipeline` (`ingestion_pipeline.py:16`) — real Facade; `run(raw_markdown)->HierarchyTree` (`:133`), `normalize_text(text)` (`:118`). `PersianMarkdownParser` (real, YAML front-matter + content-hash `doc_id`), `MarkdownHierarchyExtractor` (real, pure `#`-depth classification).

**modules/preprocessing/**: `PersianNormalizer` (`:113`) real (hazm + fallback, `normalize_tree` rebuilds breadcrumbs/tokens), `PersianTokenizer` (`:8`) real (`count_tokens` = `len(tok.encode(...))`).

---

## 4. Orchestration — `pipeline/rag_orchestrator.py` (535 lines)

`RAGOrchestrator` (`:40`) takes all 7 deps by constructor injection (`__init__:103`), reads `pipeline.retrieval_top_k_multiplier` from YAML (`:140`, default 4).

Public surface:
- `index_document(source_path: str) -> None` (`:157`) — read file → `index_text`.
- `index_text(raw_markdown: str, *, source: str = "<text>") -> None` (`:174`) — `IngestionPipeline.run()` → `chunker.chunk()` → `embedder.embed_batch(vector_texts)` → `store.add()` → `retriever.add_chunks()` (keeps BM25 in sync, `:200`).
- `index_batch(source_paths: list[str]) -> None` (`:209`).
- `search(question, top_k=5, retrieve_k=None) -> list[Chunk]` (`:223`) — normalise → `retriever.retrieve(q, top_k=retrieve_k)` → optional `reranker.rerank(...)[:top_k]`. `retrieve_k` overrides the ×N multiplier (`:258`).
- `search_stages(question, top_k=5) -> StagedSearch` (`:288`) — returns `first_stage` (pre-rerank pool) + `final`, for two-stage eval.
- `ask(question, top_k=5) -> StreamedRAGAnswer` (`:325`) — `search` then `generator.generate_stream`; raises `RuntimeError` if no generator (`:350`).

Factories: `build_chunker(max_chunk_tokens, token_estimator)` (`:375`) dispatches on `chunking.strategy` — handles `adaptive`, `adaptive_no_l1/l2/l3/laws`, `recursive`, `header[_with|without]_breadcrumb`, `fixed`, default `hierarchical` (`:403-490`). `build_generator(token_counter)` (`:493`) reads `generation.backend` (`api|local|null`), returning `None` for null.

**YAML feeding:** config is read once per process and cached (`utils/config_loader.py:13`, `_CONFIG_CACHE:10`); `get_nested` (`:56`) is the safe accessor. `settings.yaml` supplies `chunking.strategy`/`mode`/ratios, `pipeline.top_k`/`retrieval_top_k_multiplier`, `reranker.model_name`, `generation.*`, `prompt_template`, `paths.*`, `logging.*`. Switching chunker or generator is a YAML edit only (see docstrings `rag_orchestrator.py:381-388, 498-505`).

---

## 5. HTTP API (`serving/`)

`serving/app.py` — `create_app(...) -> FastAPI` (`:84`). App title "KNTU RAG Engine" v1.0.0 (`:126`). Bearer-token gate `require_key` (`:128`) is a no-op unless `RAG_SERVICE_API_KEY` is set; `/health` is deliberately unauthenticated (`:138`). `app` is `None` unless `RAG_AUTOBUILD=1` (`:215-217`).

**Every route (VERIFIED, exact method+path):**

| Method | Path | Purpose | Request | Response |
|---|---|---|---|---|
| GET | `/health` | liveness + index count (no auth) | — | `{status, boot_id, embedding_model, reranker_model, collection, indexed_chunks, device, docs_dir}` (`engine_manager.py:609`) |
| POST | `/search` | retrieve ranked sources | `SearchRequest{question, top_k?, agent_mode="rag"}` (`app.py:68`) | `{sources:[{doc_name,excerpt,node_path,score,retriever,chunk_id,covered_node_ids}], agent_steps:null, boot_id}` (`engine_manager.py:459-483`) |
| POST | `/rerank` | batched cross-encoder scoring | `RerankRequest{queries:[], passages:[]}` (`app.py:79`) | `{scores:[[…]], model, boot_id}`; 409 if rerank off (`:485`) |
| GET | `/settings` | current effective settings | — | settings dict (`:417`) |
| PUT | `/settings` | merge+apply settings | arbitrary dict | `{settings, requires_reindex, collection}`; 400 bad value, 503 rebuild failure (`:382`) |
| POST | `/settings/reset` | reset to `DEFAULT_SETTINGS` | — | settings dict (`app.py:178`) |
| GET | `/models` | registry for admin pickers | — | `{embedding:{id:{label,dim,kind,max_tokens}}, reranker:{id:{label}}}` (`registry.py:131`) |
| POST | `/index` | drop + rebuild active collection | — | `{indexed_chunks, documents, collection}` (`:522`) |
| POST | `/documents` | index one uploaded doc | `DocumentIn{name, content}` (`app.py:74`) | `{doc_id, name, indexed_chunks}` (`:573`) |
| DELETE | `/documents/{doc_id}` | remove one doc | path param | `{doc_id, removed_chunks, indexed_chunks}` (`:601`) |

**Confirmation vs web-app dependency:** `/search`, `/rerank`, `/health`, `/settings`, `/models`, `/documents`, `/index` all **exist exactly as listed**. Extra routes beyond the brief: `POST /settings/reset`, `DELETE /documents/{doc_id}`. `/rerank` is not in the module docstring list (`app.py:3-12`) but is implemented (`:149`). **No `/boot_id` route exists** — `boot_id` is a UUID per process (`engine_manager.py:95`) embedded as a *field* in `/health`, `/search`, `/rerank` responses so the web app can detect a Kaggle restart.

`EngineManager` (`engine_manager.py:78`) holds the engine behind an `RLock`; construct-then-swap `build()` (`:259`); `update_settings` (`:382`) distinguishes embedding-model change (full rebuild) from chunking change (`_rebuild_chunker:363`), returning `requires_reindex`. Collection name = `persian_rag__<slug>` (`:130`). `registry.py` is the code-side model source of truth: 4 embedders (ParsBERT/768, bge-m3/8192, e5-large, persian-e5) and 3 rerankers (safora, bge-v2-m3, minilm-l12) — `registry.py:90-128`.

**Runbooks:** `serving/kaggle_runbook.md` (278 lines) is a 6-cell Kaggle notebook recipe: clone repo, pin `hazm==0.12.1`/`numpy==1.26.4`/`chromadb==0.5.0` + restart kernel, verify hazm, set `RAG_DOCS_DIR`/`RAG_WORK_DIR=/tmp/...`/`RAG_SERVICE_API_KEY`/`RAG_INDEX_SEED`, `create_app()` + uvicorn-thread + ngrok tunnel (or Cloudflare fallback), smoke-test `/health`+`/search`. `serving_generation/kaggle_runbook.md` (205 lines) covers the *second* tunnel: llama-cpp-python CUDA build, Gemma-4-E4B Q4_K_M GGUF, `python -m llama_cpp.server` with `--api_key`, ngrok, and the laptop's `LMSTUDIO_BASE_URL`/`LMSTUDIO_API_KEY`/`LMSTUDIO_MODEL` env vars — retrieval and generation on two separate tunnels.

---

## 6. Evaluation harness

- `runner.py` (358) — `BenchmarkRunner` (`:100`): indexes corpus, retrieves via `search_stages`, scores node-level metrics, writes `evaluation/results/<label>.json`. Entry: `run(resolved_path, docs_dir, index, results_dir, write)` (`:178`). `_first_stage_metrics` (`:321`) isolates reranker contribution.
- `sweep.py` (732) — Phase-1 retrieval ablation. `run_sweep(embedder, reranker, count_tokens, ...)` (`:265`) sweeps 3 chunkers × 5 retriever variants × 2 reranker options (`CHUNKER_ORDER`/`RETRIEVER_VARIANTS`/`RERANKER_OPTIONS`, `:106-129`); `ALL_CHUNKER_ORDER` (`:130`) adds the recursive/header/ablation chunkers. Also `aggregate_results` (`:451`), CSV + 4 matplotlib figures.
- `model_sweep.py` (532) — embedder/reranker deep-dive; `run_model_sweep` (`:167`) sweeps `EMBEDDER_SPECS` (bge-m3, e5-large, persian-e5) × `RERANKER_SPECS` (safora, bge-v2-m3, jina-v2, minilm-l12) at locked chunker `adaptive` + 0.5/0.5 weights (`:63-65`).
- `generation_sweep.py` (729) — generation benchmark; `retrieve_contexts` (`:257`, cached to disk) then `run_generation_sweep` (`:334`) over `GEN_MODEL_SPECS` incl. thinking on/off. Custom `GenModelSpec` (`:87`) + vLLM.
- `generation_runner.py` (224) — single-variant streaming generation runner; `GenerationRunner.run` (`:155`).
- `fusion_systems.py` (279) — multi-turn S0–S5 fusion systems (`SystemS0_RawOnly`…`SystemS5_CWRRFFallback`, registry `:267`); pure ranking, no engine calls.
- `judges.py` (210) — `BaseJudge` ABC + `FakeJudge` (`:41`), `APIJudge` (`:62`), `LocalJudge` (`:137`); `build_judge(config)` (`:197`) defaults to local.
- `node_resolver.py` (431) — maps `(doc, "ماده ۲ > تبصره ۱")` gold paths to `node_id`s; `resolve_dataset` (`:309`), `export_resolved` (`:328`), writes `*_problems.txt`.
- `inspect_mapping.py` (340) — **CLI** (`argparse`, `__main__:335`): `--docs`, `--resolved`, `--n`, `--seed`, `--via`, `--category`, `--by-question`, `--multi-hop`, `--no-check`.
- `metrics/retrieval_metrics.py` (243): `recall_node`, `precision_node`, `precision_chunk`, `recall_chunk`, `hit_at_k`, `mrr`, `ndcg_at_k`, `evaluate`/`evaluate_by_category`/`evaluate_full`.
- `metrics/generation_metrics.py` (372): `parse_citations`, `citation_recall/precision/f1`, `rouge_l`, `is_abstention`, judge-backed `faithfulness`/`correctness`/`answer_relevance`, `evaluate_full`.
- `stats/compare.py` (508) — CLI (`__main__`); `bootstrap_mean_ci`, `cluster_bootstrap_mean_ci`, `wilcoxon_signed_rank`, `exact_mcnemar`, `wilson`, `cohen_dz`, `win_tie_loss`, `holm`. `stats/__main__.py` runs `python -m evaluation.stats A.jsonl B.jsonl metric`.
- `stats/migrate.py` (290) — CLI `python -m evaluation.stats.migrate --all|--engine-only|--webapp-only`; converts committed legacy results to per-question JSONL + manifest (all migrated entries carry `"mock": false`, `:113,223,255`).
- `cache/score_cache.py` (213) — `QueryCondensationCache`, `RerankerScoreCache`, `FusionSweeper` for zero-GPU parameter sweeps.

**Runners are Python-API, not argparse CLIs** — only `inspect_mapping.py`, `stats/compare.py` and `stats/migrate.py` have `argparse`/`__main__`. `sweep.py`/`model_sweep.py`/`generation_sweep.py`/`runner.py` are invoked from Kaggle notebooks (docstring usage examples).

**`evaluation/dataset/*.jsonl` line counts:** `dialogues_tagged.jsonl` 38; `gold_qa.jsonl` 62; `gold_qa_500.jsonl` 500; `gold_qa_phase1_draft.jsonl` 100; `phase2` 100; `phase3` 100; `phase4` 100; `gold_qa_phase5_draft.jsonl` 38; `multiturn_gold.jsonl` 36; `resolved_gold.jsonl` 62; `resolved_gold_500.jsonl` 500; `resolved_multiturn_gold.jsonl` 36; plus `multiturn_gold_problems.txt`, `resolved_gold_500_problems.txt`, `README.md`.

**`experiments/phase0/` manifests (all 4 created by `stats/migrate.py` Phase 0.4, no re-run; `created_at` 2026-10-12):**
- `adaptive__parsbert__hybrid__safora/manifest.json` — system `adaptive+parsbert+hybrid+safora`, split `dev`, source `evaluation/results/adaptive__parsbert__hybrid__safora.json` (sha256 `5aa4f9e4…`), `n_records:62`, `n_scored:57`; per_question.jsonl = 57 lines.
- `agentic-single-dev/manifest.json` — system `agentic_v2+collect_evidence`, src `backend/agentic_v2/noregression_report.json` (sha `25ecc7b3…`), `n_total:62`; summary recall@1/2/3/4 = 0.8187/0.9181/0.9678/0.9678, hit@k 0.9825, MRR 0.924, by-category (conditional/factual/multi_hop/numeric); 62 lines.
- `agentic-multi-dev/manifest.json` — system `agentic_v2+collect_evidence+history`, src `multiturn_report.json` (sha `c006d79c…`), `n_total:36`/`n_scored:31`; recall@1–4 0.7258→0.9355, MRR 0.8306, fusion modes `{anchored:35, single:1}`, 7 categories; 36 lines.
- `agentic-behavioral-dev/manifest.json` — system `agentic_v2+collect_evidence+llm_chat`, src `report.json` (sha `d7c893ad…`), **`n_pass:63`/`n_total:70`** (no metric block); 70 lines.

**Seed note:** the engine manifest records `dataset_original` + file sha256 but **no random seed field** (the migrator writes no seed; seeding lives inside each runner, e.g. `inspect_mapping.py` `--seed` default 42). Metrics recorded are the node-level recall/precision/hit/ndcg/mrr block.

**`evaluation/results/`** contains exactly one file: `adaptive__parsbert__hybrid__safora.json` (5685 lines, 149 KB). Header: variant `{chunker:adaptive, embedder:parsbert, retriever:hybrid, reranker:safora, top_k:10, ks:[1,3,5,10]}`, `corpus_chunks:73`, `n_records:62`, `n_scored:57`, `n_skipped_no_gold:5`, and overall `metrics.overall` (recall_node@10=0.9795, hit@10=1.0, MRR=0.8329, ndcg@10=0.8587) plus `by_category` and `per_query`.

---

## 7. Tests

`tests/` contains **27 `test_*.py` files** (28 dir entries incl. `__pycache__`). Per-file `def test_` counts and descriptions:

| File | `def test_` | Description |
|---|---|---|
| `test_adaptive_covered_nodes.py` | 7 | Provenance of `AdaptiveHierarchicalChunker.covered_node_ids` |
| `test_adaptive_law_ablation.py` | 4 | Law 1/2/3 ablation flags change chunking |
| `test_chroma_list_fields.py` | 8 | ChromaDB list-metadata JSON round-trip |
| `test_cross_encoder_trust_remote_code.py` | 3 | `trust_remote_code` forwarded to CrossEncoder |
| `test_doc_removal.py` | 4 | Per-doc removal (BM25 + Chroma) |
| `test_fixed_size_covered_nodes.py` | 10 | FixedSizeChunker provenance + flatten rule |
| `test_fusion_systems.py` | 8 | Multi-turn S0–S5 |
| `test_generation_metrics.py` | 12 | Citation F1, ROUGE-L, abstention, judge scores |
| `test_generation_runner.py` | 4 | `GenerationRunner` |
| `test_generation_sweep.py` | 5 | Generation sweep harness |
| `test_header_chunker.py` | 5 | HeaderChunker (B3) |
| `test_hierarchical_covered_nodes.py` | 6 | HierarchicalChunker provenance |
| `test_ingestion.py` | 0 | **No `def test_` at all** — a `main()` demo script (parser+extractor walk), not a test file |
| `test_inspect_mapping.py` | 12 | `inspect_mapping.Inspector` |
| `test_model_sweep.py` | 8 | model_sweep harness |
| `test_node_resolver.py` | 14 | `NodeResolver` |
| `test_rag_prompt.py` | 5 | `CitationPromptBuilder` |
| `test_recursive_chunker.py` | 5 | RecursiveChunker (B2) |
| `test_reranker_score.py` | 6 | Reranker score plumbing + display map |
| `test_retrieval_metrics.py` | 13 | retrieval metrics |
| `test_runner.py` | 9 | `BenchmarkRunner` |
| `test_score_cache.py` | 4 | Caches + FusionSweeper |
| `test_sentence_transformer_embedder.py` | 11 | SentenceTransformerEmbedder (stubbed dep) |
| `test_stats.py` | 24 | Known-answer stats tests |
| `test_sweep.py` | 7 | Phase-1 sweep harness |
| `test_thinking.py` | 13 | thinking-trace strip/split |
| `test_vllm_generator.py` | 7 | VLLMGenerator |

**GRAND TOTAL: 214 `def test_` occurrences across 27 files.** Not run (audit is read-only).

**README claim (`README.md:162`, `:257`): "154 automated tests across 20 files".** The file count is **not** corroborated — 27 test files exist, not 20. The test count is also stale: 214 test functions, not 154. Both figures understate the current tree; the README text is out of date relative to `tests/`.

---

## 8. Config

`config/settings.yaml` (194 lines) key knobs:
- `paths.*` — all Kaggle `/kaggle/input|working` paths (`:15-28`).
- `pipeline.top_k: 5`, `reranker_enabled: true`, `retrieval_top_k_multiplier: 4` (`:35-37`).
- `embedding.model_name: "HooshvareLab/bert-fa-base-uncased"`, `embedding_dim: 768`, `batch_size: 32`, `device: cuda`, `normalize_embeddings: true` (`:45-49`).
- `chunking.strategy: "adaptive"`, `max_chunk_tokens: 512`, `mode: "auto"`, `min_fill_ratio: 0.75`, `overlap_ratio: 0.12`, `min_cap: 400`, `overlap_cap: 64`, and manual `min_chunk_tokens: 128`/`overlap_tokens: 64` (`:65-84`).
- `vector_store.backend: "chroma"`, `collection_name: "persian_rag"`, `distance_metric: cosine` (`:91-96`).
- `retrieval.dense_weight: 0.6`, `sparse_weight: 0.4`, `rrf_k: 60` (`:120-122`). *(Note: differs from the “locked” 0.5/0.5 in `serving/app.py:59-60` and `model_sweep.py:64-65`.)*
- `reranker.model_name: "safora/reranker-xlm-roberta-large"`, `max_length: 512`, `use_vector_text: false` (`:132-136`).
- `generation.backend: "api"`, OpenAI `gpt-4o-mini` base_url, local `Qwen/Qwen2.5-7B-Instruct` 4-bit, prompt `max_context_tokens: 2000`, and the full Persian `prompt_template` (`:148-185`).
- `logging.level: "INFO"` (`:192`).

`utils/config_loader.py`: `load_config(path="config/settings.yaml")` (`:13`) resolves the path to absolute, `yaml.safe_load`, caches in module global `_CONFIG_CACHE` so disk is read once per process; raises `FileNotFoundError`/`yaml.YAMLError` on bad input. `get_nested(config, *keys, default=None)` (`:56`) walks keys without raising. `reload_config()` (`:88`) clears the cache. `utils/logger.py` provides `get_logger`/`get_logger_from_config` with a dedup registry to avoid duplicate handlers in repeatedly-run Kaggle cells.

---

## 9. Docs

- `docs/chunker_spec.md` (381) — full spec of `AdaptiveHierarchicalChunker`: I/O types, token accounting, post-order DFS + bin-packing (§3), the Three Laws as precise conditions with exact source line refs (§4), a hand-trace worked example (§6), and §7 contrasting what it does that a header-splitter+cap does not.
- `docs/failure_modes.md` (28) — injection matrix (gen tunnel down, retrieval tunnel down, bad API key, ngrok rotation, timeout, GPU kill) with expected vs observed behaviour and PASS status; §2 defines the mock-distinguishability guarantee (`"mock": true`, UI banner, `guard.py` abort). *The cited `pipeline.py`/`guard.py` files live in the companion web-app repo, not here.*
- `docs/fusion_systems_spec.md` (61) — S0–S5 taxonomy with query formulation, fusion mechanism and cross-encoder-pair counts; math for S4 anchored cross-reranking (α=0.6, ε=0.02) and S5 CW-RRF; §3 lists the caching artifacts and sweep grids.
- `docs/generation_runtime_matrix.md` (64) — 11-variant runtime table (vLLM AWQ vs HF bnb-4bit vs llama-cpp), tiered ranking with CIs, and the rescoped 97.9% claim: Qwen3.6-27B 0.888 [0.854, 0.918] vs Gemma-4-E4B 0.869 [0.832, 0.902], paired diff 0.021 [0.001, 0.041].
- `docs/decisions/D5_agentic.md` (45) — classifies the conversation layer as **NOT an autonomous agent** via 4 diagnostic questions (all "No"), and renames it "an evidence-first conversational RAG pipeline with LLM policy routing"; keeps the `agentic_v2/` dir name.
- `docs/audit/dialogues_audit.md` (55) — audits 36 dev multi-turn dialogues + 2 test-candidate ones; turn-type taxonomy (coreference 8, topic_pivot 9, cumulative 11, comparative 4, standalone 4), per-document distribution across 6 `.md` files, and 3 "stale context trap" dialogues (mt022/mt037/mt038).

Also present: `docs/screenshots/debugger_parse_tab.png`.

---

## 10. Markers

`grep -rn 'TODO|FIXME|NOT IMPLEMENTED|NotImplementedError|stub|placeholder|mock|TODO(RUN)'` over `core modules pipeline serving evaluation tests utils` (excluding `__pycache__`): **80 matches in 32 files**. No `TODO`/`FIXME`/`TODO(RUN)` token appears anywhere — every hit is either a legitimate ABC `raise NotImplementedError`, a docstring word ("placeholder token counts", "template placeholders"), or a test `sys.modules` stub.

Genuine not-implemented code (all `raise NotImplementedError` bodies, i.e. real stubs):
- `modules/chunking/semantic_chunker.py:39,42,45` — `SemanticChunker` fully unimplemented.
- `modules/embedding/openai_embedder.py:32,35,38,42,46` — `OpenAIEmbedder` fully unimplemented.
- `modules/vector_store/faiss_store.py:37,40,48,51,54,62` — `FAISSStore` fully unimplemented.
- Abstract `raise NotImplementedError` in every `core/interfaces/*.py`, `evaluation/fusion_systems.py:54,66`, `evaluation/judges.py:38` (expected).

Docstring-only "placeholder" mentions (not code defects): `modules/ingestion/hierarchy_extractor.py:220,258,282,309`; `modules/ingestion/ingestion_pipeline.py:31,36`; `core/models/document.py:50`.

Test/`sys.modules` stubs (deliberate offline shims): `tests/test_chroma_list_fields.py:10,18-22`; `tests/test_cross_encoder_trust_remote_code.py:5,15,32`; `tests/test_reranker_score.py:3,22`; `tests/test_sentence_transformer_embedder.py:3`. `evaluation/stats/migrate.py:113,223,255` write `"mock": False` (a schema flag, not a stub). `serving/app.py:95` says a manager *may be* injected as a stub in tests.

---

## 11. requirements diff

`diff requirements.txt requirements.local.txt` yields exactly: (a) 5 added header comment lines at the top of `requirements.local.txt` stating it is a "Local-install copy (2026-10-11)" whose "Diff vs requirements.txt: ONE line only — tqdm bumped to satisfy hazm 0.12.1"; (b) one added package line `langchain-text-splitters>=1.1.0` (`requirements.local.txt:25`, under "Document Processing"); (c) `tqdm==4.66.4` → `tqdm==4.67.3` (`requirements.local.txt:33`).

So the *real* package-level diff is **two lines, not one** — the file's own header is inaccurate: it under-reports by omitting the added `langchain-text-splitters>=1.1.0` requirement. `requirements.txt` (31 lines) pins numpy 1.26.4, chromadb 0.5.0, torch 2.3.0, transformers 4.40.0, sentence-transformers 3.0.0, faiss-cpu 1.8.0, hazm 0.12.1, rank-bm25 0.2.2, openai 1.30.0, etc.

---

## Confidence & gaps

High confidence on §1, §2, §4, §5, §7, §10, §11 — those are direct reads of complete files with line cites. §3 and §8 are high confidence except that `HybridRetriever`'s BM25 hyper-parameters (k1/b) were not individually read, only the `BM25Okapi` construction line. §6 is medium-high: the manifests and the single results file were parsed in full, but the *invocation* of each sweep is described from signatures and docstring usage examples — the actual Kaggle notebook drivers are not committed, so “how invoked via CLI” is answered as “Python API, not argparse” rather than a verified command line. Known gaps: (1) `BaseGraphStore`/`BaseGraphBuilder` and `BaseDocumentLoader` have no implementation anywhere — three interfaces are dead; (2) `SemanticChunker`, `OpenAIEmbedder`, `FAISSStore` are declared stubs; (3) `modules/generation/__init__.py` is empty; (4) the README's "154 tests / 20 files" is doubly stale versus the real 214 functions / 27 files; (5) `settings.yaml` retrieval weights (0.6/0.4) diverge from the "locked" 0.5/0.5 used in `serving/` and `model_sweep.py` — an INFERRED inconsistency worth flagging, not a verified bug. Nothing was executed; all test counts are static greps. No application file was modified.