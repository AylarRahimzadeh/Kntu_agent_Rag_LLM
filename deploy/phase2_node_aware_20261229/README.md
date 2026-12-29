# Phase 2 deploy/rollback bundle — node-aware retrieval & reranking (backend opt-in)

**تاریخ:** ۲۰۲۶-۱۲-۲۹
**نوع تغییر:** فقط backend محلی (`KNTU-Agentic-RAG-Chatbot-main/backend`). هیچ تغییری در پیکره، ایندکس Chroma/BM25 یا کد سرور Kaggle لازم نیست؛ سرور همان `phase3-v3-table` (۴۰۲۲ قطعه) باقی می‌ماند.

## فعال‌سازی

در فایل `KNTU-Agentic-RAG-Chatbot-main/backend/.env` (یا محیط اجرای backend) قرار دهید و backend را ری‌استارت کنید:

```env
NODE_AWARE_RETRIEVAL=1
NODE_AWARE_POOL_K=32
NODE_AWARE_PATH_CONTEXT=1
NODE_AWARE_BOOST_ALPHA=0.05
NODE_AWARE_DEDUP=path
```

- پیش‌فرض همهٔ پرچم‌ها خاموش/محافظه‌کارانه است؛ با `NODE_AWARE_RETRIEVAL=0` (یا حذف متغیر) رفتار فاز ۱ بدون تغییر بازمی‌گردد.
- `NODE_AWARE_POOL_K`: عمق استخر hybrid پیش از `/rerank` (پیشنهاد ۳۲؛ ۱۶–۴۰ پشتیبانی می‌شود).
- `NODE_AWARE_PATH_CONTEXT`: افزودن مسیر فشردهٔ گره به ابتدای متن ارسالی به `/rerank`.
- `NODE_AWARE_BOOST_ALPHA`: وزن تقویت قصد صریح گره/موجودیت (پیشنهاد `0.05`؛ `0` خاموش).
- `NODE_AWARE_DEDUP`: `none` / `text` / `path` / `both` (پیشنهاد `path`).
- فقط وقتی `agentic_v2` فعال باشد (پیش‌فرض تولید `true`) این مسیر اجرا می‌شود.

## بررسی سلامت پس از فعال‌سازی

1. `GET http://127.0.0.1:8000/healthz` → `200`.
2. یک پرسش آزمایشی از `/api/chat/query` بزنید؛ منابع خروجی باید `retriever="rerank+node"` داشته باشند و لاگ backend خطای `/rerank` نشان ندهد.
3. در SSE/فرادادهٔ `retrieval` (در پاسخ pipeline) یا لاگ‌ها باید `node_aware=true` و `node_aware_pool_k=32` دیده شود. در صورت خطای موقت `/rerank`، `node_aware_rerank=fallback_hybrid` ثبت می‌شود و سیستم به ترتیب hybrid برمی‌گردد.
4. تست‌ها:
   ```powershell
   cd KNTU-Agentic-RAG-Chatbot-main\backend
   python -m pytest tests\test_node_rerank.py tests\test_node_rerank_pipeline.py tests\test_dual_rerank_flag.py tests\test_degree_filter.py -q
   ```

## Rollback

- `NODE_AWARE_RETRIEVAL=0` (یا حذف متغیر) و ری‌استارت backend → رفتار فاز ۱.
- بدون نیاز به reindex، پاک‌کردن داده، تغییر سرور یا rollback ایندکس.

## فایل‌های کلیدی

- `KNTU-Agentic-RAG-Chatbot-main/backend/services/node_rerank.py` (جدید)
- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/pipeline.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/fusion.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/config.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/docs/FEATURE_FLAGS.md`
- گزارش کامل: `testing/reports/phase2_v3/PHASE2_REPORT.md`
