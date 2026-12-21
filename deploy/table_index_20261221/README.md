# ایندکس موازی جدول‌محور (phase3-v2-table)

## فایل آماده

```
dataset-audit/knowledge_table/chunks_table.jsonl
```

- ۳۴۹۱ رکورد: ۱۸۶۱ قطعهٔ اصلی + ۱۶۳۰ قطعهٔ ردیف جدولی.
- ۴۲ سند دارای جدول.
- SHA256: `0177d27d43594a3a4206efaae4ff351ef0d90800de528e12598d91f2daf62738`
- `dataset-audit/knowledge/chunks.jsonl` و ایندکس `phase3-v1` دست‌نخورده‌اند.

## روش ایمن: یک نمونهٔ Kaggle دوم (موازی)

برای اینکه ایندکس فعلی production آسیب نبیند، این فایل را در یک نمونهٔ Kaggle جداگانه اجرا کن:

1. فایل `chunks_table.jsonl` را به‌عنوان Dataset جدید (مثلاً `kntu-table-chunks`) آپلود کن.
2. یک نوتبوک Kaggle دوم از `final-backend-server.ipynb` بساز (نمونهٔ اول `phase3-v1` را نگه دارد).
3. در سلول ۴ مقدار `CHUNKS_FILE` را به مسیر فایل جدید بده:
   `"/kaggle/input/kntu-table-chunks/chunks_table.jsonl"`
4. در سلول ۸ مقدار `EXPECTED_CORPUS_HASH` را به `"0177d27d4359"` تغییر بده (یا برای تست عمدی `""`).
5. `MODE="phase3"` و `FRESH_INDEX=True` بگذار و با یک ngrok/دامنهٔ جدا اجرا کن.
6. در این نمونه، تنظیمات را روی ParsBERT/SaforA نگه دار (مثل نمونهٔ اصلی).

## ارزیابی A/B

بعد از بالا آمدن URL دوم، به من بده تا:

- ۲۰ سؤال جدولی را روی ایندکس جدید بسنجم؛
- ۱۴۷ سؤال غیرجدولی را برای کنترل عدم رگرسیون بسنجم؛
- A5 smoke را اجرا کنم؛
- فقط در صورت بهبود جدولی و عدم افت غیرجدولی، پیشنهاد جایگزینی بدهم.

## Rollback

نمونهٔ اول (`phase3-v1`) و فایل `dataset-audit/knowledge/chunks.jsonl` دست‌نخورده می‌مانند؛ برگشت فوری با استفاده از همان URL اول است.
