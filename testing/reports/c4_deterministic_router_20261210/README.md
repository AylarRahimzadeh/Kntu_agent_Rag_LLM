# C4 — Deterministic pre-router (2026-12-10)

## دامنه

پرسش‌های بدون ابهام قبل از retrieval/LLM به‌صورت قطعی پاسخ داده می‌شوند:

| route | تصمیم | رفتار |
|---|---|---|
| `empty` | `clarify` | «سؤال خالی است...» |
| `social` | `social` | سلام/تشکر/خداحافظی/هویت |
| `out_of_scope` | `redirect` | فقط حوزهٔ مقررات آموزشی |
| `no_source` | `decline` | بعد از retrieval خالی؛ بدون LLM |

هر پرسش دیگر `None` می‌گیرد و مسیر عادی v2/stable را طی می‌کند.

## Feature flag

```python
DETERMINISTIC_ROUTER_MODE = "off" | "shadow" | "enforce"
```

- پیش‌فرض: **`enforce`**
- `shadow`: فقط classify + log؛ رفتار قبلی حفظ می‌شود.
- `off`: خاموش.
- برای rollback: `DETERMINISTIC_ROUTER_MODE=shadow` یا `off`.

## محل اتصال

- `agentic_v2.pipeline.answer_events`:
  - قبل از `rag_remote.is_enabled()` → empty/social/out_of_scope
  - بعد از `collect_evidence` و خالی بودن sources → no_source
- `services.rag_service.answer_events` (مسیر stable):
  - قبل از retrieval → empty/social/out_of_scope
- `no_source` در stable از قبل در `_generate_events` بدون LLM handled بود.

## الگوهای محافظه‌کارانه

`query_router.py` عمداً phrase-level است تا false positive ندهد:

- `هواپیما`، `بازیابی`، `ماشین حساب`، `دانلود فرم`، `شماره سریال مدرک` → route نمی‌شوند.
- اگر هر keyword درون‌حوزه‌ای (`دانشگاه`, `درس`, `مقطع`, `شهریه`, `مرخصی`, `فرم`, `مدرک`, ...) وجود داشته باشد، `out_of_scope` لغو می‌شود.
- `سلامت` با `سلام` اشتباه گرفته نمی‌شود (boundary بعد از greeting).
- `سلام، شرایط فارغ‌التحصیلی...` social نیست چون سؤال درون‌حوزه دارد.

## Observability

هر short-circuit یک counter می‌زند:

```
router_empty
router_social
router_out_of_scope
router_no_source
```

این counters از `GET /admin/metrics` (observability snapshot) قابل خواندن‌اند. نسبت
`sum(router_*) / chat_requests` همان معیار «درصد ترافیک بدون LLM» است.

## تست‌ها

```
Targeted: 19 passed  (tests/test_query_router.py)
Full backend: 512 passed, 1 warning in 3.00s
```

پوشش تست:
- empty/social/out-of-scope/no-source
- social با سؤال واقعی
- false-positiveهای `هواپیما/بازیابی/ماشین حساب/دانلود فرم/سریال مدرک`
- تصمیم/متادیتای policy
- modeهای off/shadow/enforce
- v2: social/out-of-scope/empty بدون remote، no-source بدون LLM
- stable: social بدون remote

## ریسک‌ها

1. heuristicها ممکن است در لبه‌ها false positive/negative بدهند؛ `shadow` برای مشاهده قبل از `enforce` وجود دارد.
2. معیار ≥۳۰٪ روی ترافیک واقعی demo هنوز اندازه‌گیری نشده؛ counters آماده‌اند.
3. `social`/`out_of_scope` فقط با keyword/phrase کار می‌کنند؛ سؤال‌های مبهم عمداً به LLM می‌روند.
4. `no_source` بعد از retrieval اجرا می‌شود؛ برای صرفه‌جویی کامل در latency باید A5/reindex هم انجام شود.

## Commit

```text
bfe882b feat(router): add C4 deterministic pre-router for unambiguous turns
```
