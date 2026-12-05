# خلاصهٔ شواهد توان و همزمانی

تاریخ: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۲۱)

| موضوع | فایل |
|---|---|
| گزارش تجمیعی (انگلیسی، برای audit/پایان‌نامه) | `project-audit/evidence/capacity_evidence.md` |
| اجرای واقعی **قبل** از اصلاح پاسخ خالی | `testing/reports/capacity_20261121-161915/README.md` |
| داده خام اجرای قبل | `testing/reports/capacity_20261121-161915/results.json` |
| اجرای واقعی **بعد** از اصلاح | `testing/reports/capacity_20261121-163359/README.md` |
| داده خام اجرای بعد | `testing/reports/capacity_20261121-163359/results.json` |
| فاز ۱ — DB/کنترل همزمانی | `testing/reports/PHASE1_CONCURRENCY.md` |
| فاز ۲ — بودجه/رزرو توکن | `project-audit/evidence/token_budget_evidence.md` |
| فاز ۳ — توان واقعی RAG+LLM | `testing/reports/capacity_20261121-194834/README.md` |
| فاز ۴ — مشاهده‌پذیری | `project-audit/evidence/observability_evidence.md` |
| **برآورد سخت‌افزار سرور (CPU/RAM)** | `testing/reports/HARDWARE_SIZING.md` |
| **استقرار بدون Kaggle (معماری و هزینه)** | `testing/reports/SELF_HOSTED_NO_KAGGLE.md` |
| **مصرف رم به ازای کاربر هم‌زمان** | `testing/reports/MEMORY_PER_USER.md` |
| داده خام رم — Mock | `testing/reports/resources_peruser_mock/resources_mock.json` |
| داده خام رم — واقعی | `testing/reports/resources_peruser_real/resources_real.json` |
| پروفایل منابع — Mock | `testing/reports/resources_mock/resources_mock.json` |
| پروفایل منابع — مسیر واقعی | `testing/reports/resources_real/resources_real.json` |
| ابزار تست | `testing/scripts/capacity_real.py` |
| ابزار پروفایل منابع | `testing/scripts/profile_resources.py` |
| رودمپ | `testing/README.md (roadmap archived)` |

## خلاصهٔ نتیجه

| همزمانی | قبل (موفق/کل) | بعد (موفق/کل) | قبل throughput | بعد throughput |
|---:|---:|---:|---:|---:|
| ۱ | ۶/۶ | ۶/۶ | ۰٫۰۹۳ | ۰٫۰۹۲ |
| ۲ | ۳/۱۲ | ۹/۹ | ۰٫۰۴۴ | ۰٫۱۲۱ |
| ۴ | ۳/۲۴ | ۱۶/۱۶ | ۰٫۰۴۳ | ۰٫۲۱۸ |
| ۸ | ۲/۳۲ | ۲۴/۲۴ | ۰٫۰۲۵ | **۰٫۳۰۲** |

- علت اصلی پاسخ‌های خالی: استریم همزمان LM Studio/تونل؛ non-streaming سالم بود.
- اصلاح: مسیر `/api/chat/query` غیراستریمی + fallback خودکار به non-streaming در `/stream`.
- مسیر SSE با ۴ همزمان: ۴/۴ موفق.
- گام بعدی: فاز ۱ (حذف Session دوم `_load_history`، تنظیم pool، سمافور/۴۲۹).
