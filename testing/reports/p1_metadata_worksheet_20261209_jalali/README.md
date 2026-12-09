# P1 metadata review worksheet (Jalali)

تاریخ: ۲۰۲۶-۱۲-۰۹ (۱۴۰۵/۰۹/۱۸)
دامنه: ۱۱ سند `regulation` / `regulation_amendment` اولویت P1.
این worksheet فقط **پیشنهاد و شاهد** است؛ هیچ مقدار بدون شاهد پر نشده و هیچ
تغییری در `dataset-audit/manifest.csv`، `chunks.jsonl`، `final_database/` یا
`final_database_md/` انجام نشده است.

## تفاوت با نسخهٔ قبلی

- همهٔ تاریخ‌ها **Jalali** هستند؛ هیچ تبدیل Jalali↔Gregorian انجام نشده است.
- canonical date: `YYYY/MM/DD` شمسی.
- ستون‌های `approval_date` و `amendment_date` و `parent_doc_id` از هم جدا شده‌اند.
- `parent_approval_date` ذخیره نمی‌شود؛ API/UI آن را از `parent_doc_id` می‌خواند.
- `valid_until` و `effective_date` فقط در صورت وجود شاهد پر شده‌اند.

## فایل‌ها

| فایل | توضیح |
|---|---|
| `p1_worksheet.csv` | ۱۱ ردیف؛ یک ردیف برای هر سند P1 |
| `../metadata_gaps_20261209_jalali/metadata_fill_template.csv` | template کلی ۱۸۳ ردیفه با ستون‌های جدید |

## ستون‌ها

| ستون | معنی |
|---|---|
| `doc_id`, `title`, `doc_type`, `source_path`, `md_path` | مستقیم از manifest |
| `calendar` | ثابت `jalali` |
| `status_current`, `approval_date_manifest`, `duplicate_of`, `flags` | وضعیت فعلی manifest |
| `approval_date_proposed` | تاریخ تصویب خود سند (Jalali) |
| `amendment_date_proposed` | تاریخ تصویب الحاقیه/اصلاحیه (Jalali) |
| `effective_date_proposed`, `valid_until_proposed` | تاریخ اجرا/پایان اعتبار (Jalali) |
| `parent_doc_id_proposed` | شناسهٔ سند والد، فقط اگر در manifest موجود باشد |
| `amends_proposed`, `supersedes_proposed`, `superseded_by_proposed` | روابط حقوقی جدا از `parent_doc_id` |
| `approval_date_evidence`, `effective_date_evidence`, `relationship_evidence` | شاهد متنی (شماره خط Markdown) |
| `chunks_count` | تعداد chunk فعلی |
| `needs_review` | `yes` یعنی حداقل یک فیلد نیاز به تأیید انسان دارد |
| `needs_review_fields` | فیلدهای نیازمند بررسی |
| `notes` | توضیح تصمیم/تناقض manifest |

قرارداد: `-` یعنی «شاهد کافی برای یک مقدار قطعی وجود ندارد»؛ به‌معنای صفر یا
«بدون رابطه» قطعی نیست.

## چهار تاریخ اصلاح‌شده

| `doc_id` | manifest | پیشنهادی (Jalali) | شاهد |
|---|---|---|---|
| `all-regulation-001` | `1402/04/25` | `1402/07/01` | Markdown line 635 |
| `doctorate-regulation-001` | `1397/03/01` | `1398/03/21` | Markdown line 700 |
| `doctorate-regulation_amendment-001` | `1393/11/21` | `1394/02/01` | Markdown line 42 |
| `bachelor-master-regulation-001` | `1393/05/05` | `1393/04/25` | Markdown line 30 |

## تاریخ اجرا

فقط دو سند عبارت صریح «از تاریخ تصویب» دارند:

| `doc_id` | `effective_date` | شاهد |
|---|---|---|
| `bachelor-regulation-003` | `1402/06/01` | Markdown line 66 |
| `doctorate-regulation_amendment-001` | `1394/02/01` | Markdown line 42 |

برای بقیه، متن به «ابتدای نیمسال»، «سال تحصیلی»، «تاریخ ابلاغ» یا «ورودی سال»
اشاره دارد؛ چون تاریخ تقویمی صریح نیست، خالی (`-`) مانده و `needs_review=yes` است.
`valid_until` برای هیچ سند تاریخ پایان ندارد.

## معنی approval_date و amendment_date

- برای سند `regulation` معمولی: `approval_date` تاریخ تصویب خود سند است و
  `amendment_date` خالی می‌ماند مگر الحاقیهٔ مشخصی برای همان سند ثبت شود.
- برای سند `regulation_amendment`: خود سند یک الحاقیه است؛ بنابراین
  `approval_date` و `amendment_date` هر دو تاریخ تصویب همان الحاقیه‌اند.
- `parent_doc_id` سند والدِ الحاقیه است، نه تاریخ آن. `parent_approval_date`
  ذخیره نمی‌شود و API/UI آن را از ردیف والد می‌خواند.

## رابطه‌ها

هیچ‌کدام از ۱۱ سند رابطهٔ `amends` / `supersedes` / `superseded_by` با یک
`doc_id` موجود در manifest ندارد که قابل استخراج قطعی باشد. مواردی مثل «لغو کلی
مقررات قبلی» یا «بازبینی دستورالعمل قبلی» به سند مشخصی در manifest اشاره نمی‌کنند.
بنابراین این ستون‌ها خالی مانده‌اند و حدس زده نشده‌اند.

استثنا: `bachelor-regulation_amendment-001` با `duplicate_of` به
`all-regulation_amendment-001` وصل است. این رابطه در ستون `duplicate_of` ثبت
شده و در `superseded_by` تکرار نمی‌شود.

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
