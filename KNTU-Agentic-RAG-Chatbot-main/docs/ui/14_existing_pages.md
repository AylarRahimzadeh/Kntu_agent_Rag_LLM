# Existing Pages Audit & Integration Architecture (Phase 14.1)

**Date:** 2026-10-12  
**Context:** Regulation Ingestion Wizard (Track B, Phase 14)  
**Acceptance Source:** `thesis_hardening_roadmap (1).md` § 14.1

---

## 1. Inspection of the Two Existing Pages

### Page A: PDF-to-Markdown Converter
- **Original Source:** Prototyped in `D:\Thesis\MVP` and verified in earlier iterations.
- **Conversion Runtime:** PDF text extraction and structural Markdown conversion.
- **Inputs & Outputs:** Input: PDF file (`.pdf`); Output: UTF-8 structured Markdown with front-matter and hierarchical headings (`#` through `####`), along with extraction metadata (`page_count`, `char_count`, `headings_count`).
- **Dependencies:** `pypdf` on Python backend for local, offline, deterministic PDF text stream extraction.

### Page B: Structure & Hierarchy Tree Viewer
- **Original Source:** Prototyped as `persian-rag-debugger` (standalone Netlify demo hosted at `persian-markdown-rag-debugger-kntu.netlify.app`).
- **Modes:** 
  1. *Parse mode:* Visual collapsible hierarchy tree representing `LegalNode` taxonomy (`Document` H1 down to `Item` H8) with breadcrumb paths and direct content inspector.
  2. *Chunks mode:* Chunk manifest with rule attribution (`normal`, `merge`, `split`) and token budget visualization.
- **Dependencies:** React / Tailwind.

---

## 2. Integration Architecture Decision: Option A (Component Import)

Per the roadmap recommendation:
> **Default (A): bring them into the main frontend as components under `frontend/src/features/ingestion/`, with a clear contract: `<ConverterStep onConverted({markdown, meta, rawMarkdown})>` and `<StructureReviewStep markdown preview onApprove() onBack()>`. No iframe and no runtime dependency on the Netlify deployment, because an external dependency can break during the defense.**

### Rationale:
1. **Defense Reliability:** An external iframe relying on a public Netlify URL can fail offline or suffer network latency during the thesis presentation. Bringing the components directly into `frontend/src/features/ingestion/` makes the entire application 100% self-contained and offline-capable.
2. **Theme and State Integration:** Native components cleanly inherit the application's design tokens (`tokens.css`), dark mode (`ThemeContext`), and motion utilities (`MotionCard`, `Stepper`).
3. **Parity & Accuracy:** The backend generates structural previews directly using the project's canonical heading taxonomy and law constraints, ensuring that what the officer approves in Step 2 is identically what the retrieval engine indexes in Step 3.

---

## 3. Component and Route Mapping

| Component | Role | File Path |
|---|---|---|
| `IngestionIntroPage` | Step explanation, input guidelines, start CTA | `frontend/src/pages/admin/IngestionIntroPage.jsx` |
| `IngestionWizardPage` | Wizard shell, state machine, job resume | `frontend/src/features/ingestion/IngestionWizardPage.jsx` |
| `ConverterStep` | PDF drop zone, magic bytes check, conversion stats | `frontend/src/features/ingestion/ConverterStep.jsx` |
| `StructureReviewStep`| Tree viewer, note (تبصره) badges, warnings, editor | `frontend/src/features/ingestion/StructureReviewStep.jsx` |
| `PublishStep` | Indexing status polling, summary, links | `frontend/src/features/ingestion/PublishStep.jsx` |
