# knowledge_v3 — پایهٔ نسخه‌بندی‌شدهٔ فاز ۱

- `chunks.jsonl`: ۱۸۸۹ رکورد = ۱۸۶۱ قطعهٔ پایهٔ منجمد + ۱۸ قطعهٔ آیین‌نامهٔ دوره کهاد + ۴ قطعهٔ «تعاریف» (`all-regulation_amendment-001:defs:*`) + ۶ آیتم الحاقی جاافتادهٔ منبع (`all-regulation_amendment-001:src*`).
- همهٔ رکوردها `hierarchy_path` غیرخالی دارند؛ منشأ مسیر در `hierarchy_source` ثبت شده است.
- فیلدهای متنی/فرادادهٔ اصلی تغییر نکرده‌اند؛ فقط `hierarchy_path`، `hierarchy_source` و رکوردهای بازیابی‌شده از منبع اضافه شده‌اند.
- تولید با `python testing\build_phase1_corpus.py` (خروجی قطعی و idempotent).
- SHA-256: `2197647a0f5bb98720cf17f76a4808fdc64ef9a738c01fdee427bc0341f7260b`
