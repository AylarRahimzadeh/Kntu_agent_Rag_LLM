# A5 — Engine redeploy (2026-12-09)

## وضعیت: BLOCKED

در این محیط هیچ engine ریموتی configure نشده و دسترسی deploy/restart به Kaggle یا سرور وجود ندارد. بنابراین هیچ تماس واقعی با `/health`، `/chunks/status`، `/index` یا `/search` انجام نشد و هیچ عدد یا smoke جعلی ثبت نشد.

## شواهد (read-only)

| بررسی | نتیجه |
|---|---|
| `RAG_REMOTE_URL` | خالی / تنظیم‌نشده |
| `RAG_REMOTE_API_KEY` | خالی / تنظیم‌نشده |
| `backend/.env` | وجود ندارد؛ فقط `.env.example` هست |
| `config.remote_enabled()` | `False` |
| `rag_remote.is_enabled()` | `False` |
| دسترسی deploy/restart | در این workspace وجود ندارد |
| `GET /health` | انجام نشد (URL نداریم) |
| `GET /chunks/status` | انجام نشد (URL نداریم) |

```
RAG_REMOTE_URL=
RAG_REMOTE_API_KEY=
RAG_REMOTE_TIMEOUT=30
```

## وضعیت دیتاست/کد

| مورد | مقدار |
|---|---|
| `chunks.jsonl` | ۱۸۶۱ chunk |
| hash `chunks.jsonl` | `f4bf9107fee7f036dc4e9e3888d9ec02623457d50a5f2d524ed086686a39aca5` |
| `manifest.csv` hash | `8f2274134dbab108c7914ec71eb53538525d925809dfaf8c578daa52efafc8d0` |
| `reindex_pending` | `true` (`backend/index_state.json`) |
| کد `_to_source` | فیلدهای metadata جدید را برمی‌گرداند |
| کد `phase3_indexer.to_chunk` | فیلدهای metadata جدید را map می‌کند |

## برای رفع BLOCKED

1. `RAG_REMOTE_URL` و `RAG_REMOTE_API_KEY` را در `.env` یا environment تنظیم کن.
2. کد engine حاوی metadata جدید را deploy/restart کن.
3. `RAG_PHASE3_CHUNKS` را به `chunks.jsonl` جدید تنظیم کن.
4. `POST /index` یا `POST /chunks` با `replace_all=true` و `finalize=true`.
5. `/health` و `/chunks/status?build_id=phase3-v1` را چک کن: **۱۸۶۱ / ۱۸۶۱**.
6. smoke: `approval_date=1402/07/01` برای `all-regulation-001` و `amendment_date=1394/02/01` / `effective_date=1394/02/01` برای `doctorate-regulation_amendment-001`.
7. مطمئن شو `bachelor-regulation_amendment-001` برنمی‌گردد.
8. `reindex_pending=false` را ثبت کن.

### Smoke harness آماده

```powershell
python testing/a5_smoke.py --base-url https://<tunnel> --api-key <key>
python testing/a5_smoke.py --base-url https://<tunnel> --api-key <key> --json-out testing/reports/a5_engine_redeploy_20261209/smoke.json
python testing/a5_smoke.py --base-url https://<tunnel> --api-key <key> --clear-reindex --yes
```

- بدون URL: خروجی `BLOCKED` با exit code 2.
- بررسی‌ها: `/health` (۱۸۶۱/۱۸۶۱/۱۸۶۱)، `/chunks/status`، دو search برای metadata و absence سند duplicate.
- `--clear-reindex` فقط بعد از PASS کامل و با `--yes` انجام می‌شود.
- تست‌ها: `testing/tests/test_a5_smoke.py` — **8 passed**.

checklist کامل: `testing/reports/p1_metadata_apply_20261209/redeploy_checklist.md`

## محدودیت‌ها

- هیچ engine call انجام نشد.
- هیچ LLM generation call انجام نشد.
- هیچ write جدید روی manifest/chunks/final_database انجام نشد.
- هیچ push انجام نشد.
