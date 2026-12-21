# B1 — بازسازی برای کورپس production

**تاریخ:** ۲۰۲۶-۱۲-۲۱ (به‌روزرسانی پس از اصلاح نقشهٔ اسناد)

## اصلاح مهم

ادعای قبلی «کورپس production جدول ندارد» غلط بود. اسناد درسی/جدولی production از قبل وجود دارند (مثلاً فهرست دروس کارشناسی الکترونیک ۱۴۰۰) و chunkهای آن‌ها ردیف‌های جدول را دارند. مشکل اصلی **نقشهٔ اسناد B1** بود: ۱۲ سند eval با sha256/محتوا به doc_idهای production map نشده بودند.

پس از اصلاح نقشه:

| مورد | مقدار |
|---|---:|
| کل candidate v2 | ۱۹۲ |
| معتبر روی production | **۱۶۷** |
| حذف‌شده | **۲۵** |
| negative | ۲۰ |
| multi_hop | ۲۰ |
| time_sensitive | ۶۱ |
| table_based | **۲۰** |
| missing labels | ۰ |

همهٔ quotaها برآورده می‌شوند و `table_based` دیگر صفر نیست.

## چرا ۲۵ سؤال حذف شد

۲۵ سؤال باقی‌مانده به سه سند وابسته‌اند که در production وجود ندارند یا محتوایشان materially متفاوت است. این سؤال‌ها در `b1_production_drop.jsonl` ثبت شده‌اند و برای جایگزینی آیندهٔ اختیاری، اسکریپت `testing/b1_build_replacements.py` وجود دارد.

## فایل‌های تولیدی

```text
testing/reports/b1_frozen_test_set_20261209/
  b1_production_kept.jsonl              # ۱۶۷ سؤال معتبر production
  b1_production_drop.jsonl              # ۲۵ سؤال حذف‌شده
  b1_production_audit.json              # audit و quota
  production_doc_map.json               # نگاشت eval docs → production
  validate_production_167.json          # validate مکانیکی (accepted=true)
  freeze_production_167_candidate.json  # manifest نسخهٔ ۱۶۷ (mechanical)
  annotation_worklist_production_167.csv # ۱۶۷ ردیف با پیشنهاد کامل
```

## وضعیت پذیرش

`validate_production_167.json` فقط از نظر quota/label مکانیکی `accepted=true` است. `freeze_production_167_candidate.json` نیز manifest مکانیکی است؛ **پذیرش انسانی و kappa هنوز ندارد** و تا آن زمان نسخهٔ رسمی نهایی نیست.

## دستور بازتولید

```powershell
python testing\b1_production_audit.py
python testing\b1_annotation.py prepare  --input testing\reports\b1_frozen_test_set_20261209\b1_production_kept.jsonl --out testing\reports\b1_frozen_test_set_20261209\annotation_worklist_production_167.csv
python testing\b1_annotation.py validate --input testing\reports\b1_frozen_test_set_20261209\b1_production_kept.jsonl --out testing\reports\b1_frozen_test_set_20261209\validate_production_167.json
python testing\b1_annotation.py freeze   --input testing\reports\b1_frozen_test_set_20261209\b1_production_kept.jsonl --out testing\reports\b1_frozen_test_set_20261209\freeze_production_167_candidate.json --version v2-b1-167-production-candidate
```

## قدم بعدی انسانی

دو annotator باید `annotation_worklist_production_167.csv` (یا نسخهٔ ۱۹۲) را مستقل پر کنند. kappa با `testing/b1_annotation.py kappa` روی ۵۸ نمونهٔ `kappa_sample_ids.json` محاسبه می‌شود.
