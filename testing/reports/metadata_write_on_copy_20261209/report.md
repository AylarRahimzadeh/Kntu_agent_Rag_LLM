# Validator `--write` test on a dataset copy

تاریخ: ۲۰۲۶-۱۲-۰۹ (۱۴۰۵/۰۹/۱۸)
هدف: تست backup، canonicalization، عدم تغییر ردیف‌های دیگر، idempotency و
rollback بدون هیچ write روی دیتاست واقعی.

## ورودی‌های کپی‌شده

پوشهٔ موقت:
`C:\Users\USER\AppData\Local\Temp\opencode\metadata_write_copy_20261209_130221`

| فایل | منبع | نقش |
|---|---|---|
| `manifest.csv` | `dataset-audit/manifest.csv` | کپی، فقط برای validator |
| `chunks.jsonl` | `dataset-audit/knowledge/chunks.jsonl` | کپی، فقط برای audit |
| سایر `knowledge/*.jsonl` | `dataset-audit/knowledge/*.jsonl` | کپی read-only |
| `filled.csv` | خروجی `metadata_audit.py` روی کپی | ورودی validator |

`metadata_audit.py` روی کپی اجرا شد و template جدید (۷ ستون، شامل
`superseded_by`) در پوشهٔ موقت ساخته شد. سپس چهار ردیف برای تست تغییر کرد:

| `doc_id` | تغییر |
|---|---|
| `all-regulation-001` | `effective_date=1402/07/01`، `valid_until=1403/12/29` (مقدار `valid_until` صرفاً برای تست write است و پیشنهاد metadata نیست) |
| `bachelor-regulation-003` | `effective_date=1402/06/01` |
| `doctorate-regulation_amendment-001` | `effective_date=1394/02/01` |
| `bachelor-regulation_amendment-001` | `status=archived` |

## Dry-run

دستور:

```powershell
python testing\metadata_validate.py --input <temp>\filled.csv --manifest <temp>\manifest.csv
```

نتیجه: `valid=true`، `errors=[]`، `rows=183`، و فایل ورودی بدون تغییر ماند.

## Write

دستور:

```powershell
python testing\metadata_validate.py --input <temp>\filled.csv --manifest <temp>\manifest.csv --write --yes
```

نتیجه:

| بررسی | نتیجه |
|---|---|
| backup ساخته شد | `filled.csv.bak.20261209_130222_625944` |
| محتوای backup با فایل قبل از write یکسان است | بله |
| `all-regulation-001.effective_date` | `2023-09-23` |
| `all-regulation-001.valid_until` | `2025-03-19` |
| `bachelor-regulation-003.effective_date` | `2023-08-23` |
| `doctorate-regulation_amendment-001.effective_date` | `2015-04-21` |
| `bachelor-regulation_amendment-001.status` | `archived` |
| ۱۷۹ ردیف دیگر دست‌نخورده | بله (مقایسهٔ ردیف‌به‌ردیف) |
| فایل `.tmp` باقی نماند | بله |

## Idempotency

اجرای دوبارهٔ همان دستور:

- خروجی `valid=true` و `errors=[]`.
- بایت‌های `filled.csv` دقیقاً برابر اجرای اول ماند.
- backup دوم ساخته شد (جمعاً ۲ backup) و backup اول overwrite نشد.

## Rollback

`filled.csv.bak.20261209_130222_625944` روی `filled.csv` کپی شد و بایت‌های فایل
دقیقاً به حالت قبل از write برگشت.

## عدم تغییر دیتاست واقعی

`sha256` فایل‌های واقعی قبل و بعد از تست یکسان بود:

| فایل | نتیجه |
|---|---|
| `dataset-audit/manifest.csv` | بدون تغییر |
| `dataset-audit/knowledge/chunks.jsonl` | بدون تغییر |

هیچ write واقعی روی `dataset-audit/`، `final_database/` یا
`final_database_md/` انجام نشد.

## نکته

`valid_until=1403/12/29` برای `all-regulation-001` فقط برای آزمودن
canonicalization ستون `valid_until` در کپی استفاده شد. این مقدار در worksheet
پیشنهاد نشده و در manifest واقعی وجود ندارد.
