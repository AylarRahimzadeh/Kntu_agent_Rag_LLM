# knowledge_table_v2 — نسخهٔ جدولی فاز ۱

- `chunks_table.jsonl`: ۴۰۴۰ رکورد = ۱۸۸۹ قطعهٔ پایهٔ `knowledge_v3` + ۲۱۵۱ قطعهٔ جدولی/خلاصه از ۴۲ سند جدول‌دار.
- قطعات جدولی اتمی هستند (هر درس/موجودیت یک قطعه؛ ردیف‌های جمع هر گروه یک قطعه) و `hierarchy_path` آن‌ها شامل سرفصل، سرستون/برچسب جدول، گروه و موجودیت است.
- `chunk_kind = table_row`، `content_mode = table`؛ فیلدهای کمکی: `table_layout`، `table_heading`، `table_group`، `entity_label`، `row_label`.
- تولید با `python testing\build_phase1_corpus.py`.
- SHA-256: `9fe4c46ee493eadb661ac670ec663e5089fe12f2f13dbb75b70751bef57f385e`
