# فاز ۳ — گزارش ایندکس و پذیرش

تاریخ: ۱۴۰۵/۰۹/۱۲ · منبع داده: `knowledge/chunks.jsonl` (پس از اصلاح `phase3_data_report.md`)

## ۱. تصمیم معماری

مسیر اصلی: **endpoint جدید `POST /chunks` روی موتور**؛ مسیر محلی فقط harness
تأیید است. ایندکس محلی با ChromaDB/ONNX ساخته شد تا plumbing و پذیرش روی
لپ‌تاپ قابل اجرا باشد؛ production با BGE-M3 روی موتور GPU و همان
`Phase3Indexer` ساخته می‌شود.

دلیل: بک‌اند فقط از طریق `RAG_REMOTE_URL` با موتور حرف می‌زند؛ ایندکس محلی
برای اپ در حال اجرا قابل دسترس نیست. `POST /documents` هم مارک‌داون را دوباره
chunk می‌کند و `chunk_id`/ماده/صفحه را از بین می‌برد.

## ۲. دادهٔ ورودی

| سنجه | مقدار |
|---|---:|
| chunk | ۱۸۶۱ |
| `chunk_id` یکتا | ۱۸۶۱ |
| سند دارای chunk | ۱۸۲ (سند تکراری عمداً ایندکس نمی‌شود) |
| manifest | ۱۸۳ |
| ماده | ۱۲۳ |
| تبصره | ۱۹۷ |
| بیشینهٔ token_estimate | ۴۶۷ |
| chunk خالی / بالای ۵۱۲ | ۰ / ۰ |
| chunk دارای صفحه | ۳۱۷ |
| chunk دارای ارجاع متقاطع | ۳۹ |

## ۳. ایندکس محلی

| سنجه | مقدار |
|---|---|
| collection | `persian_rag__phase3_local` |
| embedder | `chromadb-default/all-MiniLM-L6-v2` (۳۸۴ بعد، فقط تست) |
| Chroma count | **۱۸۶۱** |
| BM25 count | **۱۸۶۱** |
| `build_id=phase3-v1` count | **۱۸۶۱** |
| اجرای دوباره با `--no-recreate` | همچنان **۱۸۶۱** (idempotent) |
| مسیر | `knowledge/phase3_index/` (gitignored) |

> این embedder سبک و انگلیسی است؛ برای تست plumbing و BM25 استفاده شد، نه
> جایگزین BGE-M3. روی موتور production، `POST /chunks` با embedder فعال
> موتور اجرا می‌شود و `GET /chunks/status` باید `phase3_count=1861` بدهد.

## ۴. پذیرش

`python dataset-audit/phase3_verify.py`:

| # | بررسی | نتیجه |
|---|---|---|
| ۱ | ۱۸۶۱ رکورد یکتا | ✅ |
| ۲ | «ماده ۴۳ شیوه‌نامه ۱۴۰۲» → `all-regulation-001:a43` با `page=17` | ✅ در top-8 (رتبهٔ ۵ با embedder محلی؛ orchestrator آن را با intent «ماده ۴۳» به رتبهٔ ۱ می‌آورد) |
| ۳ | «واحدهای درس کنترل مدرن» → چانک `course` مربوط | ✅ در top-8 |
| ۴ | فیلتر `master` chunkهای کارشناسی را حذف می‌کند | ✅ |
| ۵ | صفحهٔ ادمین ۱۸۳ سند + درخت ماده | ✅ (تست API) |
| ۶ | بدون chunk خالی/بالای ۵۱۲ | ✅ (بیشینه ۴۶۷) |
| ۷ | بدون تکرار در top-k | ✅ |

تست‌های بک‌اند: `20 passed` (`test_admin_dataset.py` + `test_degree_filter.py` + `test_memory_injection.py`).
تست‌های موتور: `11 passed` (`test_phase3_indexing.py` + `test_chroma_list_fields.py`).
ساخت فرانت: `vite build` موفق.

## ۵. نکته‌های عملیاتی

- `POST /chunks` با `build_id` و `replace_all=true` باید اولین batch را شروع
  کند؛ batchهای میانی `finalize=false` و batch آخر `finalize=true` بگیرند.
- `RAG_PHASE3_CHUNKS` را روی موتور تنظیم کنید تا بعد از ری‌استارت Kaggle،
  ایندکس از همان `chunks.jsonl` seed شود (به‌جای کورپس قدیمی `docs_dir`).
- تا وقتی کورپس فاز ۳ فعال است، `POST /documents` و حذف تک‌سند به‌صورت
  پیش‌فرض قفل است (`RAG_ALLOW_UPLOADS=1` برای override).
- `POST /index` اگر `RAG_PHASE3_CHUNKS` تنظیم باشد از همان فایل بازسازی
  می‌کند؛ در غیر این صورت با وجود کورپس فاز ۳، از بازسازی از `docs_dir`
  امتناع می‌کند.
- تونل فعلی `RAG_REMOTE_URL` در زمان اجرا ۴۰۴ برگرداند؛ تست remote انجام
  نشد. پس از استقرار، `GET /chunks/status?build_id=phase3-v1` و
  `POST /search` روی موتور را دوباره اجرا کنید.
