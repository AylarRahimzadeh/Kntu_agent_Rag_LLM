# Project Audit — KNTU Agentic RAG Thesis

**Audit date:** 2026-10-15
**Auditor role:** Senior Software Architect / Technical Lead / Codebase Auditor
**Audit type:** Read-only. No application code was modified, refactored, renamed, moved, or deleted.
**Status of this package:** COMPLETE at code level. All nine documents are written. The engine pytest suite,
the Playwright suite, and the Kaggle deployment path could **not** be executed in this environment (see
`SETUP_AND_OPERATIONS.md` §6) — that limitation is stated throughout rather than papered over.

---

## 1. What this audit covers

This audit covers the Bachelor's thesis project packaged in this repository: two codebases plus the
dataset that connects them. Paths quoted in these historical reports refer to the original authoring
workspace; in this release the same folders live at the repository root.

| Path | Role | Notes |
|---|---|---|
| `KNTU-Agentic-RAG-Chatbot-main/` | **Product layer** - FastAPI backend + React frontend ("the web app") | Contains `backend/agentic_v2/` (the thesis's conversational pipeline) |
| `Agentic-RAG-Edu-main/` | **Research engine** - retrieval / chunking / reranking / generation + evaluation harness | Consumed by the web app over HTTP |
| `thesis_hardening_roadmap (1).md` | Prior roadmap (724 lines), authored for a local coding agent | Track A = research defensibility (Phases 0–11); Track B = product/UI (Phases 12–15) |

The web app consumes the engine via `/search` and `/rerank` HTTP endpoints; generation runs on an external OpenAI-compatible server. Both READMEs state this explicitly.

**Historical note:** at audit time the code arrived as extracted archives rather than Git working copies,
so the audit could not inspect commit history. The release package is now a Git repository with this
audit and the implementation in the same tree; the original finding is retained here as provenance.

**Release note:** this audit reflects the code as of 2026-10-15. Several findings were resolved in the
final implementation and are documented in the release `TESTING.md`/`README.md`: the backend port and
Vite proxy are both 8000, the backend and `agentic_v2` now have an automated pytest suite, and the
frontend has a Playwright suite. Treat the per-finding status in these files as historical.

---

## 2. Audit documents

Documents are created incrementally. Each row states its real, current state.

| Document | Purpose | Current state |
|---|---|---|
| [`README.md`](./README.md) | This file — overview and index | ✅ Complete |
| [`IMPLEMENTATION_STATUS.md`](./IMPLEMENTATION_STATUS.md) | Feature inventory + status labels + evidence | ✅ Complete (code level) |
| [`PROJECT_SPECIFICATION.md`](./PROJECT_SPECIFICATION.md) | Vision, requirements, use cases, workflows, rules, assumptions | ✅ Complete |
| [`ARCHITECTURE.md`](./ARCHITECTURE.md) | Actual stack, modules, data models, APIs, flows, diagrams | ✅ Complete |
| [`ROADMAP_AUDIT.md`](./ROADMAP_AUDIT.md) | Prior roadmap (Phases 0–15) vs actual implementation | ✅ Complete |
| [`TECHNICAL_DEBT_AND_RISKS.md`](./TECHNICAL_DEBT_AND_RISKS.md) | 14 confirmed defects/risks, severity, evidence | ✅ Complete |
| [`SETUP_AND_OPERATIONS.md`](./SETUP_AND_OPERATIONS.md) | Setup, env var names, run/test/build commands, tested-or-not | ✅ Complete |
| [`STUDENT_MEMORY_DOC.md`](./STUDENT_MEMORY_DOC.md) | 4-layer student memory architecture, schemas, fact extraction & policy rules | ✅ Complete |
| [`OPEN_QUESTIONS.md`](./OPEN_QUESTIONS.md) | 20 unresolved questions; 3 blocking | ✅ Complete |
| `HANDOFF.md` (archived; not included) | Concise context for a fresh AI session | ✅ Complete |

Supporting raw evidence (created by focused read-only sub-audits, kept separate from the analysis):
[`evidence/frontend_evidence.md`](./evidence/frontend_evidence.md) and
[`evidence/engine_evidence.md`](./evidence/engine_evidence.md).

---

## 3. Status-label vocabulary

`IMPLEMENTATION_STATUS.md` classifies each feature with exactly one of:

**COMPLETE & VERIFIED** — implemented and confirmed working by a test/run performed during this audit.
**IMPLEMENTED BUT NOT VERIFIED** — code exists and appears complete; not executed or otherwise confirmed here.
**PARTIALLY IMPLEMENTED** — some of the described behaviour exists; the rest is missing.
**SCAFFOLDED / PLACEHOLDER** — structure/UI exists but behaviour is stubbed, mocked, or hard-coded.
**NOT IMPLEMENTED** — no code found for the described capability.
**BLOCKED** — implementation exists but cannot be exercised due to a missing dependency, secret, or external service.
**UNKNOWN** — not yet examined; no claim is made either way.

**Evidence rule.** No status claim is upgraded above `UNKNOWN` without a concrete reference (a file path with line numbers, a test file, or a command actually run during this audit). Statements that are inferred from documentation rather than code are marked as *inferred*. Per roadmap Rule R7, no test is reported as passing unless it was actually executed here.

---

## 4. Verified facts established so far

These are confirmed by direct inspection during this audit (not taken from documentation):

1. **No Git repositories exist** in the workspace. No `.git/` anywhere. → No history-based evidence is possible.
2. **No `docs/audit/DISCREPANCIES.md`** exists, although the roadmap's Phase 0 and Rule R1 mandate it. (Searched the whole tree.)
3. **The engine repo contains a committed `.venv/`** (~40,000 files) inside `Agentic-RAG-Edu-main/.venv/`, and the frontend contains `node_modules/` and `dist/`. Source trees must be read excluding these.
4. **KNTU backend has no test directory and no test files at all** — `find` for `test_*.py`, `*_test.py`, `conftest.py` under the web-app repo returned only the two frontend Playwright specs. (See `IMPLEMENTATION_STATUS.md`.)
5. **The engine repo has 28 test files** under `tests/`.
6. The engine's `requirements.txt` and a divergent `requirements.local.txt` differ by one line (`tqdm` pin) and the local file additionally adds `langchain-text-splitters>=1.1.0`.
7. `backend/config.py` seeds six demo user accounts with **hard-coded fallback passwords** (e.g. `supervisor`/`super123`) that are used when the corresponding environment variable is unset. This is a security-relevant finding pending severity assessment.
8. The KNTU backend has **no `.gitignore`-visible secret handling for `.env` contents**; a `backend/.env` file is present in the tree (contents NOT read — see §5).

---

## 5. Constraints, limitations, and what this audit will NOT do

- **Secrets are not read or reproduced.** `backend/.env` exists and was deliberately not opened. `backend/.env.example` will be read (in `SETUP_AND_OPERATIONS.md`) and only the *variable names* recorded, never values. Likewise the engine notebooks and any `.git/config` are inspected only for the *presence* of secrets, never their content.
- **No application code is modified.** The only writes performed by this audit are the Markdown files inside `project-audit/`.
- **No new roadmap is produced.** The task explicitly defers roadmap creation.
- **Documentation is not treated as evidence.** The two READMEs and `docs/**` are rich in quantitative claims (e.g. engine `Recall@5 = 0.994`, "154 tests", web-app `Recall@4 = 0.968`). These are recorded as *claims to verify*, and are only upgraded to facts when corroborated by code or an executed command.
- **Runtime verification is limited.** The engine depends on heavy GPU/PyTorch packages; the web app depends on external services (a remote RAG engine over ngrok and an OpenAI-compatible generation server). Where a test cannot be run, the document says so rather than guessing.

---

## 6. Audit limitations log (living section)

| # | Limitation | Impact |
|---|---|---|
| L1 | No Git history available (archives only) | Cannot verify R6 manifests, Phase 0 tags, "one branch per phase" (R13), or commit provenance of any file |
| L2 | Engine `.venv/` committed and shipped | Repo-size problem; also means dependency versions could be pinned by the venv rather than `requirements.txt` — needs checking |
| L3 | Frontend `node_modules/`.dist/ shipped | Same class of problem; build output `dist/` committed |
| L4 | `docs/audit/DISCREPANCIES.md` absent | Roadmap Phase 0 deliverable missing; discrepancy tracking never started |
| L5 | Subagent results from a prior session were lost | Frontend and engine deep-reads must be redone incrementally (not via subagent, per current instruction) |
| L6 | README numbers unverified | All headline metrics remain *claims* until corroborated |

---

## 7. How to read this package

Start with this file, then `IMPLEMENTATION_STATUS.md` for the feature-by-feature picture. Everywhere a document is still a placeholder it says so explicitly at the top. Nothing in this package should be read as a statement that "the project is finished" or "the project is broken" — it records exactly what was found in the code, with evidence, and flags what could not be checked.

---

*Generated as part of a read-only technical audit. No application files were altered.*