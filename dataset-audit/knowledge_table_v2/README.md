# knowledge_table_v2 — نسخهٔ جدولی فاز ۱

- `chunks_table.jsonl`: ۴۰۲۲ رکورد = ۱۸۷۱ قطعهٔ پایهٔ `knowledge_v3` + ۲۱۵۱ قطعهٔ جدولی/خلاصه از ۴۲ سند جدول‌دار.
- قطعات جدولی اتمی هستند (هر درس/موجودیت یک قطعه؛ ردیف‌های جمع هر گروه یک قطعه) و `hierarchy_path` آن‌ها شامل سرفصل، سرستون/برچسب جدول، گروه و موجودیت است.
- `chunk_kind = table_row`، `content_mode = table`؛ فیلدهای کمکی: `table_layout`، `table_heading`، `table_group`، `entity_label`، `row_label`.
- تولید با `python testing\build_phase1_corpus.py`.
- SHA-256: `f31ca4409b45817f2ba4b795fa98062efb6afa0843174dc56e5a81595306ec8f`
