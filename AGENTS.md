# Project handoff — KNTU Agentic RAG (Phase 0-2)

Read this first when starting a new chat or taking over the project.

## Current state (2026-12-29)

- Workspace: `D:\Thesis\kntu-rag-release`; branch `main`.
- Latest integration commit: `95ce326` (`feat(phase0-2): integrate v3 corpus, node-aware reranking, reports and thesis`).
  `main` already contains `origin/main`'s `5164730`; do not reset or reuse the old detached worktrees.
- Canonical corpus build is `phase3-v3-table`:
  - `dataset-audit/knowledge_v3/chunks.jsonl`: 1,871 base chunks.
  - `dataset-audit/knowledge_table_v2/chunks_table.jsonl`: 4,022 chunks = 1,871 base + 2,151 table chunks.
  - The older `dataset-audit/knowledge/chunks.jsonl` has 1,861 chunks and is a historical A/B baseline only.
- Canonical thesis files are `payannameh_draft/Thesis_v2.md`, `Thesis_v2.docx`, `Thesis_v2.pdf`; older `Thesis*`
  files and `*.bak_*` snapshots in that folder are historical and must not be cited.
- Phase 0/1/2 reports are the sources of truth:
  - `testing/reports/node_alignment_phase0_20261228/`
  - `testing/reports/phase1_v3/PHASE1_REPORT.md` and `PHASE1_PRODUCTION_AB.md`
  - `testing/reports/phase2_v3/PHASE2_REPORT.md`
  - `testing/reports/phase2_prod_v3_path32_alpha005_20261228/scorecard.md`
- Phase 2 end-to-end evaluation is still pending; only Phase 2 retrieval-only A/B is final. Do not cite Phase 2
  e2e as complete. Phase 1 v3 e2e (167 questions, judged) is complete.

## Local runtime

- `.env` is gitignored and contains remote URLs/API keys; never print its secret values or commit it.
- Local backend runtime has the Phase 2 retrieval flags enabled in
  `KNTU-Agentic-RAG-Chatbot-main/backend/.env`:
  `NODE_AWARE_RETRIEVAL=1`, `NODE_AWARE_POOL_K=32`, `NODE_AWARE_PATH_CONTEXT=1`,
  `NODE_AWARE_BOOST_ALPHA=0.05`, `NODE_AWARE_DEDUP=path`.
- Remote engine build must be verified with:
  - `GET /health` -> `indexed_chunks=4022`, `phase3_chunks=4022`, `bm25_chunks=4022`
  - `GET /chunks/status?build_id=phase3-v3-table` (Bearer key from `.env`) -> `build_id=phase3-v3-table`,
    `chroma_count=phase3_count=bm25_count=4022`.
- Local backend listens on `127.0.0.1:8000` when running; check `/healthz` and `/readyz`.

## Tests

- Backend tests run with the baseline flag override while `.env` is kept on for the live server:
  `cd KNTU-Agentic-RAG-Chatbot-main\backend; $env:NODE_AWARE_RETRIEVAL="0"; python -m pytest -q`
  (631 passed at handoff time).
- Evaluation/report harness tests: from repo root, `python -m pytest testing\tests -q` (46 passed).

## Policy prompt status

- The policy prompt is intentionally frozen and snapshot-locked:
  `policy.live` = `legacy-v4`, `policy.structured` = `policy-structured-v1`; snapshot fixtures live under
  `tests/fixtures/prompts/`.
- It was not changed during Phase 0-2. It already renders `node_path` from source metadata, so Phase 1 v3
  hierarchy paths flow into it automatically; it also has table, validity, and source-as-data rules.
- Do not edit prompt templates without bumping the prompt version, regenerating snapshots via
  `tests/snapshot_prompts.py`, updating `prompt_contract.json`/tests, and re-running evaluations.
- Snapshot/table prompt tests: 24 passed at audit time.

## Working rules / gotchas

- Do not start work in the old OpenCode worktrees (`calm-rocket`, `curious-panda`, `glowing-moon`,
  `stellar-river`); they are detached at older commits and do not contain `95ce326`. Use the main workspace or a
  fresh worktree created from current `main`.
- `mddoc-thesis` was previously used from the `curious-panda` worktree
  (`Payannameh_Report/mddoc-thesis`), not from `main`. Preserve/copy it to a stable location before removing that
  worktree.
- Commit messages and updates must keep `README.md` (canonical state) and the thesis numbers consistent:
  1,871 base + 2,151 table = 4,022 chunks; do not reintroduce old `1,861`/`3,491`/`1,630` claims as current.
