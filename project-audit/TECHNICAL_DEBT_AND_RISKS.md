# TECHNICAL_DEBT_AND_RISKS.md — Confirmed Defects, Risks, and Debt

> **Read-only audit.** Nothing here was fixed. Each item gives evidence, impact, and a *recommended
> investigation* (not a fix). Severity is judged for a **2–5 user research prototype under thesis
> supervision**, with a separate note when the item would block any real deployment.

**Audit date:** 2026-10-15
**Verification:** items are marked **VERIFIED** (read directly in code, cited) or **INFERRED**.

---

## Severity key
- **Critical** — breaks correctness/security in a way that invalidates a claim or exposes data.
- **High** — will bite during defense/demo or corrupt an evaluation.
- **Medium** — real defect, limited blast radius.
- **Low** — cosmetic / hygiene / stale text.

---

## R-1 — Authentication is a spoofable demo header; passwords stored in plaintext — **Critical (security)** — VERIFIED

**Evidence.**
- `POST /auth/login` returns a hard-coded literal `token="demo-token"`; no JWT, session, expiry, or
  signature (`backend/routers/auth.py:22`). The same fixed token is returned by `/auth/me`
  (`auth.py:33`).
- Every protected route authorizes via the `X-Demo-User` header, which is resolved to a user profile
  with **no verification** (`backend/services/auth_service.py:17-20`). A caller who sends
  `X-Demo-User: supervisor` is treated as the super-admin.
- Passwords are stored **in plaintext** in `users_state.json` and compared with `==`
  (`backend/services/users_service.py:82-86`, `:128`).
- Six demo accounts have **hard-coded fallback passwords** committed in `config.py` (`config.py:42-106`),
  and the README publishes them (`README.md:242-246`). `backend/.env.example` exposes the
  `DEMO_PASSWORD_*` names.

**Impact.** No real access control. Role separation (student vs faculty-admin vs super) is enforced but
trivially bypassed by header spoofing. Any deployment beyond a trusted demo leaks/mutates all data.
Consistent with the project's stated "research prototype" framing, but must never be described as
"authenticated".

**Recommended investigation.** Decide whether the thesis needs real auth at all; if not, document the
header scheme explicitly as a known limitation and rename the token to something honest (e.g.
`demo-session`). If yes, scope a Phase-0 security item: hashed passwords (bcrypt/argon2) + signed tokens.
Do not treat this as a code bug to patch ad hoc.

---

## R-2 — The "agentic_v2 default" claim contradicts the code — **Medium (doc/code mismatch)** — VERIFIED

**Evidence.** The web-app README states the `agentic_v2_enabled` feature flag defaults **off**
(`README.md`, feature-flag line). In code, the flag defaults **on**: `DEFAULT_RAG_SETTINGS["agentic_v2_enabled"] = True`
(`config.py:145`), `RagSettings.agentic_v2_enabled: bool = True` (`schemas.py:151`), and
`_agentic_v2_enabled()` returns `True` when the settings key is absent (`services/rag_service.py:362-364`).

**Impact.** A reader of the thesis may believe the live app runs the "stable" pipeline by default when in
fact it runs the evidence-first pipeline. This is exactly the kind of claim the roadmap's Rule R1 exists
to catch.

**Recommended investigation.** Confirm which default is intended and correct whichever artifact is wrong.
Note the AGENTIC_V2 env var still overrides (`rag_service.py:358-360`).

---

## R-3 — Documented backend port (8000) ≠ frontend proxy target (8888) - **High (setup)** - VERIFIED - RESOLVED IN RELEASE (port 8000)

**Evidence.** `README.md:187` says `python -m uvicorn main:app --reload --port 8000`; the Vite proxy
forwards `/api` to `http://localhost:8888` (`frontend/vite.config.js:7-12`). Nothing in the backend code
pins 8888.

**Impact.** A fresh setup following the README yields a frontend that proxies to a dead port — every
API call fails, which looks like "backend broken".

**Recommended investigation.** Determine the intended port and align README + proxy. (8888 appears in no
backend file; 8000 is the README's only mention.)

---

## R-4 — Backend and frontend have no automated tests - **High (verification gap)** - VERIFIED - PARTIALLY RESOLVED IN RELEASE (backend pytest + Playwright suites)

**Evidence.** The web-app repo contains **zero** backend test files (`find` for `test_*.py`,
`conftest.py` → none) and only two Playwright specs. No unit-test runner is configured
(`frontend/package.json:6-11`). Yet the injected `agentic_v2/` pipeline carries real logic (fusion,
citation filtering, renumbering) with **no unit tests of its own** — the eval harnesses exercise it
end-to-end only.

**Impact.** The most algorithmically interesting, thesis-bearing code (Anchored Cross-Reranking, citation
post-processing) is unprotected. Regressions would be caught only by re-running the eval suite, which
needs the Kaggle stack. The engine repo, by contrast, has 214 test functions — the asymmetry is stark.

**Recommended investigation.** Identify which `agentic_v2` functions are pure and offline-testable
(`fusion.anchored_select`, `fusion.rrf_select`, `policy_prompt.cited_indices`/`renumber_citations`,
`guard` logic) — these are cheap, high-value unit-test targets. Do not write them yet.

---

## R-5 — The engine README's test counts are stale — **Low/Medium (claim accuracy)** — VERIFIED

**Evidence.** Both engine READMEs claim "154 automated tests across 20 files" (`README.md:162,257`).
The tree contains **27** `test_*.py` files with **214** `def test_` functions (counted this audit), and
the committed `.pytest_cache/v/cache/nodeids` also lists **214** nodes. Neither 154 nor 20 matches.

**Impact.** A thesis figure ("154 tests") is wrong on both counts. Rule R7 forbids unbacked numbers.

**Recommended investigation.** Recount from a real `pytest --collect-only` during Phase 0 and update the
README/thesis. Note `tests/test_ingestion.py` contains **0** test functions (it is a `main()` demo
script) — decide whether it belongs under `tests/`.

---

## R-6 — Retrieval weights diverge between the engine config and the "locked" value elsewhere — **Medium (research validity)** — INFERRED

**Evidence.** `config/settings.yaml` sets `retrieval.dense_weight: 0.6`, `sparse_weight: 0.4`
(`config/settings.yaml:120-121`). The web app's default and the settings UI use **0.5/0.5** ("hybrid-55 —
the Phase-1 LOCKED finding", `config.py:130-133`), and the engine's own `serving/app.py` and
`model_sweep.py` hard-code 0.5/0.5. So the *engine default* (0.6/0.4) differs from the *locked* value
(0.5/0.5) used in the reported sweeps.

**Impact.** A run that relies on `settings.yaml` defaults could silently use different fusion weights than
the numbers reported in the thesis. This is the classic "one variable changed" (Rule R3) trap.

**Recommended investigation.** Establish which weights are canonical for the reported results, and whether
the engine's default collection is indexed with the intended configuration. Reconcile `settings.yaml`
with the "locked" claim.

---

## R-7 — E2E specs contain selector/text drift and would likely fail — **Medium** — VERIFIED

**Evidence (from `evidence/frontend_evidence.md` §7).** The Playwright specs assert strings that the
current components no longer render, e.g. `e2e_acceptance.spec.js:51` expects
"بارگذاری و پردازش هوشمند آییننامه" but `IngestionIntroPage` renders "بارگذاری و الحاق آییننامه";
`:107` expects `aria-label="پیشرفت مراحل"` but `Stepper` sets `aria-label="مراحل پیشرفت"`; and
`landing_flow.spec.js:102` clicks "خروج از حساب" while `NavDrawer` renders "خروج از سیستم". No
`page.route` interception exists, so every spec needs the live backend.

**Impact.** The e2e suite is documented as Phase 13/15 acceptance evidence, but as written it can't pass.
Any claim that "the landing flow/acceptance suite is verified" (see `docs/ui/13_landing_flow.md`,
`15_a11y.md`) rests on specs that would currently fail. This directly corroborates the roadmap's
skepticism about doc-based status.

**Recommended investigation.** Re-run `npm run test:e2e` against a stub engine and triage each drift; treat
the docs' "Verified/PASS" statements as unproven until then.

---

## R-8 — `ConfirmDialog` prop mismatch breaks the structure-review cancel button — **Medium (defect)** — VERIFIED

**Evidence.** `StructureReviewStep.jsx:405-413` passes `confirmText`, `cancelText`, `variant`, `onCancel`
to `ConfirmDialog`, but the component accepts only `confirmLabel`/`cancelLabel`/`danger`/`onClose`
(`components/ui/ConfirmDialog.jsx:4-14`). The cancel button's handler resolves to `undefined`.

**Impact.** A real, user-visible bug in the Phase-14 ingestion wizard: the confirm dialog can't be
cancelled via its Cancel button (X/overlay dismissal still works).

**Recommended investigation.** Confirm in a browser and align the prop names.

---

## R-9 — Analytics falls back to fabricated demo series — **Medium (claim integrity)** — VERIFIED

**Evidence.** `services/analytics_service.py:12-25` defines `_DEMO_QUESTIONS_OVER_TIME` and
`_DEMO_TOP_QUESTIONS` used "when the DB has no real activity yet", so the dashboard charts look populated
before real traffic. The live DB currently has only 3 sessions / 6 messages.

**Impact.** Admin analytics can show numbers that did not come from user activity. If a thesis or defense
screenshot cites these charts as evidence of usage, that is misleading. This is a deliberate demo device,
but it must be labelled.

**Recommended investigation.** Confirm how the UI distinguishes demo vs real data (the current frontend
does not appear to flag it), and ensure no reported metric depends on the fallback series.

---

## R-10 — Committed vendored dependency trees — **Medium (hygiene)** — VERIFIED

**Evidence.** `Agentic-RAG-Edu-main/.venv/` is committed (~40,235 files); the frontend ships
`node_modules/` and `dist/`. `.gitignore` files exist but the trees are present in the delivered archive
(no `.git` to confirm what is actually tracked).

**Impact.** Bloats the delivered artifact; risk of a stale/forked dependency (e.g. the committed engine
`.venv` is a **Windows** venv, unusable on the Linux/Kaggle target). Also makes audits slower.

**Recommended investigation.** Confirm what the repository actually tracks (needs Git access that is not
available here) and exclude `.venv/`, `node_modules/`, `dist/` from the deliverable.

---

## R-11 — No Git history available for the audit — **High (traceability)** — VERIFIED

**Evidence.** No `.git/` directory exists anywhere in the workspace.

**Impact.** The roadmap's Phase 0 deliverables (Rule R6 reproducibility manifests with commit hashes,
`thesis-baseline-v0` tags, R13 one-branch-per-phase hygiene) cannot be satisfied or verified. Claims can't
be tied to a revision; regressions can't be bisected. This is a *condition of the delivered artifact*, not
a code defect.

**Recommended investigation.** If the real repos have history elsewhere, re-run the audit against a Git
clone so evidence can cite commits. Otherwise record the missing history as an explicit limitation.

---

## R-12 — Engine `requirements.local.txt` header under-reports its own diff — **Low** — VERIFIED

**Evidence.** The file's header says "Diff vs requirements.txt: ONE line only — tqdm bumped"
(`requirements.local.txt:3`), but the actual diff adds `langchain-text-splitters>=1.1.0` **and** bumps
tqdm. Two changes, not one. The comment also states pins are unfrozen "until Phase 0.2".

**Impact.** Minor, but it is exactly the kind of small inaccuracy that erodes trust in the docs; also
implies Phase 0 is not complete.

---

## R-13 — Engine interfaces with no implementation (dead contracts) — **Low (scaffolding)** — VERIFIED

**Evidence.** `BaseGraphStore`, `BaseGraphBuilder`, and `BaseDocumentLoader` (in `core/interfaces/`) have
**no concrete implementation** anywhere in `modules/`. `SemanticChunker`, `OpenAIEmbedder`, and
`FAISSStore` are full stubs (`raise NotImplementedError`).

**Impact.** The graph-based retrieval implied by these interfaces does not exist; the project is
chunk/hybrid/rerank, not graph-RAG. Harmless if documented as out-of-scope; misleading if the interface
list is read as a feature list.

**Recommended investigation.** Confirm the intended scope and either document these as deferred or remove
them from any "architecture" narrative.

---

## R-14 — Fallback/mock behaviour can mask real failures in evaluation — **Medium (research validity)** — VERIFIED

**Evidence.** The web app degrades to a keyword mock or an offline notice on any remote failure
(`services/rag_service.py:388-402`, `agentic_v2/pipeline.py:332-351,377-394`). The system *does* mark mock
turns (`mock: True`) and has an eval guard (R8) that aborts if the real stack is absent
(`agentic_v2/guard.py`). But the mock responder is keyword-matched and **returns canned regulation text**
(`rag_service.py:38-170`), so a mis-read run that measures it could produce plausible-looking output.

**Impact.** If an evaluation forgets the guard, numbers measure a fake. The guard exists and is correct, so
risk is reduced — but the guard is only as good as its being invoked by every entry point.

**Recommended investigation.** Verify every evaluation entry point calls `assert_real_stack` first, and
that `mock`/`offline` turns are refused in scoring.

---

## Summary table

| ID | Title | Severity | Verified? |
|---|---|---|---|
| R-1 | Spoofable demo-header auth + plaintext passwords | Critical (security) | VERIFIED |
| R-2 | `agentic_v2` default contradicts README | Medium | VERIFIED |
| R-3 | Backend port 8000 vs proxy 8888 | High | VERIFIED |
| R-4 | No backend/frontend automated tests | High | VERIFIED |
| R-5 | Engine README test counts stale (154/20 vs 214/27) | Low–Medium | VERIFIED |
| R-6 | Retrieval weights diverge (0.6/0.4 vs locked 0.5/0.5) | Medium | INFERRED |
| R-7 | E2E specs have selector drift; need live backend | Medium | VERIFIED |
| R-8 | `ConfirmDialog` prop mismatch breaks cancel button | Medium | VERIFIED |
| R-9 | Analytics falls back to fabricated demo series | Medium | VERIFIED |
| R-10 | Vendored `.venv/`, `node_modules/`, `dist/` committed | Medium | VERIFIED |
| R-11 | No Git history available | High (traceability) | VERIFIED |
| R-12 | `requirements.local.txt` header under-reports diff | Low | VERIFIED |
| R-13 | Dead engine interfaces / stubs | Low | VERIFIED |
| R-14 | Mock fallback could mask failures without the guard | Medium | VERIFIED |

---

*No defect was fixed. Severities are relative to a supervised research prototype; R-1 and R-11 are the
two items that most constrain what the project may claim about itself. No application files were modified.*