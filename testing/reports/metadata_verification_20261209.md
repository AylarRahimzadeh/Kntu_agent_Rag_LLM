# Metadata tooling verification — 2026-12-09

دامنه: validator/template metadata، بدون LLM و بدون engine call.
هیچ write واقعی روی `dataset-audit/`، `final_database/` یا `final_database_md/`
انجام نشد و هیچ pushای صورت نگرفت.

## ۱. تست‌های فوکوس metadata

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
python -m pytest tests\test_metadata_tools.py tests\test_metadata_write_on_copy.py -q
```

نتیجه: `23 passed`.

پوشش:

- parse تاریخ Gregorian/Jalali و ارقام فارسی/عربی؛
- canonicalization به `YYYY-MM-DD`؛
- `valid_until >= effective_date`؛
- `status` مجاز؛
- `doc_id` موجود در manifest؛
- `amends` / `supersedes` / `superseded_by` معتبر؛
- پشتیبانی از `doc_id:aN`؛
- الزام `superseded_by` برای `status=superseded`؛
- dry-run بدون تغییر فایل؛
- `--write` بدون `--yes` رد می‌شود؛
- write روی کپی: backup، canonicalization، عدم تغییر ردیف‌های دیگر، idempotency، rollback.

## ۲. pytest کامل بک‌اند

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
$env:PYTHONIOENCODING = "utf-8"
python -m pytest -q
```

نتیجه: `443 passed, 1 warning` (warning مربوط به Starlette/httpx است و به این
تغییرات ربطی ندارد). baseline قبل از این جلسه ۴۳۴ تست بود.

## ۳. dry-run روی template جدید

```powershell
cd D:\Thesis\kntu-rag-release
python testing\metadata_validate.py `
  --input testing\reports\metadata_gaps_20261209_125828\metadata_fill_template.csv `
  --manifest dataset-audit\manifest.csv
```

نتیجه:

```json
{
  "dry_run": true,
  "canonical_date_format": "YYYY-MM-DD (Gregorian)",
  "rows": 183,
  "errors": [],
  "valid": true
}
```

## ۴. write-on-copy

گزارش کامل: `testing/reports/metadata_write_on_copy_20261209/report.md`

خلاصه:

| بررسی | نتیجه |
|---|---|
| backup ساخته شد | بله |
| backup با فایل قبل از write یکسان است | بله |
| تاریخ‌های Jalali به Gregorian canonical تبدیل شدند | بله |
| ۱۷۹ ردیف دیگر دست‌نخورده ماندند | بله |
| اجرای دوباره idempotent بود | بله |
| backup دوم ساخته شد و backup اول overwrite نشد | بله |
| rollback از backup فایل را به حالت اول برگرداند | بله |
| hash فایل‌های واقعی manifest/chunks تغییر نکرد | بله |

## ۵. سلامت دیتاست واقعی

- `dataset-audit/manifest.csv`: بدون تغییر (tracked و clean).
- `dataset-audit/knowledge/chunks.jsonl`: بدون تغییر (tracked و clean).
- `bachelor-regulation_amendment-001`: هنوز `status=current`،
  `duplicate_of=all-regulation_amendment-001`، `flags=duplicate` و `chunks=0`.
- هیچ فایل `.bak` یا `.tmp` در `dataset-audit/` باقی نمانده است.
- working tree بعد از commitهای این جلسه تمیز است (به‌جز همین گزارش قبل از commit).

## ۶. محدودیت‌ها

- هیچ LLM/engine call انجام نشد.
- هیچ prompt/policy/engine code تغییر نکرد.
- engine redeploy نشد.
- PE-T12b و verifier واقعی شروع نشد.
- هیچ pushای انجام نشد.
