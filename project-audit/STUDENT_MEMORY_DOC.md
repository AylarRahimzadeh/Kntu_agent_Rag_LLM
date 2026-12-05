# Student Memory Architecture & Implementation Audit

**Document Status:** COMPLETE & VERIFIED  
**Date:** 2026-10-24  
**Scope:** 4-Layer Student Memory System, Fact Extraction, Provenance Rules, Policy Prompt Injection, and Controllable UI.

---

## 1. Overview & Architecture

The Student Memory System adds long-term context, student fact tracking, and personalized prompt steering to the KNTU RAG Chatbot without inflating prompt costs or compromising evidence-first citation bounds.

```
┌────────────────────────────────────────────────────────────────────────┐
│                      STUDENT MEMORY LAYERS                             │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 1: Short-term Buffer (chat_messages)                            │
│   └── Last 6 turns in raw transcript (~300-600 tokens)                 │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 2: Session Summary & Active Topic (chat_sessions)                │
│   └── Rolling summary + active_topic slot (~100-150 tokens)             │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 3: Student Facts & Provenance (student_facts)                    │
│   └── Structured key-values (term, entry_year, major, units, status)    │
│   └── Provenance hierarchy: "admin" (locked) > "declared" > "inferred"  │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 4: Saved Items & Bookmarks (saved_answers)                       │
│   └── Bookmarked Q&A pairs with doc versions (UI only, 0 prompt cost)  │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Key Database Tables

### `chat_sessions` (Updated)
- `summary` (`Text`, nullable): Rolling summary of older turns in the session.
- `active_topic` (`String(128)`, nullable): Topic slot for condensation (e.g. `conditional_status`).

### `student_facts` (New)
- `id` (`Integer`, PK): Unique fact ID.
- `username` (`String(128)`, Indexed): Associated student account.
- `key` (`String(64)`): Fact type (`term`, `entry_year`, `major`, `units_passed`, `status`).
- `value` (`String(256)`): Extracted or declared value.
- `source` (`String(16)`): Fact provenance (`admin` | `declared` | `inferred`).
- `expires_term` (`String(32)`): Expiration term marker (e.g. `1403-2`).
- `updated_at` (`DateTime`): Timestamp of last update.

### `saved_answers` (New)
- `id` (`Integer`, PK): Unique saved item ID.
- `username` (`String(128)`, Indexed): Associated student account.
- `question` (`Text`): Question or topic title.
- `answer` (`Text`): Saved Markdown answer text.
- `sources` (`JSON`): List of citation sources attached at bookmark time.
- `doc_version` (`String(64)`): Version tag for stale-answer checks.

---

## 3. Backend Services & Code Seams

| Component / File | Purpose & Responsibilities |
|---|---|
| `backend/models.py` | SQLAlchemy ORM declarations for `StudentFact`, `SavedAnswer`, and `ChatSession` memory fields. |
| `backend/schemas.py` | Pydantic validation schemas (`StudentFactCreate`, `StudentFactOut`, `SavedAnswerCreate`, `SavedAnswerOut`). |
| `backend/database.py` | Migration helper (`ensure_schema()`) that additively creates `student_facts` and `saved_answers` tables. |
| `backend/services/memory_service.py` | Core DB service for fetching/upserting/deleting student facts, session summaries, and saved answers. |
| `backend/services/fact_extractor.py` | Persian Regex and digit normalization engine (`extract_facts_regex`) for automatic fact discovery. |
| `backend/agentic_v2/policy_prompt.py` | Injection of `[اطلاعات مشخص‌شده دانشجو - حافظه]` and enforcement of BR-4 (Sources > Memory). |
| `backend/routers/auth.py` | REST Endpoints for student facts (`/auth/facts`) and saved answers (`/auth/saved-answers`). |
| `backend/routers/chat.py` | Injecting student facts into streaming responses and updating session memory. |
| `backend/tests/test_memory.py` | Automated test suite verifying CRUD, fact extraction, admin fact protection, and API contracts. |

---

## 4. Invariants & Business Rules

1. **BR-4 (Sources > Memory):** Retrieved regulation documents ALWAYS supersede student memory facts. Memory steers policy selection and context, but never replaces cited evidence.
2. **BR-8 (Admin Fact Protection):** Facts with `source = "admin"` (such as academic status or department) cannot be overwritten or deleted by student UI actions.
3. **Persian Digit Normalization:** Extracted numbers are normalized from Persian/Arabic digits (`۰-۹`) to standard numerals (`0-9`) for consistent querying.

---

## 5. UI Components

- **`StudentFactsCard.jsx` (`/profile`):** Renders "What the assistant knows about you", allows adding declared facts, deleting non-admin facts, or clearing personal memory.
- **`SavedAnswersCard.jsx` (`/profile`):** Lists bookmarked Q&A responses with options to view or delete bookmarks.
- **`MessageBubble.jsx` (`/chat`):** Features a Bookmark (🔖) button on assistant turns to instantly save useful answers.
