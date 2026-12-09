# P1 metadata review worksheet

تاریخ: ۲۰۲۶-۱۲-۰۹ (۱۴۰۵/۰۹/۱۸)
دامنه: ۱۱ سند `regulation` / `regulation_amendment` اولویت P1.
این worksheet فقط **پیشنهاد و شاهد** است؛ هیچ مقدار بدون شاهد پر نشده و هیچ
تغییری در `dataset-audit/manifest.csv`، `chunks.jsonl`، `final_database/` یا
`final_database_md/` انجام نشده است.

## فایل‌ها

| فایل | توضیح |
|---|---|
| `p1_worksheet.csv` | ۱۱ ردیف؛ یک ردیف برای هر سند P1 |
| `bachelor-regulation_amendment-001.md` | گزارش تصمیم سند بدون chunk (duplicate) |

## ستون‌ها

| ستون | معنی |
|---|---|
| `doc_id`, `title`, `doc_type`, `source_path`, `md_path` | مستقیم از manifest |
| `status_current`, `approval_date_manifest`, `duplicate_of`, `flags` | وضعیت فعلی manifest |
| `chunks_count` | تعداد chunk فعلی در `knowledge/chunks.jsonl` |
| `approval_date_proposed` | تاریخ تصویب پیشنهادی به فرمت canonical `YYYY-MM-DD` (Gregorian) |
| `proposed_status`, `proposed_effective_date`, `proposed_valid_until` | مقدار پیشنهادی برای template نهایی |
| `proposed_amends`, `proposed_supersedes`, `proposed_superseded_by` | رابطهٔ پیشنهادی؛ فقط در صورت وجود `doc_id` قابل شناسایی |
| `approval_date_evidence`, `effective_date_evidence`, `relationship_evidence` | شاهد متنی (شماره خط Markdown) |
| `needs_review` | `yes` یعنی حداقل یک فیلد نیاز به تأیید انسان دارد |
| `needs_review_fields` | فیلدهای نیازمند بررسی |
| `notes` | توضیح تصمیم/تناقض manifest |

قرارداد: `-` یعنی «شاهد کافی برای یک مقدار قطعی وجود ندارد»؛ به‌معنای صفر یا
«بدون رابطه» قطعی نیست. برای همین همهٔ ردیف‌ها `needs_review=yes` دارند.

## خلاصهٔ پیشنهادها

### تاریخ تصویب

چهار سند در manifest تاریخ غیر از تاریخ تصویب دارند (تاریخ نامه/بخشنامه یا تاریخ
سند والد). پیشنهاد اصلاح با شاهد:

| `doc_id` | manifest | پیشنهادی (canonical) | شاهد |
|---|---|---|---|
| `all-regulation-001` | `1402/04/25` | `2023-09-23` (۱۴۰۲/۰۷/۰۱) | Markdown line 635 |
| `doctorate-regulation-001` | `1397/03/01` | `2019-06-11` (۱۳۹۸/۰۳/۲۱) | Markdown line 700 |
| `doctorate-regulation_amendment-001` | `1393/11/21` | `2015-04-21` (۱۳۹۴/۰۲/۰۱) | Markdown line 42 |
| `bachelor-master-regulation-001` | `1393/05/05` | `2014-07-16` (۱۳۹۳/۰۴/۲۵) | Markdown line 30 |

برای هفت سند دیگر، `approval_date_manifest` با متن Markdown هم‌خوان است و بدون
تغییر پیشنهاد می‌شود.

### تاریخ اجرا

فقط دو سند عبارت صریح «از تاریخ تصویب» دارند و `effective_date` آن‌ها برابر
تاریخ تصویب پیشنهاد می‌شود:

| `doc_id` | `proposed_effective_date` | شاهد |
|---|---|---|
| `bachelor-regulation-003` | `2023-08-23` (۱۴۰۲/۰۶/۰۱) | Markdown line 66: «از تاریخ تصویب لازم‌الاجرا است» |
| `doctorate-regulation_amendment-001` | `2015-04-21` (۱۳۹۴/۰۲/۰۱) | Markdown line 42: تصویب نهایی و «الزام‌الاجراست» |

برای بقیه، متن به «ابتدای نیمسال»، «سال تحصیلی»، «تاریخ ابلاغ» یا «ورودی سال»
اشاره دارد؛ چون تاریخ تقویمی صریح نیست، `effective_date` خالی (`-`) مانده و
`needs_review=yes` است. `valid_until` برای هیچ سند تاریخ پایان ندارد.

### رابطه‌ها

هیچ‌کدام از ۱۱ سند رابطهٔ `amends` / `supersedes` / `superseded_by` با یک
`doc_id` موجود در manifest ندارد که قابل استخراج قطعی باشد. مواردی مثل «لغو کلی
مقررات قبلی» یا «بازبینی دستورالعمل قبلی» به سند مشخصی در manifest اشاره نمی‌کنند.
بنابراین این ستون‌ها خالی مانده‌اند و حدس زده نشده‌اند.

استثنا: `bachelor-regulation_amendment-001` با `duplicate_of` به
`all-regulation_amendment-001` وصل است. این رابطه در ستون `duplicate_of` ثبت
شده و در `superseded_by` تکرار نمی‌شود (تکرار با supersession یکی نیست).

## سند بدون chunk

`bachelor-regulation_amendment-001` تنها سند P1 بدون chunk است. بررسی کامل در
`bachelor-regulation_amendment-001.md` آمده است:

- `sha256` آن با `all-regulation_amendment-001` یکسان است.
- `duplicate_of` و `flags=duplicate` در manifest ثبت شده‌اند.
- `build_knowledge_base.py` ردیف‌های دارای `duplicate_of` را از ساخت knowledge
  حذف می‌کند؛ بنابراین chunk=0 با طراحی سازگار است.
- پیشنهاد: `status=archived` و حفظ `duplicate_of`؛ بدون rebuild و بدون حذف فایل.

## آمار chunk

| سند | chunk |
|---|---:|
| `all-regulation_amendment-001` | ۳۳ |
| `all-regulation-001` | ۱۹۹ |
| `all-regulation-002` | ۱۱ |
| `bachelor-regulation_amendment-001` | ۰ |
| `bachelor-regulation-001` | ۱۱ |
| `bachelor-regulation-002` | ۱۸ |
| `bachelor-regulation-003` | ۱۲ |
| `doctorate-regulation-001` | ۷۸ |
| `doctorate-regulation_amendment-001` | ۳ |
| `doctorate-regulation-002` | ۶ |
| `bachelor-master-regulation-001` | ۶ |

## محدودیت‌ها

- هیچ LLM یا engine call انجام نشد.
- هیچ write واقعی روی manifest/chunks/final_database انجام نشد.
- این worksheet جای تأیید انسانی را نمی‌گیرد؛ قبل از هر write واقعی باید
  `needs_review_fields` توسط مالک دیتاست تأیید شود.
- تاریخ‌های پیشنهادی canonical (Gregorian) هستند؛ مقدار اصلی Jalali در ستون
  `approval_date_manifest` و شاهد متنی حفظ شده است.
