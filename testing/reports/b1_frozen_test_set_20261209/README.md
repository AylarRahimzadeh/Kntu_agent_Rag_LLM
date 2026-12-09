# B1 — Frozen test set inventory (2026-12-09)

## خلاصه

یک بنچمارک human-verified با **۱۲۷ پرسش** از قبل وجود دارد: `v1-extended-127`.
این مجموعه **hash-verified** است و شرط «≥ ۱۰۰ سؤال» را برآورده می‌کند، ولی **B1 کامل نیست**:

- ۱۲۶ از ۱۲۷ پرسش `human_verified` هستند.
- category quotaهای B1 (negative 20، multi_hop 20، time_sensitive 20، table_based 20) کامل نیست.
- labelهای `degree`، `time_sensitive`، `table_based` در schema فعلی وجود ندارند.
- annotator ID و Cohen's kappa ثبت نشده‌اند.
- مجموعه روی **۲۳ سند evaluation corpus** است، نه ۱۸۳ سند production.

هیچ سؤال جدیدی در این جلسه ساخته نشد؛ هیچ LLM generation call انجام نشد.

## فایل‌های پایه (فریز موجود)

| فایل | hash |
|---|---|
| `gold_qa_extended.jsonl` | `86d3cda956ca60f7584d435e1f41d969e336d572751a9bb36ea7ad7f32d7d053` |
| `resolved_gold_extended.jsonl` | `1837e823144001cdcb7dc87489678b48c6ad380f38aa3b4485047a397871fef5` |
| `EXTENDED_MANIFEST.json` | hash در `inventory.json` |

`EXTENDED_MANIFEST.json` نسخه `v1-extended-127`، تاریخ فریز `2026-11-14`، ۲۳ سند و ۱۴۰/۱۴۰ resolved pair را ثبت کرده است. بازبینی hashها: **OK**.

## توزیع فعلی

| دسته | تعداد فعلی | هدف B1 | gap |
|---|---:|---:|---:|
| total | ۱۲۷ | ≥۱۰۰ | ✅ |
| factual | ۳۱ | — | — |
| numeric | ۶۸ | — | — |
| conditional | ۱۳ | — | — |
| negative | ۸ | ≥۲۰ | **+۱۲** |
| multi_hop | ۷ | ≥۲۰ | **+۱۳** |
| time_sensitive | ۰ (label ندارد) | ≥۲۰ | **+۲۰** |
| table_based | ۰ (label ندارد) | ≥۲۰ | **+۲۰** |
| degree labels | ۰ | توزیع per-degree | **نیاز به label** |
| annotator IDs / kappa | ندارد | ۲ annotator + kappa | **نیاز به فرایند** |

lexical overlap فعلی: `high=59`, `mixed=53`, `none=8`, `paraphrase=7`.

پوشش: ۲۳ سند؛ بیشترین سهم `Dastour_Alamal_PhD.md` (۱۵)، `shiveh_nameh_amoozesh.md` (۱۴)، `4_OCR.md` (۱۳).

## Mapping به production

`production_doc_map.json`:

- ۸ از ۹ سند اصلی benchmark با شاهد عنوان/تاریخ به doc_idهای production map شدند.
- `aeen_nameh_kahad.md` («آیین‌نامه دوره‌های کهاد») در ۱۸۳ سند production نیست.
- ۱۴ سند `project_only` جزو corpus ارزیابی‌اند و به production map نشده‌اند.
- سؤال‌هایی که به سند unmapped ارجاع می‌دهند برای ارزیابی retrieval روی production قابل استفاده نیستند تا سند اضافه شود یا سؤال کنار گذاشته شود.

## شکاف اصلی

1. **negative ۸ → ۲۰**: ۱۲ پرسش جدید که پاسخشان در corpus نیست؛ باید refusal/abstention را بسنجند.
2. **multi_hop ۷ → ۲۰**: ۱۳ پرسش ترکیبی از دو یا چند ماده/سند.
3. **time_sensitive ۰ → ۲۰**: پرسش‌هایی که به `status`/`approval_date`/`amendment_date`/`effective_date`/`valid_until` و نسخهٔ منسوخ وابسته‌اند. این‌ها بعد از A2b حالا داده دارند.
4. **table_based ۰ → ۲۰**: پرسش از گره‌های جدولی؛ corpus جدول دارد ولی label ندارد.
5. **degree**: label مستقل `bachelor/master/doctorate/all` برای هر پرسش لازم است.
6. **۲۳ سند vs ۱۸۳ سند**: باید تصمیم گرفته شود B1 روی evaluation corpus می‌ماند یا به production manifest map/گسترش می‌یابد.
7. **kappa**: حداقل ۳۰٪ نمونه توسط دو annotator کدگذاری شود؛ target پیشنهادی Cohen's kappa ≥ ۰.۷.

## مسیر پیشنهادی B1 v2

- مجموعهٔ ۱۲۷ سؤال فعلی **دست‌نخورده** بماند.
- ۶۵ سؤال جدید اضافه شود: `12 negative + 13 multi_hop + 20 time_sensitive + 20 table_based` → مجموع **۱۹۲**.
- هر سؤال جدید با `relevant_doc`, `relevant_node`, `evidence_quote`, `ground_truth_answer` و `degree` ثبت شود.
- ۳۰٪ نمونه دوباره annotate شود؛ اختلاف‌ها adjudicate و kappa ثبت شود.
- نسخه جدید: `v2-b1-192` با hash ترکیبی corpus + questions.
- تا قبل از این، وضعیت B1: **PARTIAL / candidate** است، نه accepted.

## فایل‌های این گزارش

| فایل | توضیح |
|---|---|
| `inventory.json` | hashها، توزیع، پوشش اسناد، gap analysis |
| `validate_v1.json` | اعتبارسنجی ماشینی نسخهٔ ۱۲۷ سؤالی؛ `accepted=false` |
| `annotation_worklist.csv` | ۱۲۷ سؤال + labelهای پیشنهادی برای annotator |
| `gap_worklist.csv` | ۶۵ slot خالی برای ۱۲ negative + ۱۳ multi_hop + ۲۰ time_sensitive + ۲۰ table_based |
| `production_doc_map.json` | mapping تأییدشدهٔ ۸/۹ سند اصلی به doc_idهای production؛ «کهاد» unmapped |
| `annotation_template.csv` | ستون‌های استاندارد annotation |

## Annotation kit

`testing/b1_annotation.py` (بدون LLM/engine call):

```powershell
python testing/b1_annotation.py prepare  --input <gold.jsonl> --out <worklist.csv>
python testing/b1_annotation.py validate --input <gold.jsonl> --out <report.json>
python testing/b1_annotation.py freeze   --input <gold.jsonl> --out <manifest.json> --version v2
python testing/b1_annotation.py kappa    --a <annotator_a.csv> --b <annotator_b.csv> --column degree_final
```

- `prepare`: labelهای پیشنهادی `degree` (از query)، `time_sensitive`، `multi_part` را پر می‌کند؛ `table_based` را دستی می‌گذارد. ستون‌های `*_final` خالی می‌مانند.
- `validate`: counts/gaps/missing labels را چک می‌کند و `accepted` را فقط وقتی true می‌دهد که همهٔ quotaها و labelها کامل باشند.
- `freeze`: hash + distribution + version را ثبت می‌کند.
- `kappa`: Cohen's kappa روی دو CSV annotator.

تست‌ها: `testing/tests/test_b1_annotation.py` — **5 passed**.

## مسیر annotation

1. `annotation_worklist.csv` را دو annotator پر کنند (`degree_final`, `time_sensitive_final`, `table_based_final`, `multi_part_final`).
2. `gap_worklist.csv` را با ۶۵ سؤال evidence-based پر کنند.
3. ۳۰٪ نمونه را هر دو annotator کدگذاری کنند و `kappa` را ثبت کنند.
4. `validate` تا `accepted=true` تکرار شود؛ سپس `freeze --version v2-b1-192`.
5. تا آن زمان B1 **partial** است.

## محدودیت‌ها

- هیچ سؤال جدیدی generate نشد (برای جلوگیری از ground truth تأییدنشده).
- هیچ LLM generation call انجام نشد.
- هیچ تغییری در دیتاست production یا manifest/chunks انجام نشد.
- دو annotator واقعی در این محیط وجود ندارد؛ kappa باید در جلسهٔ انسانی ثبت شود.
