# Supervisor metadata editor — Jalali write-on-copy

تاریخ: ۲۰۲۶-۱۲-۰۹ (۱۴۰۵/۰۹/۱۸)
دامنه: مسیر مشترک ویرایش metadata برای API/CLI/UI؛ همهٔ تست‌ها روی کپی انجام شد.

## ۱. سرویس مشترک

`KNTU-Agentic-RAG-Chatbot-main/backend/services/metadata_edit_service.py`

- اعتبارسنجی Jalali-only؛ هیچ تبدیل Jalali↔Gregorian ندارد.
- canonical: `YYYY/MM/DD`؛ ورودی `YYYY-MM-DD` فقط جداکننده است.
- سال `>= 1700` رد می‌شود.
- نبود تاریخ مجاز است (`-`/خالی).
- `valid_until >= effective_date` فقط اگر هر دو موجود باشند، با `jdatetime`.
- `status=superseded` بدون `superseded_by` → warning.
- `parent_doc_id` ناموجود → warning.
- `amends`/`supersedes`/`superseded_by` ناموجود → error.
- backup timestamp‌دار از manifest و همهٔ `knowledge/*.jsonl`، سپس atomic write.
- به‌روزرسانی رکوردهای `doc_id` در `chunks.jsonl`، `articles.jsonl` و
  `outline.jsonl` (هر فایلی که رکورد `doc_id` matching داشته باشد).
- `calendar=jalali` در رکوردهای JSONL.
- audit log JSONL: `dataset-audit/audit/metadata_edits.jsonl`.
- `reindex_pending=true` پس از write موفق.
- idempotent: patch یکسان دوباره backup/write نمی‌سازد.

## ۲. API

`PATCH /api/admin/dataset/{doc_id}/metadata`

- فقط `_require_super_admin` (role=admin و admin_level=super).
- فیلدهای مجاز: `approval_date`, `amendment_date`, `effective_date`,
  `valid_until`, `parent_doc_id`, `amends`, `supersedes`, `superseded_by`,
  `status`.
- خطای validation: HTTP 422 با `{errors, warnings}`.
- رکورد ناموجود: HTTP 404.
- پاسخ شامل `metadata_update`, `parent` (شامل `approval_date` والد) و
  `reindex_pending`.
- مسیر قدیمی sidecar (`PATCH /api/admin/dataset/{doc_id}`) نیز به supervisor
  محدود شد؛ ویرایش جدید از `/metadata` استفاده می‌کند.

## ۳. CLI

`testing/metadata_edit.py`

```powershell
python testing\metadata_edit.py --doc-id all-regulation-001 `
  --set approval_date=1402/07/01

python testing\metadata_edit.py --doc-id all-regulation-001 `
  --set approval_date=1402/07/01 --write --yes
```

- dry-run پیش‌فرض؛ `--write` نیازمند `--yes`.
- `--manifest`, `--knowledge-dir`, `--backup-root`, `--audit-log` برای کپی/تست.
- `--no-reindex-flag` برای تست کپی بدون تغییر state واقعی.
- همان سرویس مشترک API را صدا می‌زند.

## ۴. UI

- `DocumentMetadataModal` یک variant جدید `dataset` دارد:
  - تاریخ تصویب، تاریخ الحاقیه، تاریخ اجرا، اعتبار تا (همه Jalali)؛
  - `parent_doc_id` و نمایش فقط‌خواندنی `parent_approval_date` از ردیف والد؛
  - `amends`, `supersedes`, `superseded_by`, `status`؛
  - نمایش `reindex_pending`.
- دکمهٔ ویرایش در `DatasetPage` فقط برای `admin_level === 'super'` دیده می‌شود.
- variant قدیمی `document` برای صفحهٔ DocumentsPage حفظ شد.

## ۵. write-on-copy

کپی کامل `dataset-audit/manifest.csv` + `knowledge/*.jsonl` در temp ساخته شد:

`C:\Users\USER\AppData\Local\Temp\opencode\metadata_edit_copy_20261209_140023`

پچ تست:

| فیلد | مقدار |
|---|---|
| `approval_date` | `1402-07-01` → `1402/07/01` |
| `effective_date` | `1402/07/01` |
| `valid_until` | `1403/12/29` (فقط برای تست write) |
| target | `all-regulation-001` |

نتیجه:

| بررسی | نتیجه |
|---|---|
| dry-run بدون write | بله |
| backup manifest + knowledge | بله |
| canonicalization Jalali | `1402-07-01` → `1402/07/01` |
| manifest به‌روزرسانی شد | بله |
| ۱۹۹ chunk مربوط به سند به‌روزرسانی شد | بله |
| `calendar=jalali` در chunks | بله |
| articles/outline مرتبط | articles بله؛ outline برای این سند رکورد ندارد |
| audit log | بله |
| نوشتن دوباره idempotent | بله؛ backup دوم ساخته نشد |
| تاریخ میلادی `2024-03-20` | رد شد (`invalid_jalali_date`) |
| `parent_doc_id` ناموجود | warning، نه error |
| rollback از backup | بله |
| hash دیتاست واقعی | بدون تغییر |

## ۶. تست‌ها

- `tests/test_metadata_edit_service.py`: ۱۱ تست
- `tests/test_metadata_edit_api.py`: ۶ تست (شامل end-to-end روی کپی temp)
- `pytest` کامل بک‌اند: ۴۶۱ تست پاس
- build فرانت: موفق

## ۷. محدودیت

- هیچ write واقعی روی `dataset-audit/manifest.csv`، `knowledge/*.jsonl` یا
  `final_database*` انجام نشد.
- هیچ LLM/engine call انجام نشد.
- engine redeploy نشد.
