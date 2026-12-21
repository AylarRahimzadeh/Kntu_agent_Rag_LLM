# B1 — Frozen test set (base v1 + candidate v2 + production subset)

## خلاصه

- **Base:** `v1-extended-127` — ۱۲۷ سؤال، ۱۲۶/۱۲۷ `human_verified`، hash-verified.
- **Candidate v2:** `v2-b1-192-candidate` — ۱۹۲ سؤال، همهٔ quotaهای B1 از نظر تعداد پر شده‌اند.
- **Production subset:** `v2-b1-167-production-candidate` — **۱۶۷ از ۱۹۲** سؤال روی ۱۸۳ سند production معتبرند؛ ۲۵ سؤال (از سه سند ناموجود/متفاوت) حذف شده‌اند.
- **Table questions:** ۲۰ سؤال `table_based` در production subset باقی مانده‌اند و همه از نظر quota کامل‌اند.
- **Human review:** ۶۶ مورد pending توسط reviewer A بازبینی شد و در `b1_production_167_reviewed.jsonl` ادغام شد.
- **Final:** `v2-b1-167-final` از `b1_production_167_reviewed.jsonl` ساخته شد (`freeze_production_167_final.json`، `accepted=true`).
- **Kappa:** طبق تصمیم پروژه، برچسب‌های reviewer A مبنا قرار گرفت و **kappa بین‌annotator ادعا نمی‌شود** (`kappa=null`, `kappa_policy=not_claimed_single_reviewer`). فایل‌های A/B یکسان فقط به‌عنوان provenance نگه داشته شده‌اند؛ جزئیات در `kappa_status.json`.
- **گزارش نهایی B1:** [`B1_FINAL_REPORT.md`](./B1_FINAL_REPORT.md)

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
| `annotation_worklist_v2_prefilled.csv` | همان ۱۹۲ ردیف با پیشنهادهای کامل (شامل `table_based_suggested`) |
| `build_b1_v2.py` | سازندهٔ reproducible candidate |

> `validate` فقط quota/label را می‌سنجد. `freeze_v2_candidate.json` عمداً `accepted=false` دارد تا با human verification/kappa اشتباه گرفته نشود.

### Table questions

۲۰ سؤال جدولی از ردیف‌های جدول‌های اسناد درسی/جدولی ساخته شده‌اند و هر رکورد `evidence_quote` دارد. این اسناد در `production_doc_map.json` به doc_idهای production map شده‌اند؛ بنابراین در production subset هم معتبرند و `table_based=true` دارند.

---

## Production subset — `v2-b1-167-production-candidate`

فایل: `b1_production_kept.jsonl`
SHA256: `2d3d4dc3b0fbd95e5c7c48255026de131a28c8c4c1b9202675e6628d5a4b6513`

| مورد | مقدار |
|---|---:|
| کل candidate v2 | ۱۹۲ |
| معتبر روی production | **۱۶۷** |
| حذف‌شده | **۲۵** |
| total (≥۱۰۰) | ✅ ۱۶۷ |
| negative (≥۲۰) | ✅ ۲۰ |
| multi_hop (≥۲۰) | ✅ ۲۰ |
| time_sensitive (≥۲۰) | ✅ ۶۱ |
| table_based (≥۲۰) | ✅ ۲۰ |
| missing labels | ۰ |

توزیع دسته: factual ۲۹، numeric ۸۸، multi_hop ۲۰، negative ۲۰، conditional ۱۰.
توزیع مقطع: bachelor ۴۹، all ۷۹، doctorate ۳۶، master ۳.

فایل‌های producción:

| فایل | توضیح |
|---|---|
| `b1_production_kept.jsonl` | ۱۶۷ سؤال معتبر production |
| `b1_production_drop.jsonl` | ۲۵ سؤال حذف‌شده |
| `b1_production_audit.json` | audit و quota |
| `validate_production_167.json` | validate مکانیکی |
| `freeze_production_167_candidate.json` | manifest نسخهٔ ۱۶۷ (mechanical) |
| `annotation_worklist_production_167.csv` | ۱۶۷ ردیف با پیشنهادهای کامل |
| `human_review_pending_66.csv` | ۶۶ مورد pending برای بازبینی انسانی |
| `b1_production_167_reviewed.jsonl` | ۱۶۷ ردیف پس از ادغام بازبینی reviewer A |
| `validate_production_167_reviewed.json` | validate نسخهٔ reviewed |
| `freeze_production_167_reviewed_single.json` | manifest نسخهٔ reviewed (single annotator) |
| `freeze_production_167_final.json` | **manifest نهایی `v2-b1-167-final`** (`accepted=true`, `kappa=null` طبق تصمیم پروژه) |
| `kappa_results.json` | نتیجهٔ kappa و هشدار یکسان بودن A/B |
| `kappa_status.json` | وضعیت kappa (`INVALID_INDEPENDENCE`) |
| `annotator_B_independent.csv` | قالب خالی ۵۱ ردیفی برای annotator دوم مستقل |
| `PRODUCTION_REBUILD.md` | توضیح تصمیم و نقشهٔ اسناد |

> `b1_production_167_reviewed.jsonl` پس از بازبینی ۶۶ مورد pending توسط reviewer A ساخته شده است. توزیع آن: time_sensitive=۵۶، table_based=۲۰، multi_part=۳۵؛ مقطع: bachelor=۵۴، all=۷۷، doctorate=۳۴، master=۲.
> kappa گزارش‌شده ۱٫۰ است ولی چون فایل‌های A و B یکسان‌اند، **kappa معتبر نیست** و annotator دوم مستقل لازم است.

---

## Annotation kit

`testing/b1_annotation.py`:

```powershell
python testing/b1_annotation.py prepare  --input <gold.jsonl> --out <worklist.csv>
python testing/b1_annotation.py validate --input <gold.jsonl> --out <report.json>
python testing/b1_annotation.py freeze   --input <gold.jsonl> --out <manifest.json> --version v2
python testing/b1_annotation.py kappa    --a <annotator_a.csv> --b <annotator_b.csv> --column degree_final
```

- `prepare`: پیشنهاد `degree`/`time_sensitive`/`multi_part`/`table_based` را از خود رکورد gold می‌گیرد (advisory، نه final).
- `validate`: quota/gap/missing-label.
- `freeze`: hash/version/distribution.
- `kappa`: Cohen's kappa روی دو CSV.

تست‌ها: `testing/tests/test_b1_annotation.py` — **6 passed**.

---

## وضعیت نهایی (۲۰۲۶-۱۲-۲۱)

نسخهٔ نهایی production برابر است با:

- فایل: `b1_production_167_reviewed.jsonl`
- manifest: `freeze_production_167_final.json`
- نسخه: `v2-b1-167-final`
- `accepted=true`، `status=final_single_reviewer`
- `reviewers=[A]`، `kappa=null`، `kappa_policy=not_claimed_single_reviewer`

طبق تصمیم پروژه، برچسب‌های reviewer A مبنا قرار گرفت و kappa بین‌annotator ادعا نمی‌شود. فایل‌های `annotator_A_production.csv` و `annotator_B_production.csv` یکسان بودند و فقط به‌عنوان provenance نگه داشته می‌شوند؛ `kappa_status.json` مقدار `WAIVED_SINGLE_REVIEWER` دارد.

## محدودیت‌ها

- ۲۵ سؤال از سه سند ناموجود/متفاوت در production حذف شده‌اند.
- ۴۵ سؤال legacy از `gold_qa_500` هنوز `llm_generated_unverified` هستند.
- ۲۰ سؤال جدولی authored هستند و نیاز به بازبینی انسانی دارند.
- `multi_hop` و `time_sensitive` هنوز heuristic هستند؛ annotator باید tighten کند.
- kappa بین‌annotator محاسبه/ادعا نمی‌شود (تصمیم پروژه).
