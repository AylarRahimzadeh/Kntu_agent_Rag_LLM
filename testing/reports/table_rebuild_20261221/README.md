# طرح بازسازی جدول‌محور production (گزینهٔ ب)

**تاریخ:** ۲۰۲۶-۱۲-۲۱
**وضعیت:** طرح و audit اولیه؛ هیچ ایندکس production تغییر نکرده است.

## Audit فعلی

- فایل‌های Markdown production: ۱۸۳ سند.
- اسناد دارای جدول Markdown واقعی: **۴۲ سند** (شامل فهرست دروس، برنامه‌های درسی و فرم‌ها).
- chunkهای frozen فعلی که ردیف جدولی دارند: **۱۶ از ۱۸۶۱**.
- سؤال‌های جدولی B1: **۲۰** (در `b1_production_167_reviewed.jsonl` با `table_based=1`).
- بازیابی فعلی روی این ۲۰ سؤال: `doc_hit=0.20`، `node_hit=0.00`.

نتیجه: پیکره جدول دارد، ولی chunking/index فعلی جدول‌محور نیست.

## مسیر ایمن (موازی)

1. **هیچ فایل frozen تغییر نمی‌کند:** `dataset-audit/knowledge/chunks.jsonl` و ایندکس `phase3-v1` دست‌نخورده می‌مانند.
2. ساخت `dataset-audit/knowledge_table/chunks_table.jsonl` از `final_database_md` با:
   - همان سلسله‌مراتب و `covered_node_ids`؛
   - گره جدولی atomic؛
   - تکرار سرستون در قطعه‌های چندبخشی؛
   - `vector_text` با سریال‌سازی `column: value`.
3. ایندکس جدید با `build_id=phase3-v2-table` و Chroma collection جداگانه.
4. مدل‌ها بدون تغییر: `HooshvareLab/bert-fa-base-uncased` + `safora/reranker-xlm-roberta-large`، وزن‌های ۰٫۵/۰٫۵.
5. A/B قبل از فعال‌سازی:
   - ۱۶۷ سؤال B1 (کل)؛
   - ۲۰ سؤال جدولی؛
   - ۱۴۷ سؤال غیرجدولی به‌عنوان کنترل عدم رگرسیون؛
   - A5 smoke و `/chunks/status`.
6. فعال‌سازی فقط در صورت بهبود جدولی و عدم افت معنادار غیرجدولی؛ در غیر این صورت rollback به `phase3-v1`.

## کارهای لازم

- **من:** اسکریپت ساخت chunk جدول‌محور، validate، ارزیابی A/B، آماده‌سازی zip/دستور.
- **تو:** آپلود دیتاست جدید در Kaggle، ری‌استارت کرنل، دادن URL جدید.

## معیار پذیرش

- `table_based` doc_hit به‌طور معنادار بالاتر از ۰٫۲۰؛
- افت `doc_hit` روی ۱۴۷ غیرجدولی کمتر از ۰٫۰۳؛
- A5 smoke پاس؛
- امکان rollback فوری به `phase3-v1`.
