# Metadata gaps audit

این گزارش read-only است و هیچ فایلی در `dataset-audit/` یا `final_database/` تغییر نکرده است.

## ورودی‌ها
- manifest: `D:\Thesis\kntu-rag-release\dataset-audit\manifest.csv`
- chunks: `D:\Thesis\kntu-rag-release\dataset-audit\knowledge\chunks.jsonl`

## خلاصه
| متریک | مقدار |
|---|---:|
| اسناد manifest | 183 |
| اسناد دارای chunk | 182 |
| status != current | 0 |
| بدون approval_date | 160 |
| بدون effective_date | 183 |
| بدون valid_until | 183 |
| بدون supersedes/amends | 183 |
| اسناد نیازمند بررسی | 183 |

## تقویم و فرمت تاریخ (canonical)
- تقویم ثابت: **jalali**.
- ذخیره‌سازی نهایی: **Jalali `YYYY/MM/DD`**.
- ورودی `YYYY-MM-DD` فقط از نظر جداکننده پذیرفته می‌شود؛ همان تاریخ شمسی است و هرگز به میلادی تبدیل نمی‌شود.
- سال `>= 1700` میلادی است و رد می‌شود.
- نبود تاریخ مجاز است (`-` یا خالی).

## فایل پر کردن
- `metadata_fill_template.csv` با 183 ردیف.
- ستون‌ها: `doc_id,status,approval_date,amendment_date,effective_date,valid_until,parent_doc_id,amends,supersedes,superseded_by`.
- `-` به‌معنای مقدار نامشخص/بدون ارتباط است.

## قواعد اعتبارسنجی
- `status` فقط یکی از `current`, `superseded`, `archived`, `amended`, `draft`.
- تاریخ‌ها Jalali و به شکل `YYYY/MM/DD` هستند؛ هیچ تبدیل میلادی انجام نمی‌شود.
- `valid_until` فقط وقتی هم `effective_date` و هم `valid_until` موجود باشند نباید قبل از آن باشد (مقایسه با `jdatetime`).
- `amends`, `supersedes`, `superseded_by` اگر موجود باشند باید `doc_id` معتبر در manifest باشند.
- `parent_doc_id` اگر موجود باشد باید `doc_id` معتبر باشد؛ در غیر این صورت فقط warning ثبت می‌شود.
- `status=superseded` بدون `superseded_by` فقط warning است، نه error.

## اولویت بررسی
- **P0 — بدون chunk:** bachelor-regulation_amendment-001
- **P1 — regulation/regulation_amendment:** all-regulation_amendment-001, all-regulation-001, all-regulation-002, bachelor-regulation_amendment-001, bachelor-regulation-001, bachelor-regulation-002, bachelor-regulation-003, doctorate-regulation-001, doctorate-regulation_amendment-001, doctorate-regulation-002, bachelor-master-regulation-001
- **P2 — سایر اسناد:** ابتدا `approval_date`، `effective_date` و `valid_until` ثبت شود، سپس `parent_doc_id`/`amends`/`supersedes`.

## نکات
- `-` در manifest به‌معنای مقدار ثبت‌نشده در نظر گرفته شده است.
- فهرست کامل doc_idها در `metadata_gaps.csv` است.
- doc_idهای manifest بدون chunk: bachelor-regulation_amendment-001
