# Engine/backend Jalali metadata propagation

تاریخ: ۲۰۲۶-۱۲-۰۹ (۱۴۰۵/۰۹/۱۸)
دامنه: انتقال فیلدهای جدید metadata به source card، indexer و prompt live؛
بدون redeploy و بدون LLM/engine call.

## تغییرات

### Engine

- `serving/engine_manager.py` (`_to_source`):
  - `approval_date`, `amendment_date`, `effective_date`, `valid_until`,
    `parent_doc_id`, `superseded_by`, `calendar=jalali`.
- `serving/phase3_indexer.py`:
  - `amendment_date` و `parent_doc_id` به metadata چانک اضافه شدند؛
  - `calendar` از قبل `jalali` بود و حفظ شد.
- `modules/vector_store/chroma_store.py`:
  - defaultهای `amendment_date`, `parent_doc_id`, `calendar=jalali`.
- `modules/generation/rag_prompt.py`:
  - header منبع حالا `اصلاحیه`، `اعتبار تا` و `سند والد` را نشان می‌دهد؛
  - تاریخ‌ها به‌صورت Jalali و بدون تبدیل نمایش داده می‌شوند.
- `pipeline/rag_orchestrator.py`:
  - فیلدهای جدید در `_regulation_metadata` حفظ می‌شوند.

### Backend

- `services/source_metadata.py`:
  - حذف کامل `_jalali_to_gregorian`؛
  - `parse_date` فقط Jalali؛ سال `>= 1700` نامعتبر؛
  - `is_expired` با `jdatetime.date.today()`;
  - `validity_fields` شامل `amendment_date`, `parent_doc_id` و تاریخ‌های Jalali.
- `services/rag_service.py`:
  - `amendment_date` و `parent_doc_id` در source card.
- `schemas.Source`:
  - `amendment_date`, `parent_doc_id` (در commit سرویس/UI ثبت شد).
- `generation_service`/`policy_prompt` از `validity_fields` استفاده می‌کنند؛
  بنابراین header زنده همان فیلدها را نشان می‌دهد.

### Snapshot

`tests/fixtures/prompts/structured_cases.json` و `cases.json` که هنوز تاریخ
میلادی داشتند (`2099-12-31`, `2020-01-01`) به تاریخ Jalali
(`1420/12/29`, `1398/12/29`) تغییر کردند. سپس همهٔ snapshotهای structured و
stable/policy با snapshot writer بازتولید شدند. این تغییر مورد انتظار است چون
header منبع فیلدهای جدید را نشان می‌دهد و دیگر تاریخ میلادی در fixtureها نیست.

## تست‌ها

| تست | نتیجه |
|---|---|
| backend `pytest -q` | ۴۶۲ passed |
| engine `tests/test_source_metadata.py tests/test_rag_prompt.py` | ۸ passed, ۱ skipped |
| engine full `pytest -q` | ۲۴۴ passed، ۱ failed به‌دلیل نبود `pandas` در `test_generation_sweep.py` (نامرتبط) |
| frontend build | موفق |

## محدودیت‌ها

- هیچ engine redeploy انجام نشد.
- هیچ LLM/engine call انجام نشد.
- هیچ write واقعی روی manifest/chunks انجام نشد.
- `pandas` در محیط فعلی نصب نیست؛ failure مربوط به aggregate evaluation است،
  نه metadata.
