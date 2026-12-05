# ROADMAP_AUDIT.md — Prior Roadmap vs. Actual Implementation

> **Roadmap audited:** `thesis_hardening_roadmap (1).md` (724 lines), authored for a local coding agent to
> harden the thesis. It defines **Track A** (Phases 0–11, research defensibility) and **Track B**
> (Phases 12–15, product/UI), plus 16 operating rules R1–R16.
> **Method:** each phase's required deliverables were checked against the actual repositories. Status uses
> the vocabulary from `IMPLEMENTATION_STATUS.md`. Nothing was implemented by this audit.

**Audit date:** 2026-10-15

---

## 0. How to read this

The roadmap opens by admitting its own epistemic status: it was written from the two READMEs, two Kaggle
notebooks, and a **paraphrase** of an external critique — *"the source code, datasets, and thesis chapters
were not seen"* — and states that *"every statement below about how the code behaves is a hypothesis until
Phase 0 confirms it."* An audit is therefore exactly the right instrument, and the roadmap's own Rule R1
("README text is not evidence of code behavior") is what this document applies.

**Bottom line:** Track A is **largely not done** — only a handful of its artifacts exist, and the freeze
that everything else depends on (Phase 0) is absent. Track B is **substantially done in code** (landing
page, design system, ingestion wizard all exist), but its acceptance evidence is unverified. This inverts
the roadmap's own priority ordering.

---

## 1. Cross-cutting prerequisite: the Phase-0 freeze (absent)

Nearly every Phase 0 deliverable that would make the rest verifiable is **missing**:

| Phase 0 deliverable | Status | Evidence |
|---|---|---|
| `docs/audit/00_codebase_map.md` | **NOT IMPLEMENTED** | not found in either repo |
| `docs/audit/DISCREPANCIES.md` | **NOT IMPLEMENTED** | absent (searched whole tree) |
| `thesis-baseline-v0` tags on both repos | **BLOCKED** | no `.git/` exists anywhere (R-11) |
| `requirements.lock` / `pip freeze` hash | **NOT IMPLEMENTED** | only `requirements.txt` + `requirements.local.txt` |
| GGUF filename + quantization recorded | **PARTIAL** | README/runbook name `gemma-4-e4b` Q4_K_M; not a manifest field |
| Per-question results files for the reproduced evals | **PARTIAL** | `experiments/phase0/` exists with 4 runs, but see §3 — they are *migrator output*, not a fresh reproduction |
| Fallback guard (R8) | **DONE** | `backend/agentic_v2/guard.py` implements it |

**Consequence:** the roadmap's own premise ("hypothesis until Phase 0 confirms") still holds. This audit is,
in effect, performing part of Phase 0 after the fact — and it confirms several hypotheses and refutes
several README claims (see §5).

---

## 2. Track A — research defensibility (Phases 0–11)

| Phase | Priority | Required deliverable(s) | Actual status | Evidence |
|---|---|---|---|---|
| **0** Audit/intake/reproduce | P0 | codebase map, DISCREPANCIES, freeze tags, reproduce evals | **NOT DONE** (see §1) | no map/DISCREPANCIES; no git |
| **1** Dataset audit & hardening | P0 | `data/audit/dataset_audit.csv` + report; frozen test split; new test/challenge/unanswerable sets; second annotator (κ); DATASET_CARD | **NOT DONE** | datasets exist (`gold_qa.jsonl` 62, `multiturn_gold.jsonl` 36, `gold_qa_500.jsonl` 500) but no audit CSV, no frozen-test hash file, no DATASET_CARD found |
| **2** Statistical protocol | P0 | `analysis_plan.md`; `evaluation/stats/` with known-answer tests (bootstrap, Wilcoxon, McNemar, Holm, effect sizes); CLI | **LARGELY DONE** | `evaluation/stats/compare.py` implements bootstrap (incl. cluster), Wilcoxon, exact McNemar, Wilson, Cohen d_z, WTL, Holm; `test_stats.py` has 24 tests; `python -m evaluation.stats` CLI exists. This audit spot-ran several functions successfully. *Gap:* `analysis_plan.md` not found; pre-registration therefore unverifiable |
| **3** Chunking baselines & ablation | P0 | `chunker_spec.md` from code; baselines B1–B5; law ablation; token/overlap sweep; D3 decision | **PARTIAL** | `docs/chunker_spec.md` exists (381 lines); baselines exist as concrete chunkers; law-ablation subclasses exist; `test_adaptive_law_ablation.py`. *Gap:* `docs/decisions/D3_chunking.md` **not found** |
| **4** Fusion & history experiment | P0 (main axis) | S0–S5 systems; α/ε/κ/window sweeps; condensation audit; D4 decision | **PARTIAL** | `evaluation/fusion_systems.py` implements S0–S5; `docs/fusion_systems_spec.md` exists; `test_fusion_systems.py`. *Gaps:* `D4_fusion.md` **not found**; sweep *results* not committed; the α/ε/κ grids are described but not evidenced as run |
| **5** "Agentic" claim | P1(5A)/P2(5B) | D5 decision table; text-only rename | **DONE (5A)** | `docs/decisions/D5_agentic.md` answers the 4 questions "No" and renames the layer; README carries the terminology note |
| **6** Generation claims & judge | P0(6.1)/P1 | rescope 97.9% with CI; runtime matrix; judge validation; abstention re-measure; variance runs | **PARTIAL** | `docs/generation_runtime_matrix.md` exists (11-variant table + CIs incl. the paired diff); README carries CIs. *Gaps:* judge validation (%,κ), run-to-run variance ×3, and the 13-variant tiering are not evidenced as performed |
| **7** Prototype deployment | P1 | relabel as prototype; load test; `failure_modes.md`; mock banner + `mock:true`; fix notebook secret leaks; pin deps | **PARTIAL/DONE** | README relabels (prototype, 1–5 users) ✓; `mock:true` + UI banner implemented ✓ (`schemas.py:110`, `chat.py:102`); `docs/failure_modes.md` exists ✓. *Gaps:* `tools/loadtest.py` **not found**; secret-leak fixes (notebook `GEN_API_KEY` print, PAT in `.git/config`, wrong-path delete) **not verifiable** — no `.git`, and notebooks not inspected for leaks here; deps not locked |
| **8** Corpus provenance | P1(8.1)/P2 | `corpus/PROVENANCE.md` (9 docs); unseen-document test | **PARTIAL** | provenance exists but at a **different path**: `docs/audit/corpus_provenance.md` (roadmap asked for `corpus/PROVENANCE.md`). Unseen-document test not evidenced |
| **9** Usability pilot | P1 | `usability/` kit (protocol, task cards, SUS, CSV, notebook) | **NOT DONE** | no `usability/` directory found |
| **10** Memory/isolation/cache | P1/P3 | `10_memory_cache.md`; isolation tests (403/404, no cross-user leak); history window | **PARTIAL** | isolation: `_owned_session` enforces per-user ownership (404 on foreign sessions, `chat.py:51-55`) — implemented but **not tested**; history window = `BUFFER_MESSAGES=6` (`pipeline.py:51`). *Gaps:* no `10_memory_cache.md`; no isolation test file |
| **11** Claims reconciliation | P0 | `claims_register.md`; README rewrites; `threats_to_validity.md`; `docs/REPRODUCE.md` | **PARTIAL** | READMEs *have* been rescoped (CIs added, prototype relabelled, terminology fixed). *Gaps:* `claims_register.md`, `threats_to_validity.md`, `docs/REPRODUCE.md` **not found** |

---

## 3. The `experiments/phase0/` artifacts — what they actually are

The roadmap requires Phase 0 to *reproduce* the engine's evals and emit per-question files. Four run
directories exist, but they were produced by **`evaluation/stats/migrate.py`** (a schema migrator), all
with `created_at` **2026-10-12**, and they contain **no random seed field**:

| Run | Source | Records | Note |
|---|---|---|---|
| `adaptive__parsbert__hybrid__safora` | `evaluation/results/adaptive__parsbert__hybrid__safora.json` | 62 (57 scored) | the one committed retrieval result |
| `agentic-single-dev` | `backend/agentic_v2/noregression_report.json` | 62 | Recall@4 = 0.9678 |
| `agentic-multi-dev` | `backend/agentic_v2/multiturn_report.json` | 36 | Recall@4 = 0.9355 |
| `agentic-behavioral-dev` | `backend/agentic_v2/report.json` | 70 (63 PASS) | no metric block |

So Phase 0's *artifact schema* was built, and the existing numbers were migrated into it — but there is no
evidence of a **fresh reproduction** (with committed seeds and manifests per R6). The numbers themselves
were independently confirmed by this audit to exist and agree with the READMEs (see §5).

---

## 4. Track B — product & UI (Phases 12–15)

Track B demanded: design system + app shell, landing/sign-in, the ingestion wizard, and product QA. The
code for all four exists. The documentation claims them "Completed"/"Verified".

| Phase | Required | Actual status | Evidence |
|---|---|---|---|
| **12** Design system & app shell | `00_ui_audit.md`; palette by H11; CSS vars + grep CI; contrast ≥4.5:1; self-hosted font; RTL logical utilities; hamburger; motion; `/dev/styleguide` | **DONE (code) / PARTIAL (evidence)** | `docs/ui/00_ui_audit.md` ✓; `tokens.css` + Tailwind palette ✓; `check-no-hardcoded-colors.mjs` ✓ (**ran & passed** this audit); contrast script ✓ (**ran & passed**, 8/8); hamburger/NavDrawer ✓; `/dev/styleguide` exists but **not linked from nav** (App.jsx:105). *Discrepancy:* roadmap 12.4 mandates **Framer Motion**, but the motion system is **CSS-only** with no animation library (`design/motion.js:1-2`) — a direct conflict with R16. Font: `@font-face` slot exists but the **woff2 files are absent** (`src/assets/fonts/` holds only a README) → falls back to system fonts |
| **13** Landing & sign-in | `/` landing; `/login`; role redirects; `?next=`; Login button top-right; copy; `VITE_DEMO_MODE`; landing Playwright | **DONE (code) / claim-unverified** | `LandingPage`, `LoginPage`, redirects, `?next=` ✓ (`App.jsx:42-49`); `VITE_DEMO_MODE` gates quick-login ✓; `e2e/landing_flow.spec.js` (6 tests) exists ✓. `docs/ui/13_landing_flow.md` claims all 6 "Verified" — but the specs **would currently fail** (§5) |
| **14** Ingestion wizard | `14_existing_pages.md`; components under `features/ingestion/`; `/officer/ingest`; `ingestion_jobs` table + endpoints; stepper; 3 steps; atomic indexing; duplicate handling; parity test | **DONE (code) / PARTIAL** | All 4 wizard components ✓; 7 `/api/ingestion/` endpoints ✓; `IngestionJob` model with full status flow ✓; stepper ✓; convert→review→approve wired ✓; atomic publish ✓; `14_existing_pages.md` ✓. *Gaps:* `cancelJob` defined but never called; `ConfirmDialog` prop bug (R-8); **preview-vs-index parity test not found**; duplicate handling not evidenced |
| **15** Product QA & demo | Playwright E2E vs stub engine; regression guard (154 tests + dev numbers reproduce); `corpus/PROVENANCE.md` wording; demo script; a11y doc | **PARTIAL** | `e2e_acceptance.spec.js` (4 tests) ✓; `15_demo_script.md` ✓; `15_a11y.md` ✓. *Gaps:* E2E **does not use a stub engine** — no `page.route` interception, so specs need the live backend, contradicting "vs stub engine"; the "154 tests" regression guard is against a **stale count** (actual 214 — R-5); provenance path differs (§8) |

---

## 5. README claims vs. evidence

The roadmap requires every surviving claim to be backed by a per-question file. This audit checked the
headline numbers:

| Claim (README) | Verdict | Evidence |
|---|---|---|
| Web-app behavioral **63/70 (90%)** | **SUPPORTED** | `agentic_v2/report.json` = 70 entries, `PASS=63/FAIL=7` (parsed this audit) |
| Web-app single-turn **Recall@4 = 0.968 on 62 q** | **SUPPORTED** | `noregression_report.json`: n_total 62, n_scored 57, recall@4 0.9678 |
| Web-app multi-turn **Recall@4 = 0.9355 on 36 dialogues** | **SUPPORTED** | `multiturn_report.json`: n_total 36, recall@4 0.9355 |
| Engine **Recall@5 = 0.994, nDCG@5 = 0.930** | **PARTIAL / not fully checkable** | only one committed result file exists (`evaluation/results/adaptive__parsbert__hybrid__safora.json`), whose header shows `ks:[1,3,5,10]`, `recall_node@10 = 0.9795`. The @5 numbers are quoted in README but the matching file for every variant is not present |
| Engine **"154 tests across 20 files"** | **REFUTED** | 27 test files / 214 test functions counted; `.pytest_cache` lists 214 nodes (R-5) |
| Engine **97.9% ratio** | **RESCOPED, now modestly supported** | `docs/generation_runtime_matrix.md` carries the paired diff 0.021 [0.001,0.041] and the ratio CI |
| `agentic_v2_enabled` **default off** | **REFUTED** | defaults **on** in `config.py:145` and `schemas.py:151` (R-2) |
| Docs claim landing/a11y flows **"Verified/PASS"** | **UNVERIFIED** | specs exist but have selector drift and weren't run here (R-7) |

---

## 6. Completed / partial / missing / blocked / over-scoped — roll-up

**Completed with evidence:** R8 fallback guard (Phase 0 partial); statistics module (Phase 2, largely);
D5 "agentic" decision (Phase 5A); prototype relabel + mock flagging (Phase 7); README rescoping/CI additions
(Phase 11 partial); Track B code for design system, landing/sign-in, and the ingestion wizard.

**Partial:** Phases 3, 4, 6, 8, 10, 11, 12, 14, 15 — artifacts or code exist but a named deliverable
(D3/D4 decision docs, parity test, judge validation, seeds, load test, claims register) is missing.

**Missing entirely:** Phase 0 codebase map + `DISCREPANCIES.md`; Phase 1 dataset audit + frozen test split;
Phase 2 `analysis_plan.md` (pre-registration); Phase 9 usability kit; Phase 10 `10_memory_cache.md` +
isolation tests; Phase 11 `claims_register.md` / `threats_to_validity.md` / `REPRODUCE.md`.

**Blocked:** anything requiring Git provenance (freeze tags, R6 manifests with commit hashes, R13 branch
hygiene) — no `.git` exists (R-11).

**Over-scoped (relative to a 2–5 user prototype):** the roadmap's own §3 already rescoped several (300-question
set → 60; 50-user SUS study → 3–5 users). Two items still look heavy for the stated scope: the full
B5 LlamaIndex baseline (P2, isolated venv) and the 5B "bounded corrective loop" (P2) — both optional and both
absent from the code.

**Duplicated:** the roadmap's Phase 8 `corpus/PROVENANCE.md` and the existing
`docs/audit/corpus_provenance.md` are the same artifact at different paths; likewise the roadmap's "Phase 0/1/2/3"
labels collide with the *engine README's own* evaluation "Phase 1/2/3" sections (different meanings).

**Unverifiable here:** Kaggle/ngrok deployment behaviour, load-test results, the external critique (never
seen — only a paraphrase), and the thesis chapters.

---

## 7. Supported explanations for delays/deviations

The evidence supports several benign explanations, offered here without asserting them:

1. **Track B was prioritised over Track A** — the author's ordered product features (landing, wizard, design
   system) are the most complete parts of the code, while the P0 research phases (dataset audit, frozen
   test set, pre-registration) are the least.
2. **Artifact-schema work was substituted for reproduction** — `migrate.py` built the Phase-0 file formats
   and migrated existing numbers, which is progress *toward* reproducibility but not the reproduction itself.
3. **The natural-agent claim was corrected rather than tested** — D5 resolves the terminology critique by
   argument (with `file:line` evidence), which is legitimate under R11/5A.
4. **Acceptance docs were written ahead of the acceptance runs** — the UI docs claim "Verified" but the e2e
   specs can't currently pass; this is classic documentation-ahead-of-evidence, which R1 anticipated.

---

## 8. What this audit did NOT do

It did **not** create a new roadmap (per instruction). It did **not** implement or fix any roadmap item. It
did **not** run the frozen-test machinery, because none exists. The cleanest follow-on is to treat this
package as the Phase-0 intake the roadmap never received — see `OPEN_QUESTIONS.md` for the
specific decisions that now block a new roadmap.

---

*No roadmap item was implemented. Every status above cites code or an artifact. No application files were
modified.*