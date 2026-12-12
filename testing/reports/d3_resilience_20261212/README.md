# D3 — turn deadline، shared client، retry budget و circuit breaker (2026-12-12)

## وضعیت: ✅ پیاده‌سازی شد (تست قطعی واقعی به D2 موکول است)

مسیر چت در دمو به یک hop شکننده وابسته است: تونل ngrok → engine کگل → مدل.
سه شکست رایج داشتیم که هیچ‌کدام سقف زمانی/محافظ نداشتند:

1. تونل قطع می‌شد و هر درخواست تا ۴ بار بدون jitter تلاش می‌کرد.
2. تونل مرده می‌ماند و درخواست‌های بعدی هم همان چرخه را تکرار می‌کردند.
3. یک turn می‌توانست بی‌نهایت slot اشغال کند (بدون deadline).

## چه چیزی اضافه شد

### 1) `TURN_DEADLINE_SECONDS` (پیش‌فرض ۱۸۰s، `0` = خاموش)

- در `backend/routers/chat.py` روی `rag_service.get_answer` با `asyncio.timeout`.
- در timeout: `504` با پیام فارسی، counter `chat_deadline`، و turn با
  `status=failed, error_code=turn_deadline` ذخیره می‌شود.
- `except HTTPException: raise` اضافه شد تا خطای ۵۰۴ به‌عنوان
  `generation_error` بازنویسی نشود.

### 2) Shared HTTP client (`services/rag_remote.py`)

- یک `httpx.AsyncClient` per event loop (WeakKeyDictionary) و یک `httpx.Client`
  مشترک برای مسیرهای sync؛ قبلاً هر درخواست handshake تازه TLS می‌زد.
- `aclose()` / `close()` و فراخوانی در shutdown مربوط به `main.py` lifespan.

### 3) Retry با jitter و budget

- `RAG_REMOTE_RETRIES` (پیش‌فرض ۲)، `RAG_REMOTE_RETRY_BACKOFF`،
  `RAG_REMOTE_RETRY_MAX_DELAY`.
- تأخیر = `min(cap, backoff * 2**attempt)` و سپس jitter در `[delay/2, delay]`
  تا درخواست‌های هم‌زمان هم‌فاز retry نکنند.

### 4) Circuit breaker

- `RAG_REMOTE_BREAKER_THRESHOLD` (پیش‌فرض ۵ خطای transport متوالی) و
  `RAG_REMOTE_BREAKER_COOLDOWN` (پیش‌فرض ۳۰s).
- حالت‌ها: `closed` → `open` → `half_open` (یک probe) → `closed`.
- وقتی open است، فراخوانی‌ها بدون HTTP fail-fast می‌شوند
  (`RemoteUnavailable`) و caller مثل قبل به mock fallback می‌رود.
- خطای HTTP status/parse شمارندهٔ transport را بالا نمی‌برد (تونل جواب داده).
- `probe_health()` عمداً breaker را bypass می‌کند تا بازیابی تونل دیده شود.
- وضعیت در `GET /admin/metrics` → `remote: {enabled, circuit}`.

## تست‌ها

`backend/tests/test_remote_resilience.py` (۸ تست):

- jitter در بازهٔ درست و سقف‌دار؛
- open شدن پس از threshold، half-open بعد از cooldown، بازگشت به open با
  probe ناموفق و بسته شدن با probe موفق؛
- fail-fast بدون هیچ HTTP call وقتی breaker open است؛
- خطای status باعث open شدن نمی‌شود؛
- reuse شدن clientهای async و sync.

`backend/tests/test_chat_deadline.py` (۲ تست):

- turn کند → `504` + `turn.status=failed` و `error_code=turn_deadline`؛
- `TURN_DEADLINE_SECONDS=0` → turn کند کامل می‌شود (deadline خاموش).

```
python -m pytest -q      # 522 passed
```

## بررسی زنده (engine کگل بالا)

```
enabled: True
health ok: ok 1861 | reuse ok: True
circuit: closed
```

(دو `/health` پشت‌سرهم با همان client؛ بدون LLM call.)

## چیزهایی که هنوز مانده (صادقانه)

- **تست قطعی کامل** (بستن واقعی SSE وسط stream و اثبات آزاد شدن slot) هنوز
  خودکار نشده؛ رفتار موجود (`CancelledError`/`GeneratorExit` →
  `status=cancelled` + نگه‌داشتن متن ناقص) از قبل بود ولی تست ندارد.
- برای stream، deadline کل turn اعمال نشده؛ فقط مسیر non-stream. استال بین
  توکن‌ها را D2 (load test) باید بسنجد.
- `TURN_DEADLINE_SECONDS` پیش‌فرض ۱۸۰s است؛ با مدل کند LM Studio ممکن است
  لازم شود بالاتر برود.

## ریسک‌ها

- کاهش retries از ۳ به ۲ تعداد تلاش کل را از ۴ به ۳ رساند؛ برای تونل ngrok
  کافی است ولی اگر شبکه بدتر شد `RAG_REMOTE_RETRIES=3` بگذار.
- breaker مشترک بین search و rerank است؛ ۵ خطای transport متوالی (حتی از
  rerank) آن را باز می‌کند — عمدی است تا ترافیک مرده تولید نشود.
