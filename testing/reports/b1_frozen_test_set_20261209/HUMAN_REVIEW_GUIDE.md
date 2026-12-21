# راهنمای بازبینی انسانی B1 (نسخهٔ production — ۱۶۷ سؤال)

## فایل‌هایی که باید ویرایش کنی

همهٔ مسیرها نسبت به ریشهٔ مخزن:

1. **بازبینی اصلی (۶۶ مورد pending):**
   `testing/reports/b1_frozen_test_set_20261209/human_review_pending_66.csv`
2. **نمونهٔ kappa — annotator A:**
   `testing/reports/b1_frozen_test_set_20261209/annotator_A_production.csv`
3. **نمونهٔ kappa — annotator B:**
   `testing/reports/b1_frozen_test_set_20261209/annotator_B_production.csv`
4. **فایل کامل ۱۶۷ سؤالی (برای مرجع؛ لازم نیست همه را ویرایش کنی):**
   `testing/reports/b1_frozen_test_set_20261209/annotation_worklist_production_167.csv`
5. **دادهٔ خام/طلایی مرجع (فقط خواندنی):**
   `testing/reports/b1_frozen_test_set_20261209/b1_production_kept.jsonl`
   `testing/reports/b1_frozen_test_set_20261209/gold_qa_b1_v2_candidate.jsonl`

> فایل‌های frozen را دست نزن. فقط فایل‌های ۱ تا ۳ را ویرایش کن.

## در `human_review_pending_66.csv` چه چیزی را بازبینی کنم؟

این ۶۶ ردیف، سؤال‌هایی هستند که هنوز `human_verified` نیستند:
- ۴۶ مورد `llm_generated_unverified`
- ۲۰ مورد `ai_drafted_pending_human` (شامل ۲۰ سؤال جدولی)

برای هر ردیف این ستون‌ها را بررسی کن:

- `question`: آیا سؤال فارسی، روشن و بدون ابهام است؟
- `ground_truth_answer`: آیا پاسخ کوتاه و مستقیماً برگرفته از سند است؟ اگر غلط/ناقص است اصلاح کن.
- `relevant_doc` و `relevant_node`: آیا سند و گره (ماده/تبصره) درست است؟ اگر گره اشتباه است در `notes` بنویس.
- `evidence_quote` (برای سؤال‌های جدولی): آیا نقل‌قول واقعاً در سند هست؟
- `source`: اگر `ai_drafted_pending_human` است، حتماً متن سؤال و پاسخ را با سند تطبیق بده.

سپس این چهار ستون را پر کن:

| ستون | مقدار | تعریف |
| :--- | :--- | :--- |
| `degree_final` | `bachelor` / `master` / `doctorate` / `all` | این سؤال به کدام مقطع مربوط است؟ اگر برای همهٔ مقاطع یکسان است `all`. اگر مبهم است در `notes` توضیح بده. |
| `time_sensitive_final` | `1` یا `0` | آیا پاسخ به سال/تاریخ/مهلت/نسخهٔ جاری آیین‌نامه وابسته است؟ |
| `multi_part_final` | `1` یا `0` | آیا سؤال چند بخش دارد یا پاسخ نیازمند ترکیب چند گره/چند سند است؟ |
| `table_based_final` | `1` یا `0` | آیا پاسخ فقط با خواندن یک جدول (ردیف/ستون) به دست می‌آید؟ برای ۲۰ سؤال جدولی باید `1` باشد. |
| `reviewer` | نام یا کد شما | مثلاً `A` یا `B` |
| `notes` | متن آزاد | هر ابهام، اصلاح، یا دلیل رد/تغییر |

## در `annotator_A_production.csv` و `annotator_B_production.csv` چه کاری کنم؟

این دو فایل شامل **۵۱ نمونهٔ kappa** هستند (۳۰٪ از ۱۶۷ سؤال).
- دو نفر مستقل (A و B) هر دو فایل را پر کنند.
- **قبل از اتمام کار با هم صحبت نکنند.**
- ستون‌های `degree_final`, `time_sensitive_final`, `multi_part_final`, `table_based_final` را با همان تعریف‌های بالا پر کنند.
- `notes` اختیاری است.
- بعد از پر شدن هر دو فایل، به من بگو تا kappa هر چهار ستون را محاسبه کنم.

## وضعیت فعلی (۲۰۲۶-۱۲-۲۱)

`human_review_pending_66.csv` توسط reviewer A کامل شد و در `b1_production_167_reviewed.jsonl` ادغام شد. فایل‌های `annotator_A_production.csv` و `annotator_B_production.csv` هر دو پر شده‌اند ولی **کاملاً یکسان‌اند**؛ بنابراین kappa=۱٫۰ گزارش شد ولی معتبر نیست. برای kappa قابل دفاع، یک annotator دوم مستقل باید فایل خالی `annotator_B_independent.csv` را بدون دیدن برچسب‌های A پر کند. سپس kappa با مقایسهٔ `annotator_A_production.csv` و `annotator_B_independent.csv` محاسبه می‌شود.

## بعد از ویرایش چه کنم؟

فقط به من بگو «فایل‌ها ویرایش شدند». من این کارها را انجام می‌دهم:
1. بررسی می‌کنم که ۶۶ ردیف کامل پر شده‌اند.
2. مقادیر `*_final` را با `*_suggested` مقایسه می‌کنم و اختلاف‌ها را گزارش می‌کنم.
3. kappa هر چهار ستون را روی ۵۱ نمونه حساب می‌کنم.
4. manifest نهایی `freeze_production_167_final.json` را با `accepted=true` و `kappa` واقعی می‌سازم.
5. README و `kappa_status.json` را به‌روز می‌کنم.

## نکتهٔ جدول

بازیابی فعلی ۲۰ سؤال جدولی ضعیف است (`doc_hit=0.2`). این ربطی به صحت برچسب‌ها ندارد؛ فقط نشان می‌دهد ایندکس production باید با chunking جدول‌محور بازسازی شود. در بازبینی `table_based_final` فقط «جدولی بودن سؤال» را ملاک بگذار، نه کیفیت بازیابی فعلی.
