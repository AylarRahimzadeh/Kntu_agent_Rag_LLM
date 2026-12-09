# A2c — Metadata cleanup proposal (2026-12-09)

## وضعیت

**مورد ۱ (canonical dates) انجام شد** — commit `52ec5a6`، گزارش write: `../a2c_metadata_write_20261209/`.
**مورد ۲ (`doctorate-regulation-002`) هنوز منتظر تأیید صریح است.**
مورد ۳ (calendar) و merge کامل rebuild باز است.

- `manifest.csv` / `chunks.jsonl` / `final_database` برای مورد ۲ تغییر نکردند.
- dry-run فقط با `testing/metadata_edit.py` (بدون `--write`) اجرا شد.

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

وضعیت فعلی: `calendar` در manifest نیست؛ chunks مقدار `jalali` دارند.

گزینه‌ها:

- **A)** افزودن `calendar` به `EDITABLE_FIELDS` و نوشتن `jalali` برای همهٔ ۱۸۳ ردیف با یک write کنترل‌شده.
- **B)** افزودن ستون در `build_manifest.py` و اجرای rebuild — **توصیه نمی‌شود** تا merge کامل پیاده شود.
- **C)** نگه‌داشتن وضعیت فعلی و اتکا به `calendar=jalali` در chunks؛ ساده‌ترین ولی ناسازگار با `METADATA_SCHEMA`.

پیشنهاد: گزینه A در یک جلسهٔ write جدا، بعد از تأیید.

## ۴. `parent_doc_id` دو الحاقیه

`all-regulation_amendment-001` و `doctorate-regulation_amendment-001` والدشان در ۱۸۳ سند موجود نیست.
`parent_doc_id` فعلی `-` است و **قابل رفع بدون افزودن اسناد والد نیست**. هیچ حدسی زده نمی‌شود.

## ۵. `manifest_review.csv`

این فایل مشتق‌شده از نظر `approving_body` از قبل نسبت به manifest کهنه است (مثلاً `bachelor-regulation_amendment-001`).
پیشنهاد: بعد از تثبیت A2c، این mirror را از manifest بازتولید کن؛ فعلاً فقط `status` سند duplicate در A2b همگام شد.

## ۶. interlock جدید `build_manifest.py`

`build_manifest.py` حالا قبل از هر rebuild چک می‌کند که manifest دارای metadata تأییدشده/غنی‌شده نباشد. اگر باشد، با پیام واضح **abort** می‌کند:

```
REFUSING to overwrite .../manifest.csv ...
  extra columns: approval_date, amendment_date, effective_date, ...
  non-current rows: 1
  populated approving_body: 30
```

اجرای واقعی تست شد: `rc=1` و hash هر سه فایل `manifest.csv` / `manifest_review.csv` / `manifest_stats.json` بدون تغییر ماند.
برای rebuild عمدی، `--allow-metadata-loss` لازم است.

تست: `testing/tests/test_build_manifest_guard.py` — ۴ تست پاس.

**این interlock جای merge کامل را نمی‌گیرد**؛ merge واقعی (حفظ فیلدها در rebuild) همچنان در A2c باز است.

## ۷. dry-run

فایل: `dry_run.json`

| doc_id | changed_fields | before | after |
|---|---|---|---|
| `master-syllabus-091` | approval_date | `1395/1/17` | `1395/01/17` |
| `master-instruction-001` | approval_date | `1400/8/10` | `1400/08/10` |
| `doctorate-regulation-002` | approval_date, amendment_date | `1396/06/14`, `-` | `1395/01/17`, `1396/06/14` |

## ۸. وضعیت تأیید

- مورد ۱ (دو تاریخ canonical) ✅ انجام شد — commit `52ec5a6`.
- مورد ۲ (`doctorate-regulation-002`) هنوز نیاز به تأیید صریح دارد:

```text
APPROVE A2c: doctorate-regulation-002
```

- مورد ۳ (calendar) و merge کامل rebuild به تأیید/جلسهٔ جدا نیاز دارند.
