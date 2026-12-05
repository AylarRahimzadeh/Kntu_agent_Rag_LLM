# فاز ۳ — گزارش نهایی

تاریخ: ۱۴۰۵/۰۹/۱۲

## ۱. داده

- `phase3_fix_data.py`: ۲ `chunk_id` تکراری، صفحهٔ متن اصلی ماده ۴۳/۴۴، و
  `image_url` سند تصویری اصلاح شد.
- backup: `knowledge/backups/phase3-20261203-123426/`
- `final_database/` دست نخورد.
- `verify_dataset.py`: ۱۸۳ manifest، ۱۸۶۱ chunk، ۰ خالی/بالای ۵۱۲، ۳۱۷ صفحه،
  ۳۹ ارجاع.
- `verify_outline_docs.py`: ۱۷۴ سند غیرماده‌ای، ۰ مشکل پوشش.

## ۲. ایندکس

- `Phase3Indexer` + `POST /chunks` + `GET /chunks/status`.
- محلی: ۱۸۶۱ Chroma / ۱۸۶۱ BM25، idempotent با اجرای دوباره.
- `RAG_PHASE3_CHUNKS` برای seed پایدار روی Kaggle.
- `POST /index` و `/documents` در حضور کورپس فاز ۳ قفل/امن شدند.
- جزئیات: `phase3_index_report.md` و `phase3_deploy.md`.

## ۳. فیلتر مقطع

- `filters` از `SearchRequest` → `EngineManager` → `RAGOrchestrator` →
  `HybridRetriever` → Chroma/BM25 عبور می‌کند.
- مقطع فقط از `StudentFact` صریح (`مقطع`/`degree`) خوانده می‌شود؛ `رشته`
  مقطع نیست.
- fallback: اگر نتیجهٔ فیلتر صفر شد، `status=current` (نه کورپس کامل) و
  `filter_fallback=true` در پاسخ/کارت منبع علامت می‌خورد. نتیجهٔ کوتاه ولی
  غیرصفر پاک نمی‌شود تا ارجاع اشتباه به مقطع دیگر ندهیم.
- برای پرسش صریح «ماده N»، `RAGOrchestrator` چانک دارای همان `article_no` را
  قبل و بعد از rerank تقویت می‌کند؛ چون reranker فقط `text` را می‌بیند و
  شمارهٔ ماده در متن excerpt نیست.

## ۴. صفحهٔ «پایگاه دانش»

- APIهای `GET /admin/dataset`، `/{doc_id}`، `/{doc_id}/articles/{n}`،
  `/{doc_id}/sentences`، `/{doc_id}/file`، `/{doc_id}/search` و `PATCH`.
- دسترسی با همان `_require_admin` (نقش admin).
- UI: `frontend/src/pages/admin/DatasetPage.jsx` + مسیر
  `/admin/dataset` + آیتم «پایگاه دانش» + نمایش ۱۸۳ سند، درخت ماده/تبصره،
  متن، جستجوی درون‌سندی، «نمایش/دانلود فایل اصلی»، ویرایش سال/مرجع/موضوع/وضعیت.
- PATCH در sidecar `metadata_overrides.json` ذخیره می‌شود و
  `reindex_pending=true` برمی‌گرداند؛ manifest بازنویسی نمی‌شود.
- فایل‌های `.doc`/`.docx`/`.jpg` به‌جای پیش‌نمایش، دانلود می‌شوند؛ فایل قفل‌شده
  خطای ۴۰۹ می‌دهد.
- برای اسناد curriculum که `outline.jsonl` خالی/ناقص است (مثل چند برنامهٔ
  درسی)، fallback از `chunks.jsonl` ساخته می‌شود.
- دکمهٔ «متن کامل» مارک‌داون اصلی را با رندر جدول (`Markdown`) نشان می‌دهد؛
  متن ماده/تبصره/بند و outline هم با همان رندرر نمایش داده می‌شوند.
- بخش‌های outline حالا کلیک‌پذیرند؛ و اگر بخش اول یک سند از مادهٔ ۱۳ شروع
  شود، گروه «مواد آغازین» برای مواد ۱ تا ۱۲ ساخته می‌شود.
- عنوان ۲۷ سند فرم بر اساس محتوای واقعی (نه placeholderهایی مثل «عنوان فرم»)
  اصلاح شد: `phase3_fix_form_titles.py` و `phase3_form_titles_report.md`.
  بعد از تغییر عنوان، ایندکس باید بازسازی/دوباره push شود.
- پرامپت تولید پاسخ (stable و agentic v2) حالا برای پاسخ‌های جدولی، جدول
  Markdown با سرستون و ردیف جداکننده می‌خواهد؛ رندر جدول هم در `Markdown`
  فرانت موجود است.

## ۵. تصویر

- `image_url` در `ChromaDBStore`/`_to_source`/`_coerce_sources`.
- `/static/assets` → `final_database_md/assets` در بک‌اند و proxy در Vite.
- کارت منبع با `<img>` تصویر را نشان می‌دهد.
- `all-guide-004` با `image_url=/static/assets/aLL/payment-guide/page-1.png`
  در ایندکس محلی تأیید شد.

## ۶. تست‌ها

| مجموعه | نتیجه |
|---|---|
| `phase3_verify.py` | همهٔ ۷ معیار PASS |
| `backend/tests/test_admin_dataset.py` + `test_degree_filter.py` + `test_memory_injection.py` | ۲۰ PASS |
| `Agentic-RAG-Edu-main/tests/test_phase3_indexing.py` + `test_chroma_list_fields.py` | ۱۱ PASS |
| `npm run build` | موفق |

## ۷. تأیید روی موتور remote (BGE-M3)

پس از deploy overlay و push دوبارهٔ ۱۸۶۱ رکورد:

| بررسی | نتیجه |
|---|---|
| `/health` | `indexed_chunks=1861`, `phase3_chunks=1861`, `bm25_chunks=1861` |
| `/chunks/status` بدون build_id | `phase3_count=1861`, `bm25_count=1861` |
| «ماده ۴۳ شیوه‌نامه ۱۴۰۲» | `all-regulation-001:a43` با `page=17` (رتبهٔ ۱) |
| «واحدهای درس کنترل مدرن» | چانک‌های `course` شامل `bachelor-curriculum-001:s056` |
| فیلتر `master` | هیچ چانک صرفاً کارشناسی برنگشت |
| «فرم خروج از کشور دکتری» | `doctorate-form-008` با عنوان جدید |
| «راهنمای پرداخت شهریه» | `all-guide-004` با `image_url` |
| تولید جدول | پرامپت + مدل، جدول Markdown با سرستون و ردیف برگرداند |

> نکته: موتور remote فیلد `build_id` را در متادیتا ندارد؛ `phase3_count`
> بدون فیلتر ۱۸۶۱ است و `bm25_count` هم ۱۸۶۱. این یک نقص report/metadata
> است، نه نقص ایندکس. برای یکسان‌سازی کامل، overlay جدید
> `modules/vector_store/chroma_store.py` را دوباره اعمال و ایندکس را یک‌بار
> با `build_id=phase3-v1` بازسازی کنید.

## ۸. استقرار (overlay)

پوشهٔ `deploy/phase3-engine-2026-12-03/` شامل فایل‌های موتور و zip آمادهٔ
overlay است. `APPLY.md` مراحل upload/unzip، تنظیم `RAG_PHASE3_CHUNKS` و
restart را توضیح می‌دهد. برای push از لپ‌تاپ:
`dataset-audit/phase3_push_remote.py`.

## ۹. محدودیت‌ها

- تونل `RAG_REMOTE_URL` هنگام اجرا ۴۰۴ بود؛ ایندکس production روی GPU
  ساخته/تأیید نشده است.
- ایندکس محلی با `all-MiniLM-L6-v2` (۳۸۴ بعد) ساخته شد؛ فقط harness است.
  production باید با `BGE-M3` و `GET /chunks/status` تأیید شود.
- تست async قدیمی پروژه به `pytest-asyncio`/marker نیاز دارد؛ ۳ مورد async
  و یک تست audit قدیمی در اجرای کامل pytest به‌دلیل محیط/دادهٔ قبلی fail شدند،
  نه به‌دلیل تغییرات فاز ۳.
