# A5 — Engine redeploy checklist (metadata جدید)

> این checklist فقط برای جلسهٔ redeploy است. در جلسهٔ A2b هیچ engine call یا deploy انجام نشد.
> engine ریموت است؛ Chroma محلی نداریم.

## 0) پیش‌شرط: رساندن کد A5 به engine

کد این ریپو فقط commit شده و **push نشده** است. قبل از deploy:

- [ ] commit حاوی فیلدهای metadata را به ریپوی engine (همان که Kaggle clone می‌کند) برسان.
- [ ] مطمئن شو این دو نقطه در کد deployشده هستند:
  - `serving/phase3_indexer.py::Phase3Indexer.to_chunk` → `approval_date`, `amendment_date`, `status`, `is_current`, `effective_date`, `valid_until`, `parent_doc_id`, `superseded_by`, `calendar`.
  - `serving/engine_manager.py::_to_source` → همین فیلدها را در source card برمی‌گرداند.

## 1) رساندن chunks جدید به engine

- [ ] `dataset-audit/knowledge/chunks.jsonl` جدید (hash `f4bf9107...`) را در dataset/مسیر قابل‌دسترس engine قرار بده.
- [ ] env زیر را روی engine تنظیم کن:
  ```text
  RAG_PHASE3_CHUNKS=<path-to>/dataset-audit/knowledge/chunks.jsonl
  ```
- [ ] بعد از بالا آمدن، در `/health` چک کن:
  ```json
  {
    "phase3_chunks_path": ".../chunks.jsonl",
    "phase3_chunks": 1861,
    "indexed_chunks": 1861,
    "bm25_chunks": 1861
  }
  ```

اگر `phase3_chunks` صفر بود یا path قدیمی بود، env درست ست نشده است.

## 2) deploy / restart engine

- [ ] notebook Kaggle را با کد جدید restart کن (Cell 1 → Cell 4) یا سرویس سرور را redeploy کن.
- [ ] اگر از `RAG_INDEX_SEED=0` استفاده می‌کنی، index خالی است و باید `POST /index` بزنی.
- [ ] `RAG_WORK_DIR` باید writable باشد (`/tmp/...` روی Kaggle، نه `/kaggle/working`).

## 3) rebuild کامل index

یکی از دو مسیر:

### مسیر A — rebuild از فایل (توصیه‌شده)

- [ ] `POST /index` با Bearer token.
  - کد `engine_manager.reindex()` وقتی `RAG_PHASE3_CHUNKS` ست باشد:
    store را reset می‌کند، BM25 را خالی می‌کند، و ۱۸۶۱ رکورد را با `build_id=phase3-v1` ایندکس می‌کند.
- [ ] پاسخ باید `indexed_chunks=1861` بدهد (نه ۰ و نه ۱۸۶۲).

### مسیر B — upload از laptop

- [ ] `POST /chunks` در batchها:
  - اولین batch: `replace_all=true`, `finalize=false`
  - batchهای میانی: `finalize=false`
  - batch آخر: `finalize=true`
- [ ] `build_id=phase3-v1` را ثابت نگه دار.

## 4) status و smoke

- [ ] `GET /chunks/status?build_id=phase3-v1`:
  - `count=1861`
  - `missing=0`
  - BM25 count = 1861
- [ ] `GET /health`:
  - `indexed_chunks=1861`
  - `bm25_chunks=1861`
- [ ] `POST /search` با سؤالی دربارهٔ شیوه‌نامهٔ آموزش:
  - در source card: `status="current"`, `approval_date="1402/07/01"`, `calendar="jalali"`.
- [ ] `POST /search` با سؤالی دربارهٔ الحاقیهٔ دکتری:
  - `amendment_date="1394/02/01"`, `effective_date="1394/02/01"`.
- [ ] سؤالی دربارهٔ آئین‌نامه استعدادهای درخشان:
  - `approval_date="1393/04/25"`.
- [ ] سؤالی که ممکن است duplicate را برگرداند:
  - `bachelor-regulation_amendment-001` باید هرگز در sources نباشد (۰ chunk دارد).
- [ ] `status` سند تکراری در دیتاست `archived` است؛ اگر جایی `current` دیدی، index قدیمی است.

## 5) پاک کردن reindex flag

بعد از موفقیت rebuild:

- [ ] از admin panel reindex را تأیید کن یا `settings_service.set_reindex_pending(False)` را اجرا کن.
- [ ] `backend/index_state.json` باید `{"pending_reindex": false}` باشد.
- [ ] در UI بنر «reindex pending» نباید بماند.

## 6) ثبت شواهد

- [ ] `engine_id`، `build_id=phase3-v1`، نام embedding model و زمان rebuild را در گزارش A5 ثبت کن.
- [ ] خروجی `/health` و `/chunks/status` و ۲ نمونه source card را ذخیره کن.
- [ ] اگر smoke fail شد، `reindex_pending` را true نگه دار و rollback نکن تا علت مشخص شود.
