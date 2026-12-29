# Phase 1 deploy bundle — corpus v3 / table v2 (`phase3-v3-table`)

## فایل‌های خروجی

| فایل | تعداد | SHA-256 |
|---|---:|---|
| `dataset-audit/knowledge_v3/chunks.jsonl` | ۱۸۷۱ | `fe5ee230fc3bbcacc35a5627c13213227463b9f6b02352b08ae7bcb89ccd1533` |
| `dataset-audit/knowledge_table_v2/chunks_table.jsonl` | ۴۰۲۲ | `f31ca4409b45817f2ba4b795fa98062efb6afa0843174dc56e5a81595306ec8f` |

- `chunks.jsonl` = ۱۸۶۱ قطعهٔ پایه + ۴ chunk تعاریف (`all-regulation_amendment-001:defs:*`) + ۶ آیتم الحاقی جاافتاده از منبع (`all-regulation_amendment-001:src*`)؛ همهٔ ۱۸۷۱ قطعه `hierarchy_path` دارند.
- `chunks_table.jsonl` = ۱۸۷۱ قطعهٔ پایه + ۲۱۵۱ قطعهٔ جدولی اتمی/خلاصه (۴۲ سند جدول‌دار) با مسیرهای شامل سرفصل/سرستون/گروه/موجودیت.
- فایل‌های منجمد `dataset-audit/knowledge/chunks.jsonl` و `dataset-audit/knowledge_table/chunks_table.jsonl` دست‌نخورده‌اند.

## گام‌های همگام‌سازی با سرور (پس از آماده‌شدن سرور جدید)

1. فایل `dataset-audit/knowledge_table_v2/chunks_table.jsonl` را با نام جدید (مثلاً `kntu-table-v3-chunks`) در Kaggle Dataset آپلود کنید.
2. در نوت‌بوک/سرویس موتور مقادیر زیر را به‌روزرسانی کنید:
   - `CHUNKS_FILE = "/kaggle/input/kntu-table-v3-chunks/chunks_table.jsonl"`
   - `EXPECTED_CORPUS_HASH = "f31ca4409b45"`
   - `build_id = "phase3-v3-table"`
   - متغیر محیطی پیشنهادی: `PHASE3_VECTOR_INCLUDE_HIERARCHY=concise`
     (گزینه‌ها: `0/off` خاموش، `concise` پیشنهادی، `full/1` مسیر کامل)
3. `MODE="phase3"` و `FRESH_INDEX=True` (یا `POST /chunks` با `replace_all=true` و `finalize=true`) و سپس ری‌استارت/ریفresh.
4. بررسی وضعیت:
   - `GET /chunks/status?build_id=phase3-v3-table` → انتظار `phase3_count = 4022` و هم‌خوانی BM25.
   - A5 smoke: `python testing\a5_smoke.py ...` (طبق رویهٔ موجود).
5. A/B واقعی روی سرور همگام‌شده:
   - بازیابی مستقل ۲۰ جدولی و ۱۶۷ سؤالی با `testing/b1_retrieval_only.py` روی `phase3-v3-table` و مقایسه با آرتیفکت‌های `b1_retrieval_table_engine_20261221` / `b1_retrieval_table20_20261221`.
   - کنترل رگرسیون `non_table_147` با سنجه‌های `strict`، `canonical` و `alias` (فایل `testing/node_aware_metrics.py` و `testing/reports/phase1_v3_offline_ab/` را ببینید).
   - در صورت تأیید نتیجه، این build به نسخهٔ اصلی تبدیل شود؛ در غیر این صورت rollback.

## تغییر کد موتور (قابل بازگشت)

- فایل `Agentic-RAG-Edu-main/serving/phase3_indexer.py`:
  - قابلیت اختیاری افزودن `مسیر: <hierarchy_path>` به `build_vector_text`؛
  - پیش‌فرض خاموش است (`PHASE3_VECTOR_INCLUDE_HIERARCHY=0`) و رفتار قدیمی دقیقاً حفظ می‌شود؛
  - حالت `concise` سگمنت‌های طولانی `جدول: ...` را از متن برداری حذف می‌کند (بر اساس A/B آفلاین بهترین واریانت)؛ `full` مسیر کامل را وارد می‌کند.
- تست واحد به `Agentic-RAG-Edu-main/tests/test_phase3_indexing.py` اضافه شده است. اجرای کامل تست‌های موتور روی این ماشین انجام نشد چون `chromadb`/`fastapi` در محیط فعلی نصب نیستند؛ قبل از دیپلوی در محیط موتور اجرا شود:
  `python -m pytest tests/test_phase3_indexing.py -q`

## وضعیت استقرار و تأیید (۲۰۲۶-۱۲-۲۸)

- سرور با این build سالم است: `indexed_chunks=4022`، `phase3_chunks=4022`، `bm25_chunks=4022`، `boot_id=36fa3947ec2749cd82f9ed56e5c9fc1c`.
- A/B بازیابی مستقل ۲۰ جدولی و ۱۶۷ پرسشی: کل ۱۴۷ مثبت node strict@10 از ۰٫۲۱۷۷ به ۰٫۵۴۴۲، alias@10 به ۰٫۷۹۵۹؛ `table_20` node strict@10 از ۰ به ۱۵/۲۰.
- B2/B3 سرتاسری ۱۶۷ پرسشی با داور `gemma-4-e4b`: cited node strict از ۰٫۱۸۳۷ به ۰٫۴۴۹۰، alias به ۰٫۶۶۶۷؛ faithfulness ۲٫۳۲۳.
- جزئیات: `testing/reports/phase1_v3/PHASE1_PRODUCTION_AB.md` و `testing/reports/phase1_v3/PHASE1_REPORT.md`.
- **تصمیم:** `phase3-v3-table` نسخهٔ اصلی (main) است؛ مسیر rollback زیر همچنان معتبر است.

## Rollback

- ایندکس‌ها و فایل‌های قدیمی (`phase3-v1` و `phase3-v2-table`) دست‌نخورده‌اند.
- برای بازگشت کافی است `CHUNKS_FILE`/`EXPECTED_CORPUS_HASH`/`build_id` قبلی برگردد و
  `PHASE3_VECTOR_INCLUDE_HIERARCHY=0` شود؛ نیازی به پاک‌کردن داده یا مهاجرت نیست.
