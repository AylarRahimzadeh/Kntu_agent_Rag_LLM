# بررسی سند بدون chunk: `bachelor-regulation_amendment-001`

تاریخ بررسی: ۲۰۲۶-۱۲-۰۹ (۱۴۰۵/۰۹/۱۸)
دامنه: read-only؛ هیچ فایل manifest، chunk، `final_database` یا `final_database_md`
تغییر نکرد و هیچ chunk/indexای rebuild نشد.

## ۱. ردیف manifest

| فیلد | مقدار |
|---|---|
| `doc_id` | `bachelor-regulation_amendment-001` |
| `title` | آئین نامه تسهیلات آموزشی دانشجویان شاهد و ایثارگر ضمیمه آئین نامه آموزشی دوره‌های کاردانی، کارشناسی ناپیوسته و پیوسته، کارشناسی ارشد و دکتری تخصصی |
| `doc_type` | `regulation_amendment` |
| `status` | `current` |
| `approval_date` | `1393/9/4` |
| `effective_date` | `-` |
| `valid_until` | `-` |
| `amends` | `-` |
| `supersedes` | `-` |
| `superseded_by` | `-` |
| `duplicate_of` | `all-regulation_amendment-001` |
| `flags` | `duplicate` |
| `sha256` | `f516c1fd96cf700d44aea3e5999abf4c52a50f7c5551f66ddd48a5929cb26fbd` |
| `source_path` | `Bachelar/آیین‌نامه تسهیلات آموزشی شاهد و ایثارگر.pdf` |
| `md_path` | `Bachelar/آیین‌نامه تسهیلات آموزشی شاهد و ایثارگر.md` |

## ۲. وجود فایل‌ها

| بررسی | نتیجه |
|---|---|
| فایل PDF در `final_database` | موجود است (۲۰٬۱۰۶٬۲۸۲ بایت) |
| فایل Markdown در `final_database_md` | موجود است (۲۲٬۸۷۱ بایت) |
| front matter Markdown | `source_sha256` برابر با manifest؛ `converter: reused:2_OCR` |

## ۳. وضعیت chunk

| سند | تعداد chunk |
|---|---:|
| `bachelor-regulation_amendment-001` | ۰ |
| `all-regulation_amendment-001` | ۳۳ |

این سند در audit به‌عنوان `missing_from_chunks` گزارش شده است، اما صفر بودن
chunk تصادفی یا ناشی از خطای پارسر نیست:

- `duplicate_of` پر است (`all-regulation_amendment-001`) و `flags` شامل `duplicate` است.
- `dataset-audit/build_knowledge_base.py` (خطوط ۶۰۰–۶۰۱) ردیف‌هایی را که
  `duplicate_of` دارند از ساخت knowledge حذف می‌کند:
  `duplicate_ids = {row["doc_id"] for row in rows if str(row.get("duplicate_of") or "").strip()}`
  و سپس `rows = [row for row in rows if row["doc_id"] not in duplicate_ids]`.
- در نتیجه، نبود chunk برای این سند با طراحی فعلی سازگار است.

## ۴. بررسی تکرار

| شاهد | مقدار |
|---|---|
| `sha256` نسخهٔ `Bachelar/` | `f516c1fd96cf700d44aea3e5999abf4c52a50f7c5551f66ddd48a5929cb26fbd` |
| `sha256` نسخهٔ `aLL/` | `f516c1fd96cf700d44aea3e5999abf4c52a50f7c5551f66ddd48a5929cb26fbd` |
| نتیجه | فایل PDF در دو مسیر، byte-identical است |
| front matter هر دو Markdown | `source_sha256` یکسان؛ `converter` یکسان (`reused:2_OCR`) |
| `duplicate_of` در manifest | `all-regulation_amendment-001` |

نتیجه: این سند **نسخهٔ تکراری** سند `all-regulation_amendment-001` است، نه یک
اصلاحیهٔ مستقل و نه یک سند ناقص.

## ۵. تصمیم

**گزینهٔ ۲ انتخاب می‌شود: duplicate است.**

- سند معتبر و قابل خواندن است، اما محتوای آن با `all-regulation_amendment-001`
  یکسان است؛ chunk کردن آن باعث تکرار نتایج بازیابی می‌شود.
- سند خالی/نامعتبر نیست؛ بنابراین گزینهٔ ۳ (archived/حذف به‌دلیل خرابی) رد می‌شود.
- نیازی به rebuild chunk/index نیست. در هر rebuild آینده باید قاعدهٔ حذف
  `duplicate_of` حفظ شود.

## ۶. پیشنهاد metadata

| فیلد | مقدار پیشنهادی | دلیل |
|---|---|---|
| `status` | `archived` | سند تکراری نباید به‌عنوان سند جاری و قابل ایندکس دیده شود |
| `duplicate_of` | `all-regulation_amendment-001` | بدون تغییر؛ رابطهٔ اصلی تکرار |
| `flags` | `duplicate` | بدون تغییر |
| `approval_date` | `1393/9/4` (canonical: `2014-11-25`) | شاهد: خط ۲۰۱ Markdown، تصویب در جلسه مورخ ۹۳/۹/۴ |
| `effective_date` | `-` | هیچ عبارت صریح «لازم‌الاجرا از تاریخ …» در متن پیدا نشد |
| `valid_until` | `-` | تاریخ پایان اعتبار در متن ذکر نشده است |
| `amends` | `-` | سند والد با `doc_id` مشخص در manifest قابل شناسایی نیست؛ حدس زده نمی‌شود |
| `supersedes` | `-` | رابطهٔ مشخص با `doc_id` دیگر در manifest وجود ندارد |
| `superseded_by` | `-` | رابطهٔ تکرار با `duplicate_of` بیان می‌شود، نه با supersession |

نکته: چون template نهایی فقط ستون `superseded_by` را دارد و `duplicate_of` را ندارد،
برای این سند `superseded_by` خالی می‌ماند و `duplicate_of` در manifest حفظ می‌شود.
پر کردن `superseded_by` با `all-regulation_amendment-001` این دو رابطهٔ متفاوت
(تکرار در برابر جایگزینی) را قاطی می‌کند.

## ۷. اقدامات انجام‌شده / انجام‌نشده

انجام شد:
- بررسی read-only ردیف manifest، فایل‌های PDF/Markdown، hash و chunks.
- ثبت تصمیم و پیشنهاد metadata در این گزارش.

انجام نشد (عمدی):
- هیچ فایلی حذف یا جابه‌جا نشد.
- هیچ ردیفی در manifest/chunks تغییر نکرد.
- هیچ chunk یا indexای rebuild نشد.
- هیچ write واقعی روی دیتاست انجام نشد.
