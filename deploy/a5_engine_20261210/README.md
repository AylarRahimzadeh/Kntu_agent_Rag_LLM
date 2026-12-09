# A5 engine deploy bundle (2026-12-10)

## وضعیت فعلی

- Kaggle engine بالاست: `/health` = 1861/1861/1861.
- chunks جدید با `POST /chunks` روی index رفت (۱۸۶۱ رکورد، ۲۰۰ OK).
- `approval_date=1402/07/01` در search live دیده می‌شود.
- اما `calendar`/`amendment_date`/`effective_date` هنوز null هستند و
  `/chunks/status?build_id=phase3-v1` صفر است → **کد deployشده قدیمی است**.

## فایل‌هایی که باید در notebook جایگزین شوند

از همین ریپو:

```
Agentic-RAG-Edu-main/serving/phase3_indexer.py
Agentic-RAG-Edu-main/serving/engine_manager.py
```

این دو فایل شامل `calendar`، `amendment_date`، `effective_date`،
`parent_doc_id`، `superseded_by` و `build_id` در metadata هستند.

## دیتاست chunks

فایل جدید:

```
dataset-audit/knowledge/chunks.jsonl
sha256 = e648ffdc744a47640c097b48d798f555f286b5154363203bcae39a5a4d178fa1
```

مسیر فعلی engine:

```
/kaggle/input/datasets/aylarrahimzadeh/kntu-phase3-chunks/chunks.jsonl
```

> ⚠️ اگر notebook با `RAG_INDEX_SEED=1` و همان dataset قدیمی restart شود،
> index با chunks قدیمی seed می‌شود و push فعلی از بین می‌رود.
> یکی از این دو کار لازم است:
>
> - dataset `kntu-phase3-chunks` را با `dataset-audit/knowledge/chunks.jsonl`
>   جدید جایگزین کن؛ یا
> - با `RAG_INDEX_SEED=0` restart کن و بعد از بالا آمدن دوباره
>   `POST /chunks` را با chunks جدید بزن.

## مراحل

1. دو فایل کد را در notebook جایگزین کن (یا repo را به همان نسخه به‌روزرسانی کن).
2. chunks جدید را در dataset قرار بده یا `RAG_INDEX_SEED=0` بگذار.
3. notebook را restart کن.
4. اگر seed صفر است:

```powershell
python testing/a5_smoke.py --base-url https://unsnap-reapply-confetti.ngrok-free.dev --api-key <key>
```

اگر index خالی بود، اول chunks را push کن:

```
POST /chunks
{"chunks": [...], "build_id": "phase3-v1", "replace_all": true, "finalize": true}
```

5. smoke باید این‌ها را پاس کند:

- `/health`: ۱۸۶۱/۱۸۶۱/۱۸۶۱
- `/chunks/status?build_id=phase3-v1`: phase3_count=۱۸۶۱
- `all-regulation-001`: `approval_date=1402/07/01`, `calendar=jalali`
- `doctorate-regulation_amendment-001`: `amendment_date=1394/02/01`,
  `effective_date=1394/02/01`
- `bachelor-regulation_amendment-001` در sources نباشد

6. فقط بعد از PASS:

```powershell
python testing/a5_smoke.py --base-url ... --api-key ... --clear-reindex --yes
```

## Rollback

اگر index خراب شد، `POST /index` با dataset فعلی (یا chunks جدید) آن را
بازسازی می‌کند. backup محلی دیتاست در `dataset-audit/backups/` است.
