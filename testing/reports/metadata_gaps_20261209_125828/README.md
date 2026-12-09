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
| بدون effective_date | 183 |
| بدون valid_until | 183 |
| بدون supersedes/amends | 183 |
| اسناد نیازمند بررسی | 183 |

## فرمت تاریخ (canonical)
- ذخیره‌سازی نهایی: **Gregorian `YYYY-MM-DD`**.
- ورودی مجاز: Gregorian `YYYY-MM-DD` یا `YYYY/MM/DD` (سال >= 1700) و Jalali `YYYY/MM/DD` یا `YYYY-MM-DD` (سال < 1700).
- تبدیل Jalali → Gregorian با کتابخانه `jdatetime` انجام می‌شود و validator در حالت `--write` تاریخ‌ها را به فرمت canonical تبدیل می‌کند.

## فایل پر کردن
- `metadata_fill_template.csv` با 183 ردیف.
- ستون‌ها: `doc_id,status,effective_date,valid_until,amends,supersedes,superseded_by`.
- `-` به‌معنای مقدار نامشخص/بدون ارتباط است.

## قواعد اعتبارسنجی
- `status` فقط یکی از `current`, `superseded`, `archived`, `amended`, `draft`.
- تاریخ‌ها پس از canonicalization باید Gregorian `YYYY-MM-DD` باشند.
- `valid_until` نباید قبل از `effective_date` باشد.
- `amends`, `supersedes`, `superseded_by` باید به `doc_id` موجود در manifest اشاره کنند (`doc_id:aN` هم پذیرفته می‌شود).
- اگر `status=superseded` باشد، `superseded_by` الزامی است.

## اولویت بررسی
- **P0 — بدون chunk:** bachelor-regulation_amendment-001
- **P1 — regulation/regulation_amendment:** all-regulation_amendment-001, all-regulation-001, all-regulation-002, bachelor-regulation_amendment-001, bachelor-regulation-001, bachelor-regulation-002, bachelor-regulation-003, doctorate-regulation-001, doctorate-regulation_amendment-001, doctorate-regulation-002, bachelor-master-regulation-001
- **P2 — سایر اسناد:** ابتدا `effective_date` و `valid_until` ثبت شود، سپس `amends`/`supersedes`.

## نکات
- `-` در manifest به‌معنای مقدار ثبت‌نشده در نظر گرفته شده است.
- فهرست کامل doc_idها در `metadata_gaps.csv` است.
- doc_idهای manifest بدون chunk: bachelor-regulation_amendment-001
