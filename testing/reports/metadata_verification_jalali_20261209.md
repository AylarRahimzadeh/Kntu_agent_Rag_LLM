# Metadata verification — Jalali-only (2026-12-09)

دامنه: validator/template، سرویس ویرایش سوپروایزر، engine metadata.
هیچ write واقعی روی `dataset-audit/manifest.csv`، `knowledge/*.jsonl` یا
`final_database*` انجام نشد؛ هیچ pushای انجام نشد.

## ۱. Validator و template

- `metadata_validate.py` روی template جدید ۱۸۳ ردیفه:
  `valid=true`, `errors=[]`, `warnings=[]`, `calendar=jalali`.
- canonical date: `YYYY/MM/DD` شمسی.
- سال `>= 1700` → `gregorian_date_not_allowed`.
- missing date مجاز است.
- `status=superseded` بدون `superseded_by` → warning.
- `parent_doc_id` ناموجود → warning.
- `amends`/`supersedes`/`superseded_by` ناموجود → error.

نکتهٔ داده: دو ردیف manifest تاریخ نامعتبر داشتند
(`doctorate-form-003`: `1394/06/63` و `doctorate-form-004`: `1388/03/63`).
در template این‌ها به `-` تبدیل شدند تا نیازمند بازبینی باشند؛ manifest واقعی
تغییر نکرد.

## ۲. تست‌ها

| تست | نتیجه |
|---|---|
| backend `pytest -q` | **462 passed** |
| engine `test_source_metadata.py test_rag_prompt.py` | **8 passed, 1 skipped** |
| engine full (بدون test وابسته به pandas) | **244 passed, 1 deselected** |
| frontend `npm run build` | **موفق** |

تنها failure شناخته‌شده در engine full،
`test_generation_sweep.py::test_aggregate_reads_results` است که به نبود
`pandas` در محیط مربوط است، نه metadata.

## ۳. write-on-copy Jalali

گزارش کامل: `testing/reports/metadata_edit_jalali_20261209/report.md`

خلاصه:

| بررسی | نتیجه |
|---|---|
| dry-run بدون write | بله |
| backup manifest + knowledge | بله |
| canonicalization `1402-07-01` → `1402/07/01` | بله |
| به‌روزرسانی manifest | بله |
| به‌روزرسانی ۱۹۹ chunk سند | بله |
| `calendar=jalali` در chunks | بله |
| audit log | بله |
| idempotency | بله؛ backup دوم ساخته نشد |
| رد تاریخ میلادی | بله |
| parent warning | بله |
| rollback | بله |
| hash دیتاست واقعی | بدون تغییر |

## ۴. وضعیت repo

- branch: `feat/prompt-registry`
- commitهای این جلسه:
  - `fcf53d3` Jalali validator
  - `8d01313` Jalali template/worksheet
  - `00fe366` supervisor metadata editor
  - `8dc5035` engine/backend metadata propagation
  - commit نهایی همین گزارش
- working tree بعد از commit تمیز است.
- هیچ pushای انجام نشد.

## ۵. محدودیت‌ها

- هیچ LLM/engine call انجام نشد.
- engine redeploy نشد.
- `parent_approval_date` ذخیره نمی‌شود؛ API/UI آن را از `parent_doc_id` می‌خوانند.
- فیلدهای legacy `year`/`approving_body`/`topic` هنوز از API قدیمی sidecar
  (فقط supervisor) قابل ویرایش‌اند، اما در modal جدید DatasetPage نیستند.
