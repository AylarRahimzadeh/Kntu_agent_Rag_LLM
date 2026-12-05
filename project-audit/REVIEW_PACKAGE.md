# بستهٔ بازبینی نتایج فاز ۰ تا ۵

این فهرست برای ایجنت بازبین است. هدف: بررسی صحت گزارش‌ها، تطابق با کد، و اینکه هیچ تغییر خارج از دامنه انجام نشده باشد.

## ۱) حداقل لازم (اگر context محدود است)

1. `project-audit/plans/SQLITE_REFACTOR_ROADMAP.md`
2. `project-audit/phase0/PHASE0_REPORT.md`
3. `project-audit/phase1/PHASE1_REPORT.md`
4. `project-audit/phase2/PHASE2_REPORT.md`
5. `project-audit/phase3/PHASE3_REPORT.md`
6. `project-audit/phase4/PHASE4_REPORT.md`
7. `project-audit/phase4/CHAT_TURN_RECOVERY_REPORT.md`
8. `project-audit/phase5/PHASE5_REPORT.md`
9. `project-audit/REVIEW_PACKAGE.md` (همین فایل)

## ۲) طرح‌های migration

- `project-audit/phase2/MIGRATION_PLAN.md`
- `project-audit/phase3/MIGRATION_PLAN.md`
- `project-audit/phase5/MIGRATION_PLAN.md`
- `project-audit/phase5/POSTGRES.md`

## ۳) کد اپ که تغییر کرده (tracked)

- `KNTU-Agentic-RAG-Chatbot-main/backend/config.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/database.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/main.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/models.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/schemas.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/routers/chat.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/routers/documents.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/analytics_service.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/document_service.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/memory_service.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/rag_service.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/settings_service.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/token_budget.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/pipeline.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/tests/test_token_budget.py`

## ۴) فایل‌های جدید اپ

- `KNTU-Agentic-RAG-Chatbot-main/backend/services/db_metrics.py`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/chat_turn_service.py`

## ۵) فرانت‌اند تغییرکرده

- `KNTU-Agentic-RAG-Chatbot-main/frontend/src/context/ChatContext.jsx`
- `KNTU-Agentic-RAG-Chatbot-main/frontend/src/components/chat/MessageBubble.jsx`
- `KNTU-Agentic-RAG-Chatbot-main/frontend/src/components/chat/ConversationTranscript.jsx`
- `KNTU-Agentic-RAG-Chatbot-main/frontend/src/services/chatService.js`

## ۶) شواهد عددی (آخرین نسخهٔ هر فاز)

- `project-audit/phase0/results/baseline-20261125T172228Z.json`
- `project-audit/phase0/results/db-snapshot-baseline.json`
- `project-audit/phase0/results/db-access-map.md`
- `project-audit/phase1/results/phase1-20261125T173258Z.json`
- `project-audit/phase2/results/phase2-20261125T173913Z.json`
- `project-audit/phase2/results/db-snapshot-pre-migration.json`
- `project-audit/phase2/results/db-snapshot-after-migration.json`
- `project-audit/phase3/results/phase3-20261126T190037Z.json`
- `project-audit/phase3/results/cancel-20261126T184833Z.json`
- `project-audit/phase3/results/db-snapshot-pre-migration.json`
- `project-audit/phase3/results/db-snapshot-after-migration.json`
- `project-audit/phase4/results/phase4-20261126T190229Z.json`
- `project-audit/phase5/results/phase5-20261126T190025Z.json`
- `project-audit/phase5/results/schema-apply-live.json`
- `project-audit/phase5/results/db-snapshot-pre-migration.json`
- `project-audit/phase5/results/db-snapshot-after-phase5.json`

## ۷) harnessها (برای بررسی روش تست)

- `project-audit/phase0/sandbox_env.py`
- `project-audit/phase0/phase0_baseline.py`
- `project-audit/phase0/run_test_in_sandbox.py`
- `project-audit/phase2/apply_schema.py`
- `project-audit/phase2/phase2_verify.py`
- `project-audit/phase3/phase3_verify.py`
- `project-audit/phase3/cancel_abort_test.py`
- `project-audit/phase3/run_sandbox_server.py`
- `project-audit/phase4/load_test.py`
- `project-audit/phase4/run_load_server.py`
- `project-audit/phase4/recovery_verify.py`
- `project-audit/phase5/phase5_verify.py`
- `project-audit/phase5/quota_verify.py`
- `project-audit/phase5/postgres_ddl_check.py`
- `project-audit/phase5/migrate_sqlite_to_postgres.py`
- `project-audit/phase5/run_multiworker_server.py`

## ۸) چه چیزهایی را **ندهید**

- `KNTU-Agentic-RAG-Chatbot-main/backend/.venv/**`
- `KNTU-Agentic-RAG-Chatbot-main/backend/kntu_rag.db*` (دیتابیس)
- `KNTU-Agentic-RAG-Chatbot-main/backend/uploaded_docs/**`
- `project-audit/phase*/runs/**` (sandboxهای حجیم)
- `project-audit/phase0/backups/**` (به‌جز `backup_meta.json` در صورت نیاز)
- `node_modules/**`, `dist/**`, `test-results/**`
- `Report/**`, `All_22_Regulations.md`, فایل‌های docx/pdf
- تغییرات tracked نامرتبط با این کار (auth، calendar، ingestion، notification، ...)؛ این‌ها از قبل در working tree بودند.

## ۹) سؤال‌هایی که ایجنت بازبین باید جواب دهد

1. آیا هر عدد در گزارش‌ها با JSON متناظر همان فاز می‌خواند؟
2. آیا در بازهٔ RAG/LLM هیچ Session/Connection باز نمی‌ماند؟ (`chat_turn_service`، `routers/chat.py`)
3. آیا commit پنهان حافظه حذف شده و مالکیت commit روشن است؟ (`memory_service.save_inferred_facts`)
4. آیا Reindex طولانی حذف شده و قفل/۴۰۹/۴۰۹ واقعی است؟ (`document_service.reindex_all`، `models.ReindexJob`)
5. آیا status/lifecycle و cancellation کامل است؟ (`routers/chat.py`، `ChatTurn`، cancellation harness)
6. آیا recoveryهای startup درست و idempotent هستند؟ (`reindex`، `ChatTurn`)
7. آیا تغییرات خارج از دامنه (مدل/embedding/reranker/GPU/LLM/RLock/pool پیش‌فرض) وجود دارد؟
8. آیا migration/backfill طرح و اجرا با هم می‌خوانند و داده‌ها حفظ شده‌اند؟
9. آیا phase5 پیش‌فرض SQLite را نشکسته و مسیر Postgres صادقانه مستند شده است؟
10. آیا تست‌ها واقعاً روی sandbox اجرا شده‌اند و DB زنده دست‌نخورده است؟

## ۱۰) وضعیت Git

- HEAD: `12ed8f5416e2cc5c8d941b6d26414a9ecafee7cd`
- **هیچ commit ای در این کار انجام نشده است.**
- working tree شامل تغییرات tracked نامرتبط از قبل است؛ فقط فایل‌های بخش ۳–۵ به این کار مربوط‌اند.
