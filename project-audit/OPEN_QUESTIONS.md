# OPEN_QUESTIONS.md — Unresolved Requirements and Decisions

> Questions the code and documents cannot settle on their own. Each states **why it matters** and whether it
> **blocks** the next roadmap. No question here was answered by guessing.

**Audit date:** 2026-10-15

**Blocking key:** 🔴 blocks a new roadmap · 🟠 blocks a specific claim/deliverable · 🟢 resolvable later.

---

## A. Decisions that require the author (cannot be derived from code)

### Q-1 🔴 Is the project's contribution the **engine** (retrieval/chunking) or the **conversational layer** (agentic_v2)?
The two repos contain two distinct research contributions: the adaptive chunker + fusion (engine) and the
evidence-first pipeline (web app). Which one the thesis claims as its primary contribution determines which
parts must be audited to P0 standard. *Why it matters:* licence to descope the other axis.

### Q-2 🔴 Does the project need **real authentication**, or is the demo-header scheme an accepted, documented limitation?
Code enforces roles but verifies nothing (R-1). *Why it matters:* if the answer is "documented limitation",
R-1 becomes a paragraph; if "needs auth", it becomes a P0 security workstream.

### Q-3 🟠 Which **`agentic_v2_enabled` default** is intended — ON (code) or off (README)?
*Why it matters:* it changes what the live app does by default and what the thesis reports (R-2).

### Q-4 🟠 Which **retrieval weights are canonical** — `settings.yaml` 0.6/0.4 or the "locked" 0.5/0.5?
*Why it matters:* reproducibility of every retrieval number (R-6). Cannot be answered from code alone.

### Q-5 🟠 Was a **frozen held-out test set** ever created (roadmap R4)?
No hash file, no `analysis_plan.md`, no `--final` mechanism was found. *Why it matters:* if never created,
all reported numbers are dev-set and must be labelled as such; the roadmap's entire statistics plan depends
on this.

### Q-6 🟠 Is the **"154 tests"** figure load-bearing in the thesis text?
It is wrong (actual 214 functions / 27 files). *Why it matters:* a correction is needed in the README/thesis,
and the roadmap's Phase-15 regression guard references the stale number.

---

## B. Discrepancies needing a decision on which side is right

### Q-7 🟠 Backend **port**: README says 8000, Vite proxy says 8888. Which is current?
*Why it matters:* a shallow clone cannot be run by following the docs (R-3).
**Resolved in release:** both the docs and the Vite proxy use port 8000.

### Q-8 🟢 Roadmap Phase 8 asked for **`corpus/PROVENANCE.md`**; the artifact lives at **`docs/audit/corpus_provenance.md`**.
Is the location change intentional/acceptable? *Why it matters:* deliverable traceability only.

### Q-9 🟠 **D3/D4 decision docs** (`D3_chunking.md`, `D4_fusion.md`) are referenced by the roadmap but absent;
only `D5_agentic.md` exists. Were D3/D4 decisions made informally? *Why it matters:* chunking and fusion are
the two P0 research gates; the roadmap treats their decisions as prerequisites.

### Q-10 🟠 **Motion**: roadmap 12.4 mandates Framer Motion; the code is deliberately CSS-only with no animation
library (`design/motion.js:1-2`). Which is the intended requirement? *Why it matters:* roadmap Rule R16 and
an explicit acceptance criterion.

### Q-11 🟢 **Vazirmatn font files** are absent (only an `@font-face` slot). Was self-hosting completed or
deferred? *Why it matters:* minor; affects the "self-hosted font" acceptance item.

---

## C. Things that could not be verified in this environment

### Q-12 🟠 Do the engine's **214 tests still pass**?
Could not run (no pytest; installs blocked; committed `.venv` is a Windows venv). `.pytest_cache` shows a
*prior* clean run with `lastfailed={}`. *Why it matters:* the roadmap's Phase-15 guard and R15 depend on it.

### Q-13 🟠 Do the **Playwright specs pass**, and against what?
They require a live backend (no route stubbing) and contain selector drift. *Why it matters:* the UI docs
claim "Verified/PASS" on their strength (R-7).

### Q-14 🟠 Are the **engine README's @5 metrics** (Recall@5 = 0.994, nDCG@5 = 0.930) reproducible from the
committed artifacts? Only one result file is committed. *Why it matters:* those are the engine's headline
numbers.

### Q-15 🟢 Do the **Kaggle notebooks leak secrets** (roadmap Phase 7 flagged `GEN_API_KEY` print, a GitHub PAT in
`.git/config`, a wrong-path delete)? Not inspected for leaks here to honour the no-secrets rule, and there is
no `.git` to check.

---

## D. Product/behaviour questions worth deciding before any new roadmap

### Q-16 🟠 What is the **intended behaviour of `agent_mode="multi"`**?
The stable pipeline synthesizes a plausible `agent_steps` trace when the engine doesn't supply one
(`rag_service._agent_steps:186-197`) — i.e. the "multi-agent" view can be **cosmetic**. Is that acceptable,
or should `multi` be removed/real? *Why it matters:* the same honesty standard that D5 applied to "agentic"
applies here.

### Q-17 🟢 Should the **admin analytics demo-fallback series** (R-9) be visible as "demo data" in the UI?
*Why it matters:* a defense screenshot could be mistaken for real usage.

### Q-18 🟢 Should **duplicate regulation handling** exist in the ingestion wizard?
The roadmap's Phase-14 acceptance names it; no duplicate-detection logic was found.

---

## E. Scope questions the roadmap already half-answered

### Q-19 🟢 Are the **graph interfaces** (`BaseGraphStore`/`BaseGraphBuilder`) planned or abandoned?
Three interfaces have no implementation. *Why it matters:* architecture narrative accuracy.

### Q-20 🟢 Is the **B5 LlamaIndex baseline** (roadmap Phase 3, P2) still wanted?
It is the heaviest outstanding P0-adjacent item and is absent from the repo.

---

## Summary — the questions to answer first

The three that most shape a new roadmap:

1. **Q-1** — which contribution is the thesis's core.
2. **Q-2** — whether authentication is a real requirement.
3. **Q-5** — whether a frozen test set exists or must be created.

Until Q-1 and Q-5 are settled, any roadmap will either over-invest in one axis or build a statistics plan on
a split that may not exist. Q-2 determines whether a security workstream is in or out of scope.

---

*No question was resolved by assumption. Answers should be recorded back into this file and, where they
change a claim, into `ROADMAP_AUDIT.md`. No application files were modified.*