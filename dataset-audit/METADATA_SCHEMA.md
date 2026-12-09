# اسکیمای فراداده — سطح سند و سطح چانک

نسخهٔ ۱ · فاز ۱ · تاریخ: ۱۴۰۵/۰۹/۱۲

این سند «قرارداد» است: هر فیلد، نوع، مقادیر مجاز و منبع تولید. `manifest.csv` نمونهٔ
سطح سند است؛ فیلدهای سطح چانک در فاز ۲ پر می‌شوند.

---

## ۱. سطح سند (`manifest.csv`)

| فیلد | نوع | مقادیر مجاز / قالب | منبع |
|---|---|---|---|
| `doc_id` | string | `<degree>-<type>-<NNN>` مثل `master-form-003` | تولید قطعی، پایدار |
| `source_path` | string | مسیر نسبی در `final_database` | فایل |
| `md_path` | string | مسیر نسبی در `final_database_md` | تبدیل |
| `sha256` | string | ۶۴ hex | فایل |
| `ext` | enum | `.pdf` `.doc` `.docx` `.jpg` | فایل |
| `bytes` | int | — | فایل |
| `pages` | int? | — | فرادادهٔ تبدیل |
| `degree` | list | `bachelor` `master` `doctorate` `all` (با `|` جدا) | فولدر + بازبینی |
| `degree_all` | bool | `yes/no` | محاسبه |
| `doc_type` | enum | `regulation` `regulation_amendment` `instruction` `form` `syllabus` `curriculum` `guide` | قواعد + استثناها |
| `audience` | list | `student` `applicant` `faculty` `all` | قواعد |
| `track` | enum? | `communication` `control` `electronics` `medical` `power` `shared` | فولدر سیلابس |
| `title` | string | فارسی/انگلیسی | H1 → خط عنوان → نام فایل |
| `year` | int? | ۱۳xx/۱۴xx؛ `-` اگر مقرره سال ندارد | پرتکرارترین سال غیر از ۱۳۰۷ |
| `article_count` | int | ۰ اگر ماده‌محور نیست | پارسر |
| `note_count` | int | تعداد «تبصره» | پارسر |
| `content_mode` | enum | `text` `image` | فرانت‌متر مارک‌داون |
| `status` | enum | `current` `superseded` `archived` `amended` `draft` | بازبینی |
| `approving_body` | string | `-` تا زمان استخراج | فاز ۲ |
| `calendar` | enum | ثابت `jalali` | قرارداد |
| `approval_date` | string? | Jalali `YYYY/MM/DD` یا `-` | متن سند |
| `amendment_date` | string? | Jalali `YYYY/MM/DD` یا `-` | متن الحاقیه/اصلاحیه |
| `effective_date` | string? | Jalali `YYYY/MM/DD` یا `-` | متن سند |
| `valid_until` | string? | Jalali `YYYY/MM/DD` یا `-` | متن سند |
| `parent_doc_id` | string? | `doc_id` سند والد یا `-` | رابطهٔ الحاقیه |
| `amends` | string? | `doc_id` یا `-` | رابطهٔ حقوقی |
| `supersedes` | string? | `doc_id` یا `-` | رابطهٔ حقوقی |
| `superseded_by` | string? | `doc_id` یا `-` | رابطهٔ حقوقی |
| `duplicate_of` | string? | `doc_id` نسخهٔ اصلی | هش یکسان |
| `flags` | list | `duplicate` `image doc` `broken_font` `doc_type guessed` … | کیفیت |

### قاعدهٔ تاریخ

- همهٔ تاریخ‌ها **شمسی** هستند؛ canonical: `YYYY/MM/DD`.
- ورودی `YYYY-MM-DD` فقط از نظر جداکننده پذیرفته می‌شود؛ همان تاریخ شمسی
  است و هیچ تبدیل Jalali↔Gregorian انجام نمی‌شود.
- سال `>= 1700` میلادی است و رد می‌شود.
- نبود تاریخ مجاز است (`-` یا خالی).
- `parent_approval_date` ذخیره نمی‌شود؛ API/UI آن را از `parent_doc_id` و ردیف
  والد می‌خواند.

### توزیع فعلی

| نوع | تعداد |
|---|---|
| `syllabus` | ۹۱ |
| `guide` | ۲۹ |
| `form` | ۲۷ |
| `curriculum` | ۲۳ |
| `regulation` | ۸ |
| `regulation_amendment` | ۳ |
| `instruction` | ۲ |
| **جمع** | **۱۸۳** |

---

## ۲. سطح چانک (فاز ۲)

هر ماده/تبصره = یک واحد معنایی. فیلدهای اجباری با ✅.

| فیلد | نوع | توضیح |
|---|---|---|
| ✅ `chunk_id` | string | `<doc_id>:a<article>[:n<note>][:c<clause>]` |
| ✅ `node_id` | string | گرهٔ ساختاری؛ برای ماده: `<doc_id>:a12` |
| `parent_id` | string? | `doc_id` یا `node_id` بخش بالاتر |
| `prev_id` / `next_id` | string? | مادهٔ قبل/بعد |
| ✅ `doc_id` | string | ارجاع به manifest |
| `article_no` | int? | شمارهٔ ماده |
| `note_no` | int? | شمارهٔ تبصره |
| `clause_no` | int? | شمارهٔ بند |
| ✅ `text` | string | متن واحد |
| `vector_text` | string | breadcrumb + متن (برای embedding) |
| ✅ `degree` | list | مثل سند، اما می‌تواند در سطح ماده محدودتر شود |
| `degree_all` | bool | — |
| `doc_type` | enum | از سند |
| `audience` | list | از سند |
| `track` | enum? | از سند |
| `topic` | list | `آموزشی` `پژوهشی` `شهریه` `انتظامی` `پذیرش` `پایان‌نامه` `تقویم` |
| `approving_body` | string | شورای دانشگاه / هیئت امنا / … |
| `calendar` | enum | ثابت `jalali` |
| `approval_date` | string? | Jalali `YYYY/MM/DD` |
| `amendment_date` | string? | Jalali `YYYY/MM/DD` (الحاقیه) |
| `effective_date` | string? | Jalali `YYYY/MM/DD` (تاریخ اجرا) |
| `valid_until` | string? | Jalali `YYYY/MM/DD` (اعتبار) |
| `status` | enum | `current` `superseded` `archived` `amended` `draft` |
| `parent_doc_id` | string? | `doc_id` سند والد |
| `supersedes` / `superseded_by` | string? | `doc_id` یا `doc_id:aN` |
| `keywords` | list | استخراج‌شده + دستی |
| `cross_refs` | list | `node_id`هایی که این چانک به آن‌ها ارجاع می‌دهد |
| `page` | int? | صفحهٔ منبع (نیازمند نشانگر صفحه در مارک‌داون) |
| `source_path` / `sha256` | string | ردیابی |
| `content_mode` | enum | `text` `image` |
| `image_url` | string? | برای اسناد تصویری |

### قاعدهٔ ساخت چانک

1. ماده کوتاه‌تر از ۵۱۲ توکن → یک چانک.
2. بلندتر → تقسیم فقط روی مرز **بند**؛ هر تکه `part/total_parts` و سرآغاز ماده.
3. **هرگز** دو ماده در یک چانک.
4. تبصره چانک مستقل با `parent_id` به ماده.
5. جدول‌ها گرهٔ `table` جدا.

---

## ۳. ذخیره در Chroma

Chroma فقط مقدار اسکالر می‌پذیرد. قواعد:

| فیلد | ذخیره |
|---|---|
| `degree` | یک مقدار اسکالر `degree_primary` + `degree_all: bool` |
| لیست‌ها (`keywords`, `cross_refs`, `audience`) | رشتهٔ JSON (`json.dumps(..., ensure_ascii=False)`) |
| `page`, `article_no` | int |

نمونهٔ فیلتر:

```python
where = {"$and": [
    {"status": "current"},
    {"$or": [{"degree_primary": {"$in": [degree]}}, {"degree_all": True}]},
    {"doc_type": {"$in": ["regulation", "regulation_amendment", "instruction"]}},
]}
```

---

## ۴. فراداده‌هایی که هنوز کامل نشده‌اند

| فیلد | وضعیت |
|---|---|
| `approving_body` | استخراج خودکار شد (۱۳ سند مقرره‌ای + انتشار در چانک‌ها) |
| `approval_date` | برای ۱۳/۱۳ سند مقرره‌ای استخراج شد (Jalali) |
| `amendment_date` | برای الحاقیه‌ها جدا از `approval_date` ثبت می‌شود |
| `parent_doc_id` | فقط اگر سند والد در manifest باشد؛ در غیر این صورت warning |
| `effective_date` | فقط اگر تاریخ صریح باشد؛ در غیر این صورت `effective_note` = «از تاریخ تصویب» |
| `valid_until` | در متن‌ها ذکر نشده → `-` |
| `topic` | با قواعد کلیدواژه‌ای پر شد |
| `keywords` | TF-IDF؛ ۱۰۰٪ چانک‌ها |
| `status` | `superseded` بدون `superseded_by` فقط warning است |
| `supersedes` | نیاز به تشخیص نسخه‌ها |
| `cross_refs` | فقط درون‌سندی |
| `page` | ۲۹۶ از ۱۳۷۸ چانک |

---

## ۵. قواعد کیفیت

| وضعیت | معنی |
|---|---|
| `flags` خالی | سالم |
| `duplicate` | نسخهٔ تکراری؛ `duplicate_of` پر است و ایندکس نمی‌شود |
| `broken_font` | فایل منبع معیوب؛ تصویر بازسازی شده |
| `image doc` | پاسخ باید تصویر باشد |
| `doc_type guessed` | نوع سند قطعی نیست؛ نیاز به تأیید |
