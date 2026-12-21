# B2/B3 + C1 + C2 — اجرای معتبر ۲۰۲۶-۱۲-۲۱ (۱۶۷ سؤال)

**دیتاست:** `testing/reports/b1_frozen_test_set_20261209/b1_production_167_reviewed.jsonl`
**Engine:** `phase3-v2-table` (۳۴۹۱ قطعه، D1، ParsBERT + SaforA)
**Generation/Judge:** `gemma-4-e4b` روی `/gen/v1`
**Policy mode:** `shadow`؛ C1 خاموش

## B2/B3

| سنجه | مقدار |
|---|---:|
| total | ۱۶۷ |
| ok | ۱۶۷ |
| errors | ۰ |
| mock_turns | **۰** |
| decision_accuracy | **۰٫۷۴۸۵** (۱۲۵/۱۶۷) |
| retrieval_doc_hit | ۰٫۵۹۲۸ |
| retrieval_node_hit | ۰٫۱۸۳۷ |
| citation_compliance | ۱٫۰ (۱۳۴ پاسخ citationدار) |
| judge_faithfulness | ۲٫۱۵۹ (n=۱۶۴) |
| judge_completeness | ۱٫۹۲۱ |
| judge_support | ۲٫۲۰۷ |
| latency p50 / p95 / p99 | ۵٫۹۰ / ۹٫۷۲ / ۱۲٫۶۲ ثانیه |

### Confusion matrix

| انتظار | answer | clarify |
|---|---:|---:|
| answer (۱۴۶) | ۱۲۵ | ۲۲ |
| decline (۲۰) | ۹ | ۱۱ |

- false-answer منفی‌ها: **۹/۲۰ = ۴۵٪**
- false-clarify مثبت‌ها: **۲۲/۱۴۶ = ۱۵٫۱٪**

### به تفکیک دسته

| دسته | n | doc_hit | decision درست |
|---|---:|---:|---:|
| factual | ۲۹ | ۲۳ | ۲۴ |
| numeric | ۸۸ | ۵۰ | ۷۴ |
| multi_hop | ۲۰ | ۱۸ | ۱۸ |
| conditional | ۱۰ | ۸ | 9 |
| negative | ۲۰ | ۰ | ۰ |

## C2 — citation verifier (log-only)

- ۱۳۴ آیتم، ۲۴۷ claim، ۲۸۸ جفت claim/source
- supported=۲۶۹، unsupported=۱۰، unknown=۹
- **citation precision = ۲۶۹/۲۷۹ = ۰٫۹۶۴۲ (۹۶٫۴٪)**
- نرخ unknown = ۹/۲۸۸ = ۳٫۱٪

## C1 — evidence sufficiency (غیرفعال)

روی ۱۳۴ آیتم دارای منبع (۱۲۵ مثبت، ۹ منفی):

- `sufficient=77`، `partial=50`، `none=7`
- false-answer: **۰/۹ = ۰٪**
- false-decline: **۳/۱۲۵ = ۲٫۴٪**
- partial روی مثبت‌ها: **۵۰/۱۲۵ = ۴۰٪**
- ECE دودویی: **۰٫۲۵۰**
- Brier: **۰٫۱۹۷**

### جاروب آستانه

| آستانه | false-answer | false-decline | clarify روی مثبت‌ها |
|---:|---:|---:|---:|
| ۰٫۵ | ۰٪ | ۲٫۴٪ | ۴۰٪ |
| ۰٫۶ | ۰٪ | 2.4٪ | ۲۸٫۸٪ |
| ۰٫۷ | ۰٪ | ۲٫۴٪ | ۲۷٫۲٪ |
| ۰٫۸ | ۳۳٫۳٪ | ۲٫۴٪ | ۱۸٫۴٪ |
| ۰٫۹ | ۵۵٫۶٪ | ۲٫۴٪ | ۰٫۸٪ |
| ۱٫۰ | ۵۵٫۶٪ | ۱٫۶٪ | ۰٪ |

نتیجه: همان الگوی اجرای ۱۰۴ سؤالی؛ C1 کالیبره نیست و پیش‌فرض خاموش باید بماند.

## محدودیت‌ها

- C1 فقط ۹ منفی دارای منبع را دیده؛ ۱۱ منفی بدون منبع در آن نیستند (C4 نقش دارد).
- `judge_n=164` از ۱۶۷ (۳ مورد judge خطای موقت داشتند).
- برچسب‌های C1 proxy هستند، نه برچسب انسانی کفایت شواهد.
- verifier C2 همان مدل مولد است (خودارزیابی) و log-only است؛ بازبینی انسانی هنوز انجام نشده.
