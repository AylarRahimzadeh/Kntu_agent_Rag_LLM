# A5 engine deploy bundle (2026-12-10)

## وضعیت فعلی

- Kaggle engine بالاست: `/health` = 1861/1861/1861.
- chunks جدید با `POST /chunks` روی index رفت (۱۸۶۱ رکورد، ۲۰۰ OK).
- `approval_date=1402/07/01` در search live دیده می‌شود.
- اما `calendar`/`amendment_date`/`effective_date` هنوز null هستند و
  `/chunks/status?build_id=phase3-v1` صفر است → **کد deployشده قدیمی است**.

## فایل‌هایی که باید در notebook جایگزین شوند

همهٔ این پنج فایل از commit `8dc5035` (PE-T22 prep) لازم‌اند:

| فایل | چرا لازم است |
|---|---|
| `serving/phase3_indexer.py` | `amendment_date`/`parent_doc_id` و `build_id` را در metadata chunk می‌نویسد |
| `serving/engine_manager.py` | `_to_source` فیلدهای `amendment_date`/`parent_doc_id`/`calendar`/`effective_date`/`valid_until` را برمی‌گرداند |
| `modules/vector_store/chroma_store.py` | default metadata keys برای `amendment_date`/`parent_doc_id`/`calendar` را نگه می‌دارد |
| `pipeline/rag_orchestrator.py` | فیلدهای metadata را در source/prompt عبور می‌دهد |
| `modules/generation/rag_prompt.py` | header پرامپت شامل اصلاحیه/اعتبار/سند والد می‌شود |

> `serving/app.py` لازم نیست؛ endpointهای `/chunks` و `/chunks/status` در نسخهٔ
> deployشده وجود دارند (همین الان با آن‌ها push کردیم).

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

## ساخت bundle آماده

```powershell
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\prepare_upload.ps1
```

خروجی در `deploy/a5_engine_20261210/upload/` ساخته می‌شود:

```
upload/
  serving/phase3_indexer.py
  serving/engine_manager.py
  modules/vector_store/chroma_store.py
  pipeline/rag_orchestrator.py
  modules/generation/rag_prompt.py
  chunks.jsonl
```

## زیپ آمادهٔ engine

```
D:\Thesis\kntu-rag-release\deploy\a5_engine_20261210\upload\Agentic-RAG-Edu-engine-a5-20261210.zip
```

- ۱۸۳ فایل، ~۰.۹۵ MB
- نسخهٔ کپی‌شده روی Desktop:
  `C:\Users\USER\Desktop\Agentic-RAG-Edu-engine-a5-20261210.zip`
- شامل `serving/`, `modules/`, `pipeline/`, `core/`, `config/`, `requirements.txt` و
  `A5_DEPLOY_README.md`
- پنج فایل A5 داخل زیپ هستند.

ساخت مجدد با PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\build_engine_zip.ps1
```

روش جایگزینی در Kaggle:

```python
# 1) backup
!cd /kaggle/working && rm -rf project_old && mv project project_old
# 2) extract
!cd /kaggle/working && mkdir project && unzip -q /kaggle/working/Agentic-RAG-Edu-engine-a5-20261210.zip -d project
# 3) restart kernel, then run the engine cells again
```

## اجرای smoke از کجا؟

ساده‌ترین راه (env خودکار از `.env`):

```powershell
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\run_smoke.ps1
```

یا دستی از **ریشهٔ ریپوی `kntu-rag-release`**، نه از `backend/` یا `testing/`:

```powershell
cd D:\Thesis\kntu-rag-release
$env:RAG_REMOTE_URL = "https://unsnap-reapply-confetti.ngrok-free.dev"
$env:RAG_REMOTE_API_KEY = "<your-real-key>"
python testing\a5_smoke.py
```

یا بدون نوشتن کلید در history:

```powershell
$envFile = "D:\Thesis\final_match\KNTU-Agentic-RAG-Chatbot-main\backend\.env"
Get-Content $envFile | ForEach-Object {
  if ($_ -match '^\s*([^#=]+)=(.*)$') {
    Set-Item -Path "Env:$($matches[1].Trim())" -Value $matches[2].Trim()
  }
}
cd D:\Thesis\kntu-rag-release
python testing\a5_smoke.py
```

### خطاهای رایج

- `can't open file ... testing\a5_smoke.py`: از مسیر اشتباه اجرا شده؛ از ریشهٔ
  `kntu-rag-release` اجرا کن.
- `401 Unauthorized`: `RAG_REMOTE_API_KEY` تنظیم نشده یا `<key>` را با کلید واقعی
  جایگزین نکرده‌ای.
- `The '<' operator is reserved`: PowerShell دستور `<key>` را redirection می‌بیند؛
  از متغیر محیطی یا کلید واقعی استفاده کن.

## اگر boot_id عوض شد ولی smoke هنوز FAIL است

`boot_id` عوض شدن یعنی kernel restart شده، ولی اگر `/chunks/status?build_id=phase3-v1`
هنوز 0 است و `calendar` null می‌ماند، یعنی **کد جدید load نشده**.
شایع‌ترین علت: Cell 1 دوباره `rm -rf project && git clone` را اجرا کرده و زیپ را
پاک/بازنویسی کرده است.

راه درست:

1. Cell 1 (clone) را اجرا کن.
2. زیپ را در `/kaggle/working/` آپلود کن.
3. سلول `deploy/a5_engine_20261210/kaggle_patch_cell.py` را در notebook اجرا کن
   (بعد از Cell 1 و قبل از Cell 4).
4. kernel را restart کن.
5. **Cell 1 را دوباره اجرا نکن**؛ فقط Cell 2b/3/4 را اجرا کن.
6. smoke.

### تشخیص سریع در Kaggle

```python
import serving.phase3_indexer as p
print(p.__file__)
print("amendment_date" in open(p.__file__, encoding="utf-8").read())
```

اگر `False` بود، فایل قدیمی load شده است. مسیر `p.__file__` باید داخل
`/kaggle/working/project/serving/` باشد، نه `project_old` یا مسیر دیگری.

## مراحل

1. پنج فایل کد را در notebook جایگزین کن (یا repo را به همان نسخه به‌روزرسانی کن).
2. chunks جدید را در dataset قرار بده یا `RAG_INDEX_SEED=0` بگذار.
3. notebook را restart کن.
4. اگر seed صفر است، اول chunks را push کن:

```
POST /chunks
{"chunks": [...], "build_id": "phase3-v1", "replace_all": true, "finalize": true}
```

5. smoke:

```powershell
python testing/a5_smoke.py --base-url https://unsnap-reapply-confetti.ngrok-free.dev --api-key <key>
```

6. smoke باید این‌ها را پاس کند:

- `/health`: ۱۸۶۱/۱۸۶۱/۱۸۶۱
- `/chunks/status?build_id=phase3-v1`: phase3_count=۱۸۶۱
- `all-regulation-001`: `approval_date=1402/07/01`, `calendar=jalali`
- `doctorate-regulation_amendment-001`: `amendment_date=1394/02/01`,
  `effective_date=1394/02/01`
- `bachelor-regulation_amendment-001` در sources نباشد

7. فقط بعد از PASS:

```powershell
python testing/a5_smoke.py --base-url ... --api-key ... --clear-reindex --yes
```

## Rollback

اگر index خراب شد، `POST /index` با dataset فعلی (یا chunks جدید) آن را
بازسازی می‌کند. backup محلی دیتاست در `dataset-audit/backups/` است.
