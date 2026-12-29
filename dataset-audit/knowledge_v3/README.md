# knowledge_v3 — پایهٔ نسخه‌بندی‌شدهٔ فاز ۱

- `chunks.jsonl`: ۱۸۷۱ رکورد = ۱۸۶۱ قطعهٔ پایهٔ منجمد + ۴ قطعهٔ «تعاریف» (`all-regulation_amendment-001:defs:*`) + ۶ آیتم الحاقی جاافتادهٔ منبع (`all-regulation_amendment-001:src*`).
- همهٔ رکوردها `hierarchy_path` غیرخالی دارند؛ منشأ مسیر در `hierarchy_source` ثبت شده است.
- فیلدهای متنی/فرادادهٔ اصلی تغییر نکرده‌اند؛ فقط `hierarchy_path`، `hierarchy_source` و رکوردهای بازیابی‌شده از منبع اضافه شده‌اند.
- تولید با `python testing\build_phase1_corpus.py` (خروجی قطعی و idempotent).
- SHA-256: `fe5ee230fc3bbcacc35a5627c13213227463b9f6b02352b08ae7bcb89ccd1533`
