# Multi-turn Dialogue Dataset Audit & Turn-Type Taxonomy

**Document Reference:** Roadmap §Phase 4.1 (`4.1 [AGENT] Verify and extend the multi-turn data`)
**Dataset Source:** `evaluation/dataset/resolved_multiturn_gold.jsonl` & `evaluation/dataset/dialogues_tagged.jsonl`
**Scope:** 36 existing multi-turn dialogues (`dev`) + 2 added stale-context candidate dialogues (`test_candidate`)

---

## 1. Turn-Type Taxonomy (Roadmap §4.1)

Every dialogue consists of a conversation history (Turn 1: user query + assistant response) followed by an evaluated user follow-up turn (Turn 2).
Turns are classified into the 5 standard categories specified in Roadmap §4.1:

| Turn Type | Count (dev) | Description | Key Characteristic |
|---|---|---|---|
| `coreference` | 8 | Follow-up contains anaphoric pronouns or implicit references («این», «آن», «همین», «جزوش», «نرخش») | Raw query is referentially ambiguous without context. |
| `topic_pivot` | 9 | Shift of degree, student status, or regulation regime within the same thematic domain | Raw query changes context (e.g., from undergraduate to PhD, or general to Shahed/Isargar). |
| `cumulative` | 11 | Sequential procedural next-step or constraint addition | Builds incrementally on previous outcome («بعد از موافقت چیکار کنم؟»). |
| `comparative` | 4 | Explicit comparison between two statuses, programs, or rules | Evaluates differences («این در مقایسه با کارشناسی ناپیوسته چقدر بیشتره؟»). |
| `standalone` / Unanswerable | 4 | Questions outside regulation scope or requiring factual unanswerable responses | Tests model abstention and out-of-domain handling. |
| **Total Dev** | **36** | **All 36 dev dialogues mapped and verified** | |

### Stale Context Traps (`stale_context: true`)
1. **`mt022` (dev):** Student asks if they can combine the 24-credit final semester facility with the 8-credit summer facility.
   - *Trap:* Contradicts Note 7 of Article 17 («دانشجو نمی‌تواند هم‌زمان از مفاد این دو تسهیل استفاده کند»).
2. **`mt037` (test candidate):** Student assumes a third medical drop can be submitted directly to the department.
   - *Trap:* Contradicts Note to Article 8.1 (more than 2 medical drops are strictly under the jurisdiction of the University Special Cases Commission).
3. **`mt038` (test candidate):** Student assumes a grade of 13 in a prerequisite PhD course passes, analogous to undergraduate rules.
   - *Trap:* Contradicts Note 2 of Article 20 (minimum passing grade in PhD is strictly 14).

---

## 2. Document & Hierarchy Distribution

The 36 dev dialogues reference regulations across 6 core institutional documents:

| Document | Questions Targeted | Example Section |
|---|---|---|
| `Dastour_Alamal_PhD.md` | 15 | مواد ۴، ۹، ۱۱، ۱۲، ۱۵، ۱۸، ۱۹، ۲۰، ۲۲، ۲۳، ۲۵، ۲۶، ۲۹ |
| `shiveh_nameh_amoozesh.md` | 6 | مواد ۱۲، ۱۴، ۱۷، پیوست ۱ |
| `shiveh_nameh_dastyar_amoozeshi.md` | 5 | مواد ۳، ۴، ۶، ۷ |
| `tashilat_shahed_isarghar.md` | 4 | تبصره‌های الحاقی مواد ۱۵، ۲۳، آیین‌نامه ارشد و دکتری |
| `taghir_reshteh_dakheli.md` | 3 | مواد ۱، ۳، ۴ |
| `dastoorolamal_emtehanat.md` | 2 | مواد ۲، ۸ |
| `aeen_nameh_kahad.md` | 1 | ماده ۸ |

---

## 3. Answerability

- **Answerable (31 dialogues):** Gold evidence nodes resolved to exact node IDs in the knowledge base.
- **Unanswerable / Out-of-Domain (5 dialogues):**
  - `mt024`: Comparative unanswerable (comparing GPA requirements with non-comparable Talented Student percentiles).
  - `mt028`: Rewrite drift / out of regulatory scope (how to publish in a JCR journal).
  - `mt031`, `mt032`, `mt033`: Negative follow-ups requesting exact tuition currency amounts not governed by internal regulations.
