# A2c — Metadata cleanup proposal (2026-12-09)

## وضعیت

**A2c از نظر داده‌ای بسته شد:**

- مورد ۱ (canonical dates) ✅ `52ec5a6`
- مورد ۲ (`doctorate-regulation-002`) ✅ `540b0a4`
- merge کامل rebuild ✅ `7278bed`
- ستون `calendar` + backfill ✅ `73532ce` / `8960ee6`
- فقط `parent_doc_id` دو الحاقیه باز است (والدها در corpus نیستند).

گزارش write: `../a2c_metadata_write_20261209/`؛ گزارش calendar: `../a2c_calendar_backfill_20261209/`.

## ۱. دو تاریخ غیرcanonical خارج از P1

| doc_id | current | proposed | دلیل |
|---|---|---|---|
| `master-syllabus-091` | `1395/1/17` | `1395/01/17` | فقط zero-padding؛ مقدار تاریخی یکی است. |
| `master-instruction-001` | `1400/8/10` | `1400/08/10` | فقط zero-padding؛ مقدار تاریخی یکی است. |

dry-run: هر دو `changed=True` با فقط `approval_date`، بدون warning.

## ۲. تصمیم `doctorate-regulation-002`

متن خط ۶۰:

> «این شیوه نامه در جلسه ۱۳۹۵/۱/۱۷ ... به تصویب رسیده و در جلسه ۱۸- ۹۶ مورخ ۱۳۹۶/۰۶/۱۴ مورد بازنگری قرار گرفت»

| فیلد | current | proposed |
|---|---|---|
| `approval_date` | `1396/06/14` | `1395/01/17` |
| `amendment_date` | `-` | `1396/06/14` |

این تغییر **معنایی** است: تاریخ تصویب اولیه از تاریخ بازنگری جدا می‌شود. نیاز به تأیید مالک دیتاست دارد.
dry-run: `changed=True`، بدون warning.

## ۳. ستون `calendar` در manifest

✅ انجام شد: ستون `calendar` به manifest اضافه شد و `jalali` برای همهٔ ۱۸۳ ردیف و ۱۵۰۵ chunk / ۱۷۱ article / ۱۶۸ outline پر شد.
گزارش: `../a2c_calendar_backfill_20261209/` — commitهای `73532ce` و `8960ee6`.

## ۴. `parent_doc_id` دو الحاقیه

`all-regulation_amendment-001` و `doctorate-regulation_amendment-001` والدشان در ۱۸۳ سند موجود نیست.
`parent_doc_id` فعلی `-` است و **قابل رفع بدون افزودن اسناد والد نیست**. هیچ حدسی زده نمی‌شود.

**ثبت عدم موجودی:** `dataset-audit/parent_docs_missing.json` — شامل عنوان والد، تاریخ (در صورت وجود)، شاهد متنی، تصمیم `parent_doc_id=-` و اقدام بعدی.
سند والد `all-regulation_amendment-001` عنوان دارد ولی تاریخ تصویب مشخصی در corpus ندارد؛ والد `doctorate-regulation_amendment-001` تاریخ `1393/11/21` دارد ولی خودِ سند در corpus نیست.

## ۵. `manifest_review.csv`

این فایل مشتق‌شده از نظر `approving_body` از قبل نسبت به manifest کهنه است (مثلاً `bachelor-regulation_amendment-001`).
پیشنهاد: بعد از تثبیت A2c، این mirror را از manifest بازتولید کن؛ فعلاً فقط `status` سند duplicate در A2b همگام شد.

## ۶. `build_manifest.py`: interlock + merge

`build_manifest.py` قبل از هر rebuild چک می‌کند که manifest دارای metadata تأییدشده/غنی‌شده نباشد. اگر باشد، بدون flag با پیام واضح **abort** می‌کند:

```
REFUSING to overwrite .../manifest.csv ...
  extra columns: approval_date, amendment_date, effective_date, ...
  non-current rows: 1
  populated approving_body: 30
```

اجرای واقعی تست شد: `rc=1` و hash هر سه فایل `manifest.csv` / `manifest_review.csv` / `manifest_stats.json` بدون تغییر ماند.

دو مسیر عمدی:

- `--merge-approved-metadata`: metadata را از manifest قبلی با `source_path` (و fallback یکتای `sha256`) حفظ می‌کند؛ ستون‌های شناخته‌شده حفظ می‌شوند و تغییر `doc_id`/ستون ناشناخته warning می‌دهد.
- `--allow-metadata-loss`: rebuild تمیز با حذف metadata؛ فقط برای discard عمدی.

تست‌ها: `testing/tests/test_build_manifest_guard.py` (۴) + `testing/tests/test_build_manifest_merge.py` (۶) = **۱۰ passed**.

## ۷. dry-run

فایل: `dry_run.json`

| doc_id | changed_fields | before | after |
|---|---|---|---|
| `master-syllabus-091` | approval_date | `1395/1/17` | `1395/01/17` |
| `master-instruction-001` | approval_date | `1400/8/10` | `1400/08/10` |
| `doctorate-regulation-002` | approval_date, amendment_date | `1396/06/14`, `-` | `1395/01/17`, `1396/06/14` |

## ۸. وضعیت تأیید

- مورد ۱ (دو تاریخ canonical) ✅ انجام شد — commit `52ec5a6`.
- مورد ۲ (`doctorate-regulation-002`) ✅ انجام شد — commit `540b0a4` (بر اساس «ادامه بده»).
- merge کامل rebuild ✅ انجام شد — commit `7278bed` (`--merge-approved-metadata`).
- مورد ۳ (calendar column) تنها مورد باقی‌ماندهٔ A2c است و به تصمیم/backfill جدا نیاز دارد.
