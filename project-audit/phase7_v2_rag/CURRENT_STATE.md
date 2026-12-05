# وضعیت فعلی — شروع فاز ۷

تاریخ: ۲۰۲۶-۱۲-۰۴

## ۱. خروجی تحویل‌شده به استاد

| مورد | مقدار |
|---|---|
| فایل zip | `D:\Thesis\final_match\dataset-audit\KNTU_Knowledge_Base_2026-12-03.zip` |
| SHA-256 | `B1CD401FEEDBAE0A892208B36142D07CA8FC00B2D0976961BF7D2C932F241053` |
| فایل checksum | `KNTU_Knowledge_Base_2026-12-03.zip.sha256` |
| گزارش رسمی داخل zip | `KNTU_Knowledge_Base_Report.md` |
| فولدر کاری | `D:\Thesis\final_match\dataset-audit\kntu_knowledge_base` |

### آمار خروجی

| شاخص | مقدار |
|---|---:|
| ردیف‌های manifest | ۱۸۳ |
| سند تکراری حذف‌شده | ۱ (`bachelor-regulation_amendment-001`) |
| اسناد یکتا | ۱۸۲ |
| چانک‌ها | ۱۸۶۱ |
| اسناد مقرره‌ای | ۱۲ |
| چانک مقرره‌ای | ۳۸۸ |
| اسناد غیرمقرره‌ای | ۱۷۰ |
| چانک غیرمقرره‌ای | ۱۴۷۳ |
| چانک با صفحه | ۱۰۴۷ |
| اشارهٔ تاریخی | ۴۱ |
| سند با تاریخ اجرا | ۳ |
| بند شناسایی‌شده | ۸۱ |
| ارجاع متقابل | ۹۹ (۴۹ resolved / ۵۰ unresolved) |
| اصلاح بدنه | ۵۹ مورد در ۴۴ چانک |
| نرمال‌سازی نویسه | ۱۱۰ چانک |
| صفحهٔ اصلاح‌شده | ۷۳۰ |
| اصلاح عنوان | ۱ |

### نکات داده

- تاریخ اجرا فقط برای `bachelor-regulation-002`،
  `bachelor-regulation-003` و `master-instruction-001` مستند است.
- `valid_until` برای همه `null` و `valid_until_status=open_ended` است.
- فقط ۱ اصلاح بدنه شاهد مستقیم PDF داشت؛ بقیه با دیکشنری محافظه‌کارانهٔ OCR
  و با ثبت در `catalog/editorial_fixes.csv` انجام شده‌اند.
- متن اصلی همهٔ چانک‌ها در `text_original` و تغییرها در `corrections` حفظ شده‌اند.
- تگ مقطع در سطح **ماده** برای اسناد `all` وجود ندارد؛ منبع فقط degree در سطح
  سند دارد.

## ۲. دیتابیس فعلی Kaggle

دیتابیس production فعلی از `dataset-audit/knowledge/chunks.jsonl` ساخته می‌شود
و `build_id=phase3-v1` دارد.

- تعداد: ۱۸۶۱ چانک
- Chroma + BM25
- مسیر seed روی Kaggle:
  `/kaggle/input/kntu-phase3/chunks.jsonl` (طبق `phase3_deploy.md`)
- متغیرهای مهم:
  - `RAG_PHASE3_CHUNKS`
  - `RAG_INDEX_SEED=0`
  - `RAG_WORK_DIR=/tmp/kntu_rag_serving`

### وضعیت فعلی ایندکس

```powershell
curl.exe "$env:RAG_REMOTE_URL/chunks/status?build_id=phase3-v1" `
  -H "Authorization: Bearer $env:RAG_REMOTE_API_KEY"
```

خروجی سالم باید داشته باشد:

```json
{
  "phase3_count": 1861,
  "bm25_count": 1861
}
```

### نکتهٔ مهم

خروجی جدید استاد (`kntu_knowledge_base`) **به‌طور خودکار** در Kaggle بارگذاری
نمی‌شود. دیتابیس فعلی همان `chunks.jsonl` قدیمی است. برای تست نسخهٔ کامل، باید
`chunks_v2.jsonl` ساخته و با `build_id=phase3-v2` ایندکس شود.

## ۳. وضعیت Metadata در ایندکس و Prompt

### `phase3_indexer.py`

این فیلدها را در Chroma ذخیره می‌کند:

- `degree`، `degree_primary`، `degree_all`، `degree_bachelor`، `degree_master`، `degree_doctorate`
- `doc_type`، `topic`، `approving_body`، `approval_date`، `effective_date`، `valid_until`، `status`
- `source_path`، `page`، `article_no`، `note_no`، `clause_no`
- `keywords`، `cross_refs`، `quality`، `chunk_kind`
- `title`، `year`، `audience`، `track`، `token_estimate`

### `rag_prompt.py`

در حال حاضر Prompt فقط این Metadata را به مدل می‌دهد:

- `regulation_title`
- `regulation_year`
- `approval_date`
- `hierarchy_path`

یعنی `topic`، `status`، `effective_date`، `valid_until`، `article_no`،
`note_no`، `page`، `clauses` و `prev/next` به‌طور خودکار به مدل نمی‌رسند.

## ۴. شکاف‌های هدف فاز ۷

1. ساخت `chunks_v2.jsonl` از `kntu_corpus_all.json` با حفظ `chunk_id`.
2. ذخیرهٔ Metadataهای جدید در Chroma (فیلدهای فیلترپذیر و سبک).
3. استفادهٔ هدفمند از Metadata در Prompt (بدون تورم توکن).
4. ساخت ایندکس محلی و remote با `build_id=phase3-v2`.
5. مقایسهٔ v1/v2 روی سؤال‌های طلایی و اندازه‌گیری latency.
6. تصمیم کنترل‌شده: سوییچ به v2 فقط در صورت بهتر بودن.

## ۵. فایل‌های مرجع

| فایل | نقش |
|---|---|
| `dataset-audit/kntu_knowledge_base/corpus/kntu_corpus_all.json` | خروجی جامع ۱۸۲ سند و ۱۸۶۱ چانک |
| `dataset-audit/kntu_knowledge_base/corpus/documents/<doc_id>.json` | JSON هر سند |
| `dataset-audit/knowledge/chunks.jsonl` | منبع ایندکس فعلی v1 |
| `dataset-audit/knowledge/articles.jsonl` | ساختار ماده/تبصره |
| `dataset-audit/knowledge/cross_refs.jsonl` | ارجاع‌های غنی‌شده |
| `dataset-audit/phase3_push_remote.py` | پوش batch به `POST /chunks` |
| `dataset-audit/phase3_build_index.py` | ساخت ایندکس محلی |
| `dataset-audit/phase4_eval.py` | ارزیابی baseline/graph |
| `Agentic-RAG-Edu-main/serving/phase3_indexer.py` | نقشهٔ Metadata ایندکس |
| `Agentic-RAG-Edu-main/modules/generation/rag_prompt.py` | ساخت Prompt |
| `KNTU-Agentic-RAG-Chatbot-main/backend/config.py` | تنظیمات remote |

## ۶. محدودیت‌های محیط

- Windows / PowerShell
- برای اسکریپت‌های فارسی‌چاپ: `$env:PYTHONIOENCODING='utf-8'`
- venv فاز ۳: `Agentic-RAG-Edu-main\.venv_phase3\Scripts\python.exe`
- backend: `KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe`
- `/tmp` در Kaggle با restart پاک می‌شود؛ `RAG_PHASE3_CHUNKS` باید به دیتاست پایدار اشاره کند.

---

## ۷. به‌روزرسانی پس از اجرای فاز ۷ (۲۰۲۶-۱۲-۰۴)

- `dataset-audit/knowledge_v2/chunks_v2.jsonl` ساخته شد: ۱۸۶۱ چانک، همان
  `chunk_id`های v1، متن اصلاح‌شده و Metadata جدید.
- ایندکس محلی `phase3-v2` در `dataset-audit/knowledge_v2/phase3_index/` با
  collection `persian_rag__phase3_v2_local` ساخته شد: Chroma/BM25 = ۱۸۶۱.
- `phase3_indexer.py`، `chroma_store.py` و `rag_prompt.py` گسترش یافتند.
- A/B روی ۳۰ سؤال طلایی: کیفیت بازیابی v2 بهتر نشد (mixed).
- A/B صفحه‌محور روی ۲۵ پراب جدید: بازیابی هر دو یکسان، اما `page_accuracy`
  از ۰٪ به ۸۰٪ و `page_presence@8` از ۷٪ به ۵۱٪ رسید. بنابراین v2 کاندید
  rollout است؛ production فعلاً روی v1 می‌ماند تا مسیر امن remote آماده شود.
- Remote push/latency انجام نشد: `BLOCKED`. `backend/.env` URL/key دارد، ولی
  `/health` و `/chunks/status` پاسخ ۴۰۴ می‌دهند (URL کهنه یا موتور پشت تونل
  نیست). همچنین `replace_all=true` در ایندکسر فعلی کل collection را reset
  می‌کند و می‌تواند v1 را از بین ببرد.
- جزئیات: `project-audit/phase7_v2_rag/PHASE7_REPORT.md` و
  the phase-7 handoff (archived; not included).
