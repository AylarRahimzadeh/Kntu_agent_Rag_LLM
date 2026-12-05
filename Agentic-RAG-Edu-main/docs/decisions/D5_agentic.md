# Decision D5 — System Classification & "Agentic" Terminology

**Document Reference:** Thesis Hardening Roadmap §Phase 5 (Week 6) & §Appendix C
**Date:** October 2026
**Scope:** Clarifying the architectural classification of the conversation layer in `backend/agentic_v2/` and the RAG engine.

---

## 1. Classification Decision Table

Based on the static and dynamic codebase audit of `backend/agentic_v2/` and `pipeline/rag_orchestrator.py`:

| Question | Evidence (`file:line`) | Yes / No | Analysis |
|---|---|---|---|
| **Does the system choose among actions or tools at run time based on observations?** | `backend/agentic_v2/pipeline.py:206-311`, `314-398` | **No** | Execution follows a fixed, pre-determined DAG: load buffer $\to$ condense (if history exists) $\to$ dual search $\to$ dedupe $\to$ cross-rerank $\to$ single policy prompt. There is no runtime tool registry, dynamic tool dispatch, or action branching based on intermediate observations. |
| **Does it loop (observe $\to$ act $\to$ observe)?** | `backend/agentic_v2/pipeline.py:314-398` | **No** | The pipeline is strictly single-pass. A single retrieval stage is followed by a single streaming generation call. There are zero iterative observation-action cycles. |
| **Does it have an explicit budget or stop condition?** | `backend/agentic_v2/pipeline.py:51, 229-230, 359` | **No** | Caps are static architectural constants (`BUFFER_MESSAGES = 6`, `retrieval_top_k = 8`, `rerank_top_k = 4`, `max_tokens = 1024`). No dynamic step budget, convergence criterion, or reasoning termination condition is computed at runtime. |
| **Does it ever retry with a changed strategy?** | `backend/agentic_v2/pipeline.py:183-194`, `266-275`, `280-298` | **No** | When endpoints fail or queries produce weak evidence, the pipeline executes pre-defined exception fallbacks (e.g. LLM failure $\to$ raw query search; reranker failure $\to$ CW-RRF rank fusion). It never evaluates retrieval sufficiency to reformulate queries or attempt an alternative reasoning strategy. |

---

## 2. Conclusion & Architectural Classification

Because all four diagnostic questions evaluate to **No**, the system is mathematically and architecturally classified as:

> **An evidence-first conversational RAG pipeline with LLM policy routing**
> *(NOT an autonomous agent)*

### Architectural Summary:
1. **Evidence-First:** The pipeline executes retrieval prior to generation without relying on the generator to decide when or what to fetch.
2. **LLM Policy Routing:** A single frozen system prompt directs the LLM to choose once among four communication policies:
   - Direct factual answer with numbered citations (`[i]`),
   - Clarifying question when ambiguous,
   - Honest refusal/abstention when ungrounded,
   - Polite redirection when out-of-domain.
3. **Absence of Autonomous Agency:** It does not maintain an autonomous reasoning loop, plan multi-step sub-goals, or dynamically invoke external tools.

---

## 3. Scope of Changes (Option 5A)

Per the roadmap specifications:
- **Code Directory:** The directory name `backend/agentic_v2/` is **retained as-is** to prevent churn, breakages in imports, or operational risk across branches.
- **Terminology in Text:** All README files, documentation, and thesis draft chapters are updated to adopt the honest terminology: *"an evidence-first conversational RAG pipeline with LLM policy routing"*.
- **Thesis Title:** Final decision on whether the thesis title retains "Agentic" as a historical/programmatic descriptor remains a `[HUMAN]` decision for the student and supervisor.
