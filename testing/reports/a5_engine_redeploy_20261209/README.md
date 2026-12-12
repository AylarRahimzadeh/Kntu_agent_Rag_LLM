# A5 — Engine redeploy / smoke (2026-12-10)

> **SUPERSEDED (2026-12-12):** این وضعیت PARTIAL با redeploy نهایی بسته شد.
> گزارش قبولی: `testing/reports/a5_final_pass_20261212/`.
> علت واقعی `phase3_count=0` علاوه بر کد قدیمی، باگ `where` چندکلیدی ChromaDB
> بود (commit `b5a0e66`).

## وضعیت: PARTIAL — chunks جدید push شد؛ کد engine هنوز قدیمی است

سرور Kaggle بالا بود و با `RAG_REMOTE_URL` موجود در `.env` چک شد. دادهٔ جدید با
`POST /chunks` روی index رفت، ولی smoke نشان داد نسخهٔ کد deployشده هنوز
`calendar` / `amendment_date` / `effective_date` را برنمی‌گرداند.

## شواهد

| بررسی | نتیجه |
|---|---|
| `GET /health` | ۲۰۰ — `indexed=1861`, `phase3=1861`, `bm25=1861`, model `BAAI/bge-m3` |
| `/chunks/status` (بدون build_id) | ۲۰۰ — phase3=1861، bm25=1861، chroma=1861 |
| `/chunks/status?build_id=phase3-v1` | ۲۰۰ — **phase3=0**، bm25=1861 |
| `POST /chunks` (replace_all=true, finalize=true) | ۲۰۰ — **1861 indexed**، ۱۴۸ ثانیه |
| search `all-regulation-001` | `approval_date=1402/07/01` ✅ (دادهٔ جدید) |
| search `all-regulation-001` | `calendar=null` ❌ |
| search `doctorate-regulation_amendment-001` | `amendment_date=null`, `effective_date=null` ❌ |
| `bachelor-regulation_amendment-001` در sources | ۰ ✅ |

### تفسیر

- دادهٔ جدید **در index هست**؛ `approval_date` قدیمی (`1402/04/25`) به
  `1402/07/01` تغییر کرد.
- `phase3_count=0` با `build_id=phase3-v1` یعنی `phase3_indexer.to_chunk`
  فعلی engine فیلد `build_id` را در metadata ذخیره نمی‌کند.
- `calendar`/`amendment_date`/`effective_date` در source card برنمی‌گردند؛
  یعنی `_to_source`/`phase3_indexer` deployشده نسخهٔ قبل از A5 هستند.

**نتیجه:** push داده انجام شد، ولی **کد engine باید redeploy/restart شود**.

## فایل‌های شواهد

| فایل | توضیح |
|---|---|
| `pre_push_status.json` | وضعیت قبل از push |
| `chunks_push.json` | پاسخ ۲۰۰ و ۱۸۶۱ indexed |
| `smoke.json` | smoke قبل از push (FAIL) |
| `smoke_after_push.json` | smoke بعد از push (FAIL جزئی: فقط calendar/amendment/effective) |

## برای تکمیل A5

> ⚠️ اگر notebook با `RAG_INDEX_SEED=1` و dataset قدیمی restart شود، index با
> chunks قدیمی seed می‌شود و push فعلی از بین می‌رود. یا dataset
> `kntu-phase3-chunks` را با `dataset-audit/knowledge/chunks.jsonl` جدید
> جایگزین کن، یا با `RAG_INDEX_SEED=0` restart کن و بعد `POST /chunks` بزن.

bundle آماده: `deploy/a5_engine_20261210/README.md`

1. کد `Agentic-RAG-Edu-main/serving/phase3_indexer.py` و
   `serving/engine_manager.py` (نسخهٔ حاوی `calendar`/`amendment_date`/
   `effective_date`/`parent_doc_id`/`build_id`) را به notebook Kaggle برسان.
2. notebook را restart کن (با `RAG_PHASE3_CHUNKS` روی chunks جدید).
3. پس از restart، `POST /chunks` با `replace_all=true`, `finalize=true` را دوباره بزن
   (یا `POST /index` اگر dataset به‌روز شده است).
4. `/chunks/status?build_id=phase3-v1` باید `phase3_count=1861` بدهد.
5. smoke:

```powershell
python testing/a5_smoke.py --base-url https://unsnap-reapply-confetti.ngrok-free.dev --api-key <key>
```

6. فقط بعد از PASS کامل:

```powershell
python testing/a5_smoke.py --base-url ... --api-key ... --clear-reindex --yes
```

`reindex_pending` عمداً `true` مانده است.

## دیتاست

| مورد | مقدار |
|---|---|
| `chunks.jsonl` | ۱۸۶۱ chunk |
| hash `chunks.jsonl` | `e648ffdc744a47640c097b48d798f555f286b5154363203bcae39a5a4d178fa1` |
| `manifest.csv` hash | `51b54f578b24da8b4528f20cce7977e475e93de16bf4998edf1a476b96cea113` |
| `reindex_pending` | `true` |

## محدودیت‌ها

- دسترسی Kaggle API/notebook برای redeploy کد وجود ندارد؛ فقط data push از
  طریق endpoint انجام شد.
- هیچ LLM generation call انجام نشد.
- کلید API در هیچ فایل commit‌شده‌ای نوشته نشد.
