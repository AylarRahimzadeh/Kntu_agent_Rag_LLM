# گزارش وضعیت رودمپ — 2026-12-12

این جلسه سه کار انجام شد: بستن A5 با شواهد زنده، رفع یک باگ موتور که
پذیرش A5 را غیرممکن کرده بود، و پیاده‌سازی D3. بقیهٔ آیتم‌های رودمپ صریحاً
BLOCKED هستند (نه انجام‌نشده به‌خاطر فراموشی) و دلیلشان پایین آمده است.

## ۱) A5 — ✅ بسته شد

`testing/reports/a5_final_pass_20261212/`

| بررسی | مقدار |
|---|---|
| `phase3_count` | ۱۸۶۱ |
| `calendar` | `jalali` |
| `approval_date` | `1402/07/01` |
| `amendment_date` / `effective_date` | `1394/02/01` |
| duplicate `bachelor-regulation_amendment-001` | غایب |
| `reindex_pending` | `false` |

قبل از این جلسه smoke با `phase3_count=0` fail می‌شد. دو علت داشت:

1. **کد قدیمی** — سلول overlay فقط وقتی اعمال می‌شد که
   `serving/phase3_indexer.py` وجود نداشته باشد؛ بعد از clone وجود داشت، پس
   هیچ overlayای اجرا نمی‌شد. زیپ به‌صورت دیتاست هم extract می‌شود (پوشه، نه
   فایل `.zip`) — سلول patch حالا هر دو حالت را می‌شناسد.
2. **باگ ChromaDB** — `chunks_status` فیلتر
   `{corpus, build_id}` را مستقیم به `where` می‌داد؛ ChromaDB فقط یک کلید
   سطح‌بالا می‌پذیرد و `ValueError` در `except: pass` بلعیده می‌شد؛ نتیجه:
   `phase3_count=0` برای index سالم. رفع با `normalize_where` (→ `$and`) و
   تست‌های `test_chroma_where.py`.

commitها: `b5a0e66` (رفع باگ موتور)، `7916024` (گزارش قبولی A5)،
`ca38ab3` (اسکریپت بازتولید نوتبوک)، `50ecd22` (پشتیبانی از دیتاست extract‌شده).

## ۲) D3 — 🟡 پیاده‌سازی کامل شد

`testing/reports/d3_resilience_20261212/`

- `TURN_DEADLINE_SECONDS` (۱۸۰s، `0`=خاموش): timeout → `504` + turn
  `failed/turn_deadline` + counter `chat_deadline`.
- Shared httpx client (async per-loop + sync) با بستن در shutdown.
- Retry با exponential backoff + jitter داخل budget.
- Circuit breaker: threshold ۵ خطای transport، cooldown ۳۰s، half-open probe،
  fail-fast؛ وضعیت در `/admin/metrics`.
- ۱۰ تست جدید؛ کل بک‌اند: **522 passed**.
- بررسی زندهٔ client روی engine کگل: `health ok 1861 | circuit closed`.

commit: `113c076`.

## ۳) وضعیت بقیهٔ رودمپ

| تسک | وضعیت | دلیل |
|---|---|---|
| B1 frozen test set | 🟡 candidate ۱۹۲ سؤالی | نیاز به دو annotator انسانی + kappa؛ کار نرم‌افزاری‌اش تمام است |
| B2 real eval + baseline | ⛔ BLOCKED | LM Studio خاموش است (`localhost:1234` → connection refused) |
| B3 policy taxonomy/confusion | ⛔ BLOCKED | وابسته به B2 |
| C1 evidence sufficiency | ⛔ BLOCKED | وابسته به B2 + کالیبراسیون روی خروجی واقعی LLM |
| C2 citation verifier واقعی | ⛔ BLOCKED | نیاز به NLI/LLM؛ scaffold موجود است |
| C3 stale/superseded enforcement | ⛔ BLOCKED (جزئی) | metadata الان live است، ولی پذیرش آن ۲۰ سؤال time-sensitive با LLM است |
| C4 deterministic router | ✅ | قبلاً کامل؛ سنجش ۳۰٪ ترافیک واقعی در دمو باز |
| D1 RW lock / lock-free health / حذف rerank داخلی | ⛔ باز | نیاز به تغییر engine + redeploy کگل + سنجش throughput؛ عمداً بعد از تثبیت A5 |
| D2 load test + SLO | ⛔ BLOCKED | وابسته به D1؛ real mode هم LM Studio می‌خواهد |
| D3 | 🟡 | تست قطعی/بار واقعی به D2 موکول شد |

## ۴) تست و سلامت

```
backend:            522 passed
dataset/tooling:     28 passed (بدون تغییر)
engine zip:          184 files, بدون تغییر در این جلسه
live engine:         /health 1861/1861/1861, phase3-v1
```

## ۵) ریسک‌ها

- Kaggle بعد از idle می‌خوابد؛ URL ngrok و `boot_id` عوض می‌شوند. برای دمو
  `NGROK_DOMAIN` رزرو شود.
- اگر دیتاست chunks به نسخهٔ قدیمی برگردد، گارد `corpus hash` در نوتبوک
  rebuild را متوقف می‌کند (fail-fast عمدی).
- breaker مشترک بین `/search` و `/rerank` است؛ ۵ خطای transport متوالی آن را
  باز می‌کند (تا ترافیک مرده تولید نشود). با شبکهٔ بدتر
  `RAG_REMOTE_RETRIES=3` منطقی است.
- deadline فقط روی مسیر non-stream اعمال شده؛ استال وسط stream را باید D2
  بسنجد.

## ۶) گام بعدی پیشنهادی

1. اگر LM Studio بالا آمد: B2 (baseline واقعی) → B3 → C1/C2.
2. موازی و بدون LLM: human verification B1 (۶۶ مورد) و سپس
   `freeze --version v2-b1-192-final`.
3. D1 فقط وقتی ارزش دارد که بودجهٔ یک redeploy دیگر کگل + اندازه‌گیری
   throughput باشد.
