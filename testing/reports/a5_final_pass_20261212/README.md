# A5 — قبول نهایی engine redeploy (2026-12-12)

## وضعیت: ✅ PASS

smoke زنده روی engine Kaggle با `passed=true` تمام شد و `reindex_pending` پاک شد.
هر دو شکایت قبلی رفع شده‌اند:

1. کد قدیمی در Kaggle اجرا می‌شد → با زیپ A5 + سلول overlay بی‌قید‌و‌شرط حل شد.
2. `phase3_count=0` حتی با index سالم → باگ `where` چندکلیدی در ChromaDB بود
   (commit `b5a0e66`).

## شواهد (smoke_final.json)

| بررسی | نتیجه |
|---|---|
| `GET /health` | ۲۰۰ — `indexed=1861`, `phase3=1861`, `bm25=1861`، `BAAI/bge-m3`، `cuda` |
| `/chunks/status?build_id=phase3-v1` | ۲۰۰ — **`phase3_count=1861`**، `bm25=1861`، `chroma=1861` |
| search `all-regulation-001` (top_k=12) | `approval_date=1402/07/01` ✅، `status=current` ✅، `calendar=jalali` ✅ |
| search `doctorate-regulation_amendment-001` (top_k=12) | `amendment_date=1394/02/01` ✅، `effective_date=1394/02/01` ✅ |
| `bachelor-regulation_amendment-001` در sources | ۰ ✅ (duplicate حذف‌شده) |
| `reindex_pending_cleared` | `true` |

خروجی کامل: `smoke_final.json` (همین پوشه).
`---clear-reindex --yes` فقط بعد از PASS اجرا شد؛ `index_state.json` الان
`{"pending_reindex": false}` است.

## باگ موتوری که در مسیر پیدا و رفع شد

`chunks_status` فیلتر را این‌طور می‌ساخت:

```python
{"corpus": "phase3", "build_id": "phase3-v1"}
```

ChromaDB فقط یک کلید سطح‌بالا در `where` می‌پذیرد و این ورودی
`ValueError: Expected where to have exactly one operator` می‌داد. آن خطا در
`except: pass` بلعیده می‌شد و `phase3_count` همیشه `0` گزارش می‌شد — یعنی smoke
حتی با index سالم هم FAIL می‌شد.

رفع (commit `b5a0e66`):

- `ChromaDBStore.normalize_where()`: دیکشنری چندکلیدی → `$and`، استفاده در
  `search` / `all_chunks` / `count_filtered`.
- `chunks_status`: `$and` صریح + log کردن خطا + فیلد جدید `corpus_count`.
- تست جدید `Agentic-RAG-Edu-main/tests/test_chroma_where.py` (۶ تست).

## زنجیرهٔ استقرار که در نهایت جواب داد

1. زیپ کامل engine (۱۸۴ فایل) از `deploy/a5_engine_20261210/` ساخته شد.
2. زیپ به‌صورت Kaggle Dataset آپلود شد؛ Kaggle آن را extract می‌کند، پس
   `Agentic-RAG-Edu-engine-a5-20261210` یک **پوشه** است نه `.zip`
   (`kaggle_patch_cell.py` هر دو حالت را می‌شناسد).
3. سلول overlay بعد از clone و **بی‌قید‌و‌شرط** فایل‌ها را روی
   `PROJECT_DIR` بازنویسی می‌کند (overlay قبلی فقط وقتی فایل «نبود» اعمال
   می‌شد و هیچ‌وقت اجرا نمی‌شد).
4. گارد `corpus hash` جلوی rebuild از corpus قدیمی را گرفت
   (`480a565d4976` → `e648ffdc744a`).
5. `FRESH_INDEX=True` + restart، index را با `to_chunk` جدید ساخت.
6. smoke از لپ‌تاپ PASS شد.

## دیتاست

| مورد | مقدار |
|---|---|
| `chunks.jsonl` | ۱۸۶۱ chunk |
| hash `chunks.jsonl` | `e648ffdc744a47640c097b48d798f555f286b5154363203bcae39a5a4d178fa1` |
| `manifest.csv` hash | `51b54f578b24da8b4528f20cce7977e475e93de16bf4998edf1a476b96cea113` |
| `build_id` | `phase3-v1` |
| `reindex_pending` | `false` ✅ |

## محدودیت‌ها / ریسک‌ها

- Kaggle session بعد از idle بسته می‌شود؛ URL تونل و `boot_id` عوض می‌شوند.
  (این بار `NGROK_DOMAIN` رزرو نشده بود و URL همان `unsnap-reapply-confetti` بود؛
  اگر تغییر کرد `RAG_REMOTE_URL` لپ‌تاپ باید به‌روز شود.)
- اگر dataset دوباره به نسخهٔ قدیمی برگردد، گارد `corpus hash` در notebook
  جلوی rebuild را می‌گیرد؛ عمداً fail-fast است.
- روی Kaggle، پس از تغییر زیپ/داده، **restart** لازم است؛ اپ در حال اجرا و
  ماژول‌های import‌شده در حافظه می‌مانند.
- هیچ LLM generation call انجام نشد؛ فقط `/health`، `/chunks/status` و
  `/search` صدا زده شد.
- کلید API در هیچ فایل commit‌شده‌ای نیست.

## بازتولید

```powershell
cd D:\Thesis\kntu-rag-release
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\run_smoke.ps1 `
  --json-out testing\reports\a5_final_pass_20261212\smoke_final.json
```

انتظار: `"status": "PASS"` و کد خروج ۰.
