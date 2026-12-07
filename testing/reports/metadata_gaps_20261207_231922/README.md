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

## نکات
- `-` در manifest به‌معنای مقدار ثبت‌نشده در نظر گرفته شده است.
- تاریخ‌های Jalali موجود در manifest در این گزارش validate نشده‌اند؛ ابزار validator ورودی دستی با فرمت `YYYY-MM-DD` را بررسی می‌کند.
- فهرست کامل doc_idها در `metadata_gaps.csv` است.
- doc_idهای manifest بدون chunk: bachelor-regulation_amendment-001
