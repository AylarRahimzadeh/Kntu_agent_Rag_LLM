# B2/B3 + C1 + C2 — اجرای ۲۰۲۶-۱۲-۲۱ روی بک‌اند درست

## پیکربندی

- **Backend:** `D:\Thesis\kntu-rag-release\KNTU-Agentic-RAG-Chatbot-main\backend` (نسخهٔ درست مخزن)
- **Engine:** Kaggle live، `boot_id=71c89841c65c4ec59d292ce13110b0f6`،
  `HooshvareLab/bert-fa-base-uncased` + `safora/reranker-xlm-roberta-large`،
  ۱۸۶۱ قطعه، `phase3-v1`
- **Generation:** `gemma-4-e4b` روی `/gen/v1`
- **Policy mode:** `shadow` (تصمیم ثبت می‌شود، پاسخ تغییر نمی‌کند)
- **دیتاست:** ۱۰۴ سؤال `gold_104.jsonl` (زیرمجموعهٔ ۱۶۷ ردیف B1-production، هم‌ارز اجرای ۲۰۲۶-۱۲-۱۳)
- **Judge:** اجرا نشد (`judge_enabled=false`)؛ faithfulness/completeness/support در این اجرا وجود ندارد.

## B2/B3 — نتایج ۱۰۴ سؤال

- `total=104`، `ok=104`، `errors=0`، **`mock_turns=7`**
- `decision_accuracy=0.7526` روی ۹۷ نوبت غیرmock (۷۳/۹۷)
- اگر mockها خطای کامل حساب شوند: `73/104 = 0.7019`
- `retrieval_doc_hit=0.6731` روی ۱۰۴ (شامل mockها)
- `retrieval_doc_hit` بدون mock: **۰٫۷۲۲ (۷۰/۹۷)** — عملاً برابر baseline قبلی (۰٫۷۲۱)
- `retrieval_node_hit=0.2976` (بدون تغییر)
- `citation_compliance=1.0` روی ۸۲ پاسخ citationدار (۷ mock بدون citation)
- latency بدون mock: p50=۵٫۸۴s، p95=۱۰٫۱۵s، p99=۱۲٫۸۴s

### ۷ نوبت mock

`q002`، `q028`، `q036`، `q047`، `b1v2-neg-010`، `b1v2-time-011`، `b1v2-time-019`

علت: ۵۰۳ موقت موتور/تونل (`engine_unreachable_mock` در system events). `boot_id` در طول اجرا عوض نشد.

### Confusion matrix

| انتظار | answer | clarify | redirect |
|---|---:|---:|---:|
| answer (۸۴) | ۷۳ | ۵ | ۰ |
| decline (۲۰) | ۹ | ۹ | ۱ |

- false-answer منفی‌ها: **۹/۲۰ = ۴۵٪** (بدون تغییر نسبت به baseline)
- false-clarify مثبت‌ها: ۵/۸۴ = ۶٪

## C1 — evidence sufficiency (فقط ارزیابی، هنوز enforce نشده)

`c1_sufficiency.json`:

- ۸۹ آیتم دارای منبع (۷ mock و موارد بدون منبع وارد نشدند): ۷۹ مثبت، ۱۰ منفی.
- توزیع: `sufficient=42`، `none=15`، `partial=32`.
- **false-answer: ۰/۱۰ = ۰٪**
- **false-decline: ۸/۷۹ = ۱۰٫۱٪**
- **partial روی مثبت‌ها: ۲۹/۷۹ = ۳۶٫۷٪** (در enforce به clarify تبدیل می‌شوند؛ باید اثر UX سنجیده شود)

نکته: C1 فقط ۱۰ منفی دارای منبع را دیده؛ ۱۰ منفی بدون منبع در این ارزیابی نیستند و باید با C4 (`no_source`) پوشش داده شوند. C1 هنوز `EVIDENCE_SUFFICIENCY_MODE=off` است.

اگر C1 در `enforce` فعال شود، روی همین ۸۹ آیتم: ۴۲ مثبت `answer` می‌شوند، ۲۹ مثبت `clarify`، ۸ مثبت `decline`، ۴ منفی `clarify` و ۶ منفی `decline`. یعنی false-answer صفر می‌شود ولی ۳۶٫۷٪ مثبت‌ها به clarify می‌روند و false-decline ۱۰٫۱٪ است؛ trade-off باید با منحنی risk–coverage سنجیده شود، نه با decision accuracy خام (که با clarify به‌عنوان خطا حدود ۵۳٫۹٪ می‌شود).

## C2 — citation verifier (log-only)

`c2_verification.json`:

- ۸۹ آیتم پردازش شد (۸۲ citationدار + ۷ mock بدون claim)؛ ۱۶۹ claim، ۱۸۳ جفت claim/source.
- `supported=166`، `unsupported=11`، `unknown=6`
- **citation precision = ۱۶۶/۱۷۷ = ۰٫۹۳۷۹ (۹۳٫۸٪)**
- نرخ unknown = ۶/۱۸۳ = ۳٫۳٪

محدودیت: verifier log-only است و پاسخی را اصلاح نمی‌کند؛ مدل verifier همان `gemma-4-e4b` مولد است (خودارزیابی)؛ بازبینی انسانی و kappa هنوز انجام نشده است.

## فایل‌ها

```text
testing/reports/b2_b3_20261214/
  gold_104.jsonl
  items.jsonl
  summary.json
  c1_sufficiency.json
  c2_verification.json
  README.md
```

## بازتولید

```powershell
python testing\b1_real_eval.py --gold testing\reports\b2_b3_20261214\gold_104.jsonl --all --out-dir testing\reports\b2_b3_20261214
python testing\c1_sufficiency_eval.py --run testing\reports\b2_b3_20261214
python testing\c2_verify_report.py --run testing\reports\b2_b3_20261214
```

> این اجرا baseline معتبری است، ولی برای ادعای نهایی باید mock_turns=0 شود، C1/C2 در حالت enforce/log روی مجموعهٔ منجمد اجرا شوند و بازبینی انسانی انجام شود.
