# B1 — بازسازی برای کورپس production (تصمیم «ب»)

> **اصلاح مهم (2026-12-13):** ادعای قبلی «کورپس production جدول ندارد» غلط بود؛
> جست‌وجوی اولیه فقط فایل‌های سطح‌بالای `final_database_md` را دیده بود. اسناد
> درسی/جدولی production **از قبل وجود دارند** (مثلاً
> `Bachelar/فهرست دروس کارشناسی الکترونیک ۱۴۰۰.md` با ۲۸ خط جدول) و chunkهای
> آن‌ها هم ردیف‌های جدول را دارند. مشکل واقعی، **نقشهٔ اسناد B1** بود: ۱۲ سند
> eval با sha256/محتوا به doc_idهای production map نشده بودند.
>
> بعد از اصلاح نقشه: **۱۶۷ از ۱۹۲ سؤال معتبر**، `table_based=۲۰` (کامل)، و
> همهٔ quotaها برآورده می‌شوند. فقط ۲۵ سؤال از سه سند باقی مانده‌اند.

## وضعیت فعلی (audit)

abزار: `testing/b1_production_audit.py` → `b1_production_audit.json`

| مورد | مقدار |
|---|---|
| کل candidate v2 | ۱۹۲ |
| معتبر روی production | **۱۰۴** (۸۴ با شاهد + ۲۰ negative) |
| نیازمند حذف/جایگزینی | **۸۸** |
| کف total (≥۱۰۰) | ✅ ۱۰۴ |
| negative (≥۲۰) | ✅ ۲۰ (اما نیازمند تأیید «واقعاً بی‌پاسخ در ۱۸۳ سند») |
| multi_hop (≥۲۰) | ✅ ۲۸ |
| time_sensitive (≥۲۰) | ✅ ۴۹ |
| table_based (≥۲۰) | ❌ **۰** |

### ۸۸ سؤال حذف‌شده

| دسته | تعداد |
|---|---|
| numeric | ۶۷ |
| factual | ۱۲ |
| conditional | ۷ |
| multi_hop | ۲ |

| سند eval | تعداد سؤال |
|---|---|
| `4_OCR.md` | ۱۱ |
| `6_OCR.md` | ۱۰ |
| `10_text.md` | ۸ |
| `3_text.md` | ۸ |
| `11_text.md` | ۷ |
| `aeen_nameh_kahad.md` | ۶ |
| `7_text.md` | ۶ |
| `2_text.md` | ۶ |
| `14_text.md` | ۶ |
| `15_text.md` | ۶ |
| `7_OCR.md` | ۴ |
| `5_OCR.md` | ۳ |
| `12_text.md` | ۳ |
| `13_text.md` | ۳ |
| `4_text.md` | ۳ |

> همهٔ ۲۰ سؤال table_based از این اسناد بودند؛ برای همین ۲۰ سؤال جدولی جدید لازم است.

## چرا ۱۰۴ کافی نیست

- کف total و negative و multi_hop و time_sensitive برآورده می‌شود، ولی
  **table_based صفر** است؛ B1 بدون سؤال جدولی، ادعای «پوشش جدول» را از دست
  می‌دهد.
- ۸۸ حذف یعنی توزیع نوع سؤال (numeric غالب) به‌هم می‌ریزد؛ ارزیابی روی ۱۰۴
  سؤال باقی‌مانده از نظر آماری ضعیف‌تر است.

## طرح جایگزینی (پیشنهاد)

1. **۲۰ سؤال table_based** از جدول‌های اسناد production:
   - جدول‌های موجود در `dataset-audit/knowledge/chunks.jsonl` را پیدا کن
     (`chunk_kind=table` یا متن شامل ردیف‌های جدول).
   - برای هر جدول، ۱–۲ سؤال عددی با `evidence_quote` دقیق بساز.
2. **۶۸ سؤال دیگر** برای بازگرداندن توزیع ۱۹۲:
   - برای هر سؤال حذف‌شده، نزدیک‌ترین chunk production را با موتور بازیابی
     کن (همان topic)؛ از متن chunk سؤال/پاسخ بساز و `evidence_quote` را
     ذخیره کن.
   - label `source=ai_drafted_pending_human` تا در صف بازبینی انسانی قرار گیرد.
3. هر سؤال جدید باید:
   - `relevant` با `doc` = doc_id تولیدی و `node` = breadcrumb واقعی داشته باشد؛
   - `ground_truth_answer` کوتاه و مستقیماً از متن شاهد باشد؛
   - `table_based` / `time_sensitive` / `degree` را صریح داشته باشد.
4. بازبینی انسانی همان packet/kappa قبلی، روی مجموعهٔ جدید.

## یافتهٔ مهم: جدول در کورپس production وجود ندارد

بررسی `dataset-audit/knowledge/chunks.jsonl` (۱۸۶۱ chunk) و ۱۸۳ فایل
`final_database_md`:

- هیچ جدول markdown واقعی (خطوط `| ... |` با ردیف جداکننده) وجود ندارد؛
  ۰ chunk جدولی.
- جدول‌های eval corpus (`3_text.md`، `10_text.md`، ...) در تبدیل PDF به متن
  ساختارشان حفظ شده بود، ولی در production این ساختار از دست رفته است.

نتیجه: **۲۰ سؤال table_based قابل بازسازی از corpus فعلی نیست** مگر:

1. اسناد جدول‌دار به کورپس production اضافه شوند (تغییر دامنهٔ پایان‌نامه)، یا
2. `table_based` از B1-production حذف و به‌عنوان محدودیت مستند شود، یا
3. برچسب «table_based» به «list/numeric lookup» تنزل داده شود — که از نظر
   علمی درست نیست و توصیه نمی‌شود.

پیشنهاد: گزینهٔ ۲ + ثبت محدودیت، تا زمانی که اسناد جدول‌دار اضافه نشوند.

## وضعیت فعلی اجرا

- audit انجام شد و `b1_production_kept.jsonl` (۱۰۴ ردیف) ساخته شد.
- B2 baseline روی همین ۱۰۴ ردیف اجرا می‌شود تا عدد واقعی داشته باشیم؛
  نتیجهٔ آن مبنای مقایسهٔ بعد از جایگزینی ۸۸ سؤال است.
- generator جایگزینی هنوز نوشته نشده؛ ورودی انسانی (تأیید سؤال‌های جدید)
  unavoidable است.

## دستور بازتولید

```powershell
python testing\b1_production_audit.py
```

خروجی‌ها:

```
testing/reports/b1_frozen_test_set_20261209/
  b1_production_audit.json
  b1_production_kept.jsonl
  b1_production_drop.jsonl
```
