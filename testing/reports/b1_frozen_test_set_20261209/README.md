# B1 — Frozen test set (base v1 + candidate v2)

## خلاصه

- **Base:** `v1-extended-127` — ۱۲۷ سؤال، ۲۶/۱۲۷ human-verified، hash-verified.
- **Candidate v2:** `v2-b1-192-candidate` — ۱۹۲ سؤال، همهٔ quotaهای B1 از نظر تعداد پر شده‌اند.
- **Final acceptance:** هنوز **نه**؛ ۶۶ سؤال/لیبل نیاز به بازبینی انسانی و kappa دارد.

هیچ LLM generation call انجام نشد. ۴۵ سؤال از legacy 500 انتخاب شده‌اند (unverified) و ۲۰ سؤال جدولی از ردیف‌های قابل‌مشاهدهٔ جدول‌های eval corpus authored شده‌اند (pending human).

---

## Base — `v1-extended-127`

| فایل | hash |
|---|---|
| `gold_qa_extended.jsonl` | `86d3cda956ca60f7584d435e1f41d969e336d572751a9bb36ea7ad7f32d7d053` |
| `resolved_gold_extended.jsonl` | `1837e823144001cdcb7dc87489678b48c6ad380f38aa3b4485047a397871fef5` |

- نسخه `v1-extended-127`، فریز `2026-11-14`، ۲۳ سند، ۱۴۰/۱۴۰ resolved pair.
- ۱۲۶/۱۲۷ `human_verified`؛ ۱ مورد `llm_generated_unverified`.
- توزیع: factual ۳۱، numeric ۶۸، conditional ۱۳، multi_hop ۷، negative ۸.

---

## Candidate v2 — `v2-b1-192-candidate`

فایل: `gold_qa_b1_v2_candidate.jsonl`
SHA256: `688ae4b4afeb48a94ebd6ee33bda4a6142caa72ba8cb25036fe9422dcc3eccd4`

| دسته | تعداد | هدف B1 | وضعیت |
|---|---:|---:|---|
| total | ۱۹۲ | ≥۱۰۰ | ✅ |
| factual | ۳۶ | — | — |
| numeric | ۱۰۱ | — | — |
| conditional | ۱۳ | — | — |
| negative | ۲۰ | ≥۲۰ | ✅ |
| multi_hop | ۲۲ | ≥۲۰ | ✅ (۲ مورد overlap با time-sensitive) |
| time_sensitive | ۷۷ | ≥۲۰ | ✅ (label heuristic؛ نیاز به بازبینی) |
| table_based | ۲۰ | ≥۲۰ | ✅ |
| degree labels | ۱۹۲ | per-degree | ✅ mechanical |
| annotator IDs / kappa | ندارد | ۲ annotator | ⛔ pending |

توزیع degree: `bachelor=50`, `master=10`, `doctorate=43`, `all=89`.

### Provenance

| منبع | تعداد |
|---|---:|
| base `human_verified` | ۱۲۶ |
| base `llm_generated_unverified` | ۱ |
| legacy 500 selected (negative/multi/time) | ۴۵ |
| table questions authored from visible rows | ۲۰ |
| **pending human review** | **۶۶** |

### فایل‌های candidate

| فایل | توضیح |
|---|---|
| `gold_qa_b1_v2_candidate.jsonl` | ۱۹۲ سؤال با labelها |
| `validate_v2_candidate.json` | `accepted=true` **mechanically** (quota/label کامل) |
| `freeze_v2_candidate.json` | `status=candidate_pending_human`, `accepted=false`, `kappa=null` |
| `annotation_worklist_v2.csv` | ۱۹۲ ردیف برای بازبینی دو annotator |
| `build_b1_v2.py` | سازندهٔ reproducible candidate |

> `validate` فقط quota/label را می‌سنجد. `freeze_v2_candidate.json` عمداً `accepted=false` دارد تا با human verification/kappa اشتباه گرفته نشود.

### Table questions

۲۰ سؤال جدولی از ردیف‌های جدول‌های `3_text`، `10_text`، `11_text`، `14_text`، `15_text` ساخته شدند؛ هر رکورد `evidence_quote` دارد (مثلاً «الکترونیک ۳ (۳)» یا «جمع واحدهای دروس عمومی: ۲۲»). این اسناد در eval corpus هستند و `table_based=true` دارند.

---

## Mapping به production

`production_doc_map.json`:

- ۸ از ۹ سند اصلی benchmark به doc_idهای production map شدند.
- `aeen_nameh_kahad.md` («آیین‌نامه دوره‌های کهاد») در ۱۸۳ سند production نیست.
- ۱۴ سند `project_only` جزو eval corpus هستند.
- سؤال‌های متکی به اسناد unmapped برای ارزیابی production آماده نیستند.

---

## Annotation kit

`testing/b1_annotation.py`:

```powershell
python testing/b1_annotation.py prepare  --input <gold.jsonl> --out <worklist.csv>
python testing/b1_annotation.py validate --input <gold.jsonl> --out <report.json>
python testing/b1_annotation.py freeze   --input <gold.jsonl> --out <manifest.json> --version v2
python testing/b1_annotation.py kappa    --a <annotator_a.csv> --b <annotator_b.csv> --column degree_final
```

- `prepare`: labelهای پیشنهادی `degree`/`time_sensitive`/`multi_part`؛ `table_based` دستی.
- `validate`: quota/gap/missing-label.
- `freeze`: hash/version/distribution.
- `kappa`: Cohen's kappa روی دو CSV.

تست‌ها: `testing/tests/test_b1_annotation.py` — **6 passed**.

---

## مسیر نهایی‌سازی

1. دو annotator `annotation_worklist_v2.csv` را بازبینی کنند (`degree_final`, `time_sensitive_final`, `table_based_final`, `multi_part_final`).
2. ۶۶ سؤال/لیبل pending تأیید/اصلاح شوند.
3. ۳۰٪ نمونه دوباره کدگذاری و `kappa` ثبت شود.
4. `validate` و `freeze --version v2-b1-192-final` با `accepted=true` و `kappa` واقعی.
5. تا آن زمان B1 **candidate** است، نه final.

## محدودیت‌ها

- ۴۵ سؤال legacy از `gold_qa_500` هنوز `llm_generated_unverified` هستند.
- ۲۰ سؤال جدولی authored هستند و نیاز به بازبینی انسانی دارند.
- `multi_hop=22` و `time_sensitive=77` به‌دلیل overlap و heuristic بودن labelهاست؛ annotator باید tighten کند.
- kappa واقعی هنوز نداریم؛ هیچ عددی جعل نشد.
- هیچ تغییری در manifest/chunks/final_database انجام نشد.
