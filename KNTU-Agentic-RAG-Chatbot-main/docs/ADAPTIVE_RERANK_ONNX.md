# Adaptive Rerank Budget + ONNX/int8 Reranker

This document describes the latency optimisation deployed on the CPU-only
production server (4 vCPU, 12 GB RAM, no GPU). It does **not** change the
corpus, chunking, embedding model, reranker model, prompt templates, or the
`LLM_REASONING_EFFORT=none` / `CITATION_VERIFIER_MODE=off` settings.

## 1) Adaptive rerank budget (backend)

A deterministic, zero-LLM classifier in `backend/services/query_router.py`
(`classify_rerank_complexity`) labels each retrieval question as:

- `simple` — short single-ask factual question (`<= 7` words / `<= 55` chars).
- `normal` — in-domain single-ask question without hard signals.
- `complex` — table/table-like, multi-part, comparison, enumeration,
  conditional, multi-hop, multi-step numeric, long wording, or a
  history-dependent follow-up. Conservative default: any suspicious signal is
  `complex`.

Follow-up dependency (`classify_history_dependency`) is also deterministic and
mirrors `policy_history`:

- `self_contained`: history exists but the turn is standalone → **one search
  arm, one rerank query, 9 candidates** (no condensation).
- `dependent`: short/referential/continuation turn → **dual-arm, 2 anchored
  queries, at most 8+8 candidates**.

### Environment flags (backend `/etc/kntu/backend.env`)

| Variable | Default | Meaning |
| :--- | :---: | :--- |
| `ADAPTIVE_RERANK_ENABLED` | `0` | Master switch. `0` = fixed Phase-2 pools (byte-for-byte rollback). |
| `RERANK_SIMPLE_POOL_K` | `8` | Candidates for `simple` (1 query). |
| `RERANK_NORMAL_POOL_K` | `12` | Candidates for `normal` (1 query). |
| `RERANK_COMPLEX_POOL_K` | `20` | Candidates for `complex`/table/multi-part (1 query; 16–20 range). |
| `RERANK_DUAL_MAX_PER_ARM` | `8` | Per-arm search cap for dependent follow-ups (2 queries, max 16 pool). |
| `RERANK_FOLLOWUP_SELF_POOL_K` | `9` | Candidates for self-contained follow-ups (1 arm / 1 query). |
| `ADAPTIVE_FOLLOWUP_SINGLE_ARM` | `0` | Elliptical dependent follow-ups (e.g. «شرایطش چیه؟»): search and rerank with the condensed query only (1 arm / 1 query). Explicit-topic follow-ups stay dual-arm. |
| `RERANK_FOLLOWUP_SINGLE_POOL_K` | `9` | Candidate pool for the condensed-only follow-up fast path. |
| `ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE` | `0` | Start the raw-arm retrieval concurrently with the condensation LLM call on dual-arm follow-ups (same queries/candidates, lower wall-clock latency). |
| `ADAPTIVE_RERANK_TWO_STAGE_ENABLED` | `0` | Optional screening prefix: score `RERANK_TWO_STAGE_SCREEN_K` first; short-circuit when top score `>= RERANK_TWO_STAGE_HIGH_SCORE` and top-1/top-2 gap `>= RERANK_TWO_STAGE_GAP`; otherwise expand to the full complex-depth pool. |
| `RERANK_TWO_STAGE_SCREEN_K` | `6` | Screening prefix size when two-stage is enabled. |
| `RERANK_TWO_STAGE_HIGH_SCORE` | `0.85` | Confidence threshold for short-circuit. |
| `RERANK_TWO_STAGE_GAP` | `0.12` | Minimum top-1/top-2 gap for short-circuit. |

The C4 deterministic router (`empty` / `social` / `out_of_scope` /
`no_source`) still short-circuits before retrieval and never calls `/rerank`.

### Telemetry

Both single-arm and dual-arm node-aware paths now log `observability.log_stage("rerank", ...)`
and persist in `retrieval_meta` (and therefore `chat_turns.retrieval_meta`):

- `complexity` (`simple` / `normal` / `complex`), `complexity_reasons`,
  `table_intent`, `history_dependency`
- `rerank_pool`, `rerank_queries`, `rerank_ms`, `rerank_status`
- `rerank_budget` (`mode=fixed|adaptive`, chosen pool/dual limits, optional
  `two_stage_decision`)
- `rerank_two_stage` when two-stage screening is enabled
- `followup_mode` (`single` / `self_contained_single` / `condensed_single` /
  `dual_anchored` / `dual_fallback`), `retrieval_query` (`condensed` on the
  fast path), and `condense_overlapped` on dual-arm follow-ups

### Rollback

```bash
# Backend only: restore fixed Phase-2 behaviour
sed -i 's/^ADAPTIVE_RERANK_ENABLED=.*/ADAPTIVE_RERANK_ENABLED=0/' /etc/kntu/backend.env
systemctl restart kntu-backend

# Roll back only the follow-up fast path (keep adaptive budgets + ONNX):
sed -i 's/^ADAPTIVE_FOLLOWUP_SINGLE_ARM=.*/ADAPTIVE_FOLLOWUP_SINGLE_ARM=0/' /etc/kntu/backend.env
sed -i 's/^ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE=.*/ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE=0/' /etc/kntu/backend.env
systemctl restart kntu-backend
```

Full code rollback: backups of every touched file and both env files are in
`/opt/kntu/backups/adaptive_onnx_20261231/` on the server.

## 2) ONNX/int8 reranker (engine)

`modules/retrieval/cross_encoder_reranker.py` supports an optional
`onnx_int8` backend while keeping the existing PyTorch `CrossEncoder` path as
the default and fallback.

### Environment flags (engine `/etc/kntu/engine.env`)

| Variable | Default | Meaning |
| :--- | :---: | :--- |
| `RERANK_BACKEND` | `torch` | Set `onnx_int8` to enable the ONNX backend. |
| `RERANK_ONNX_DIR` | empty | Directory containing `model_int8.onnx` + tokenizer files. |
| `RERANK_ONNX_MODEL` | `safora/reranker-xlm-roberta-large` | Guard: ONNX artifacts are only used for this model; switching the admin reranker hot-swaps back to PyTorch. |
| `RERANK_ONNX_FILE` | `model_int8.onnx` | ONNX filename (falls back to `model.onnx` if absent). |
| `RERANK_ONNX_INTRA_OP_THREADS` | `4` | ONNX Runtime intra-op CPU threads. |
| `RERANK_ONNX_INTER_OP_THREADS` | `1` | ONNX Runtime inter-op CPU threads. |
| `RERANK_BATCH_SIZE` | settings (`32`) | Optional override of the reranker batch size (server uses `2`; the ONNX path also sorts pairs by length within a call to minimise padding waste on long Persian passages). |

Runtime behaviour:

- `onnxruntime` CPU provider with `ORT_ENABLE_ALL` graph optimisation.
- Tokenization uses the local tokenizer, `max_length=512`, truncation, and the
  configured batch size.
- Model logits are passed through the same sigmoid as sentence-transformers'
  single-label `CrossEncoder`, so `_display_score`, `rerank_score`, and
  ranking stay on the same `[0, 1]` probability scale.
- If the ONNX directory/session/tokenizer is missing or fails to load (or fails
  at runtime), the class logs a warning and falls back to the original
  PyTorch/Sentence-Transformers model.
- `GET /health` exposes `reranker_backend` (`onnx_int8` or `torch`) and
  `POST /rerank` returns `backend` for deployment verification.

### Model artifact

Generated from the cached HuggingFace `safora/reranker-xlm-roberta-large`
(no download was needed; cache at `/var/lib/kntu/hf`):

- Path on server: `/opt/kntu/models/safora-reranker-xlm-roberta-large-int8/`
- Files: `model_int8.onnx` (~1.33 GB, self-contained), `config.json`,
  `tokenizer.json`, `tokenizer_config.json`, `special_tokens_map.json`.
- Export: `torch.onnx.export` (opset 17, dynamic batch/sequence axes) then
  `onnxruntime.quantization.quantize_dynamic(..., weight_type=QuantType.QInt8,
  op_types_to_quantize=["MatMul"])`.

### Dependencies

- Runtime: `onnxruntime` (already present in the engine venv, 1.32.0 on the
  server) + `transformers` tokenizer. No `optimum` is required.
- Export/quantization only: `onnx==1.17.0` (and its `ml_dtypes==0.5.4`
  dependency for `onnxruntime.quantization`) were installed into the engine
  venv on the server to generate the artifact. They are not imported on the
  serving path. `requirements.local.txt` documents the optional packages.
- Existing pins (`torch==2.3.0+cpu`, `transformers==4.40.0`,
  `sentence-transformers==3.0.0`, `numpy==1.26.4`, Python 3.12) were left
  unchanged; `tqdm` was not touched.

### Rollback

```bash
sed -i 's/^RERANK_BACKEND=.*/RERANK_BACKEND=torch/' /etc/kntu/engine.env
systemctl restart kntu-engine
```

Removing the `RERANK_BACKEND` line entirely is equally valid (default is
`torch`). The ONNX model directory can stay on disk; it is unused in `torch`
mode. No re-index is needed for either switch because embeddings/chunks did
not change.
