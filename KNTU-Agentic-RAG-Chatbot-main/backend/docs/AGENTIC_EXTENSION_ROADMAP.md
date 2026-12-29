# نقشهٔ راه افزونهٔ ایجنتیک محدود (Bounded Agentic Extension)

**تاریخ:** 2026-12-21
**دامنه:** `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/` و اتصال آن به `services/rag_service.py`
**وضعیت:** پیش‌نویس برای پیاده‌سازی تدریجی؛ رفتار پیش‌فرض محصول تغییر نمی‌کند.

---

## 1) هدف و اصل حاکم

مسیر فعلی `agentic_v2` یک **Evidence-First Conversational RAG Pipeline با LLM Policy Routing** است:
DAG ثابت، تک‌مرحله‌ای، بدون Tool Registry و بدون حلقهٔ observe-act. این مسیر **Baseline** باقی می‌ماند و
هرگونه قابلیت جدید باید به‌صورت افزودنی، پشت Feature Flag، با بودجهٔ سخت و با امکان Fallback کامل اضافه شود.

**اصل کلیدی:** هیچ قابلیت جدیدی به‌طور پیش‌فرض روشن نمی‌شود و هیچ تغییری در promptهای فریز‌شدهٔ فعلی
(`policy.live`، `policy.structured`، `evidence.sufficiency`، `citation.verify`) بدون Snapshot جدید و
ارزیابی مستقل انجام نمی‌شود.

### خارج از دامنه (Non-Goals)

- ایجنت خودمختار با تصمیم آزاد دربارهٔ ابزارهای دلخواه
- ابزارهای نوشتنی (DB write، حذف، ارسال پیام، تغییر تقویم، اجرای کد، مرورگر، Shell)
- Multi-Agent واقعی یا Planner-Executor آزاد (ReAct باز)
- تغییر مسیر پیش‌فرض `agentic_v2_enabled` یا تغییر معنی `agent_mode="multi"` فعلی بدون مستندسازی
- تغییر یا حذف Golden Setهای B1/B2/B3/C1/C2/D1 پس از شروع ارزیابی

---

## 2) دارایی‌های فعلی که باید بازاستفاده شوند

| دارایی | مسیر | استفاده در این نقشهٔ راه |
|---|---|---|
| Pipeline فعلی | `agentic_v2/pipeline.py` | Baseline؛ نباید رفتارش عوض شود |
| Fusion | `agentic_v2/fusion.py` | حفظ می‌شود؛ در ابزار `search`/`rerank` استفاده می‌شود |
| سیاست تک‌مرحله‌ای | `agentic_v2/policy_prompt.py`, `policy_decision.py` | در مسیر Fallback و پاسخ نهایی |
| Evidence Sufficiency (C1) | `agentic_v2/evidence.py` | ابزار `assess_evidence` و تریگر Self-Correction |
| Citation Verifier (C2) | `agentic_v2/citation_verifier.py` | ابزار `verify_citations` و تریگر Self-Correction |
| Deterministic Router (C4) | `services/query_router.py` | مسیرهای ارزان و قطعی قبل از Planner/Loop |
| Forms Service | `services/forms_service.py` | ابزار Read-only آیندهٔ `get_form` |
| Memory / Facts | `services/memory_service.py`, `fact_extractor.py` | زمینهٔ دانشجو؛ فعلاً فقط خواندنی |
| LLM Transport | `services/llm_client.py` | تمام فراخوانی‌های Planner/Corrector از همین مسیر |
| Token Budget / Deadline | `services/token_budget.py`, `routers/chat.py` | سقف توکن و مهلت پاسخ SSE |
| Observability | `services/observability.py`, `system_events.py` | ثبت trace و رویدادها |
| Prompt Registry | `prompts/registry.py`, `tests/fixtures/prompts/` | فریز Promptها و Snapshotها |
| Eval Harness | `agentic_v2/eval_*.py`, `run_scenarios.py`, `golden_eval.py`, `testing/b1_real_eval.py` | ارزیابی A/B و Non-Regression |
| JMeter/Promptfoo | `testing/jmeter/`, `testing/promptfoo/` | بار، پایداری، SSE، بررسی‌های ساختاری |

---

## 3) Feature Flags و تنظیمات پیشنهادی

همهٔ Flagها در `config.py` و در صورت نیاز در `rag_settings.json` / `FEATURE_FLAGS.md` ثبت می‌شوند.
قاعدهٔ env override مثل بقیهٔ سیستم حفظ می‌شود.

| Flag / Setting | مقادیر | پیش‌فرض | فاز |
|---|---|---|---|
| `AGENT_TOOLS_MODE` | `off` / `shadow` | `off` | A |
| `SELF_CORRECTION_MODE` | `off` / `shadow` / `enforce` | `off` | B |
| `SELF_CORRECTION_MAX_RETRIES` | `0..2` | `1` | B |
| `PLANNER_MODE` | `off` / `shadow` / `enforce` | `off` | C |
| `PLANNER_MAX_SUBQUERIES` | `1..3` | `2` | C |
| `AGENT_LOOP_MODE` | `off` / `shadow` / `canary` / `enforce` | `off` | D |
| `AGENT_LOOP_MAX_STEPS` | `1..5` | `3` | D |
| `AGENT_LOOP_MAX_LLM_CALLS` | `1..6` | `4` | D |
| `AGENT_LOOP_DEADLINE_MS` | عدد صحیح | کمتر از مهلت فعلی Turn | D |
| `AGENT_LOOP_CANARY_PERCENT` | `0..100` | `0` | D |

> در حالت `shadow` نتیجهٔ زنده تغییر نمی‌کند و فقط plan/tool call/assessmentها ثبت می‌شوند.
> در حالت `enforce`/`canary` هر خطا، Timeout، خروجی نامعتبر یا اتمام بودجه باید به مسیر Baseline برگردد.

---

## 4) فازها

### فاز A — Tool Registry و Trace (بدون تغییر رفتار)

**هدف:** آماده‌سازی زیرساخت ابزارها و ردیابی، بدون هیچ تغییر در پاسخ کاربر.

**کارها:**
- ایجاد ماژول جدید مثلاً `agentic_v2/tools.py` (یا `agentic_v2/tools/`) با:
  - Schema ورودی/خروجی برای هر ابزار (Pydantic یا dataclass + validation دستی)
  - Allowlist صریح ابزارها
  - Timeout، اندازهٔ ورودی/خروجی و خطای استاندارد
- ابزارهای اولیهٔ Read-only:
  - `search(query, filters, top_k)` → wrapper روی `rag_remote.search` / `rag_service._search_real`
  - `rerank(query, candidates)` → wrapper روی `rag_remote.rerank`
  - `assess_evidence(question, sources)` → wrapper روی `agentic_v2.evidence.assess`
  - `verify_citations(answer, sources)` → wrapper روی `agentic_v2.citation_verifier`
  - `get_student_facts(username)` → فقط خواندن از Memory موجود (اختیاری)
- تعریف Trace Event واحد:
  - `turn_id`, `mode`, `step`, `tool_name`, `args_summary`, `status`, `duration_ms`, `error`
  - `plan`, `observation_summary`, `stop_reason`, `fallback_reason`
- اتصال Trace به `observability` و ذخیره‌سازی قابل قبول در گزارش‌ها (بدون تغییر Schema دیتابیس در این فاز)
- تست‌های واحد برای validation، Timeout، خطای ابزار و عدم فراخوانی ابزار غیرمجاز

**معیار پذیرش (DoD):**
- همهٔ تست‌های موجود سبز هستند و هیچ Snapshot پرامپتی تغییر نکرده است
- با `AGENT_TOOLS_MODE=off` پاسخ‌ها بایت‌به‌بایت/رفتاری مثل قبل هستند
- هیچ ابزار Write یا Network غیرمجاز در Registry نیست
- Trace در حالت `shadow` بدون اثر روی پاسخ تولید می‌شود

**ریسک:** کم — تغییر رفتار ندارد.

---

### فاز B — Self-Correction محدود

**هدف:** اصلاح خطاهای عینی پاسخ/شواهد با حداکثر یک تلاش مجدد و بدون حلقهٔ باز.

**تریگرهای مجاز (فقط سیگنال‌های عینی):**
- `C1` = `none` یا `partial` (در صورت فعال بودن C1)
- `C2` = `unsupported` یا پاسخ دارای claim بدون citation در موارد حساس
- `finish_reason` نشان‌دهندهٔ truncation باشد
- بازیابی اولیه خالی باشد یا خطای گذرای ابزار رخ داده باشد (فقط در صورت بودجه)

**استراتژی اصلاح (حداکثر ۱ بار، قابل افزایش به ۲ فقط با ارزیابی):**
- بازنویسی query با Prompt فریز و مجزا (نسخهٔ جدید در Prompt Registry) و جست‌وجوی مجدد
- Dedupe نتایج با نتایج قبلی و نگه‌داشتن بهترین مجموعهٔ شواهد
- برای citation: حذف/اصلاح claim بدون پشتوانه یا تبدیل به `clarify`/`decline`
- در صورت شکست مجدد: بازگشت به خروجی محافظه‌کارانه یا مسیر Baseline

**محدودیت‌ها:**
- بدون حلقهٔ بیش از سقف تعیین‌شده
- بدون تغییر بی‌صدا در پاسخ نهایی؛ همهٔ اصلاح‌ها در Trace و گزارش ثبت شوند
- رعایت Token Budget و Deadline موجود (قبل از اولین token در SSE)

**کارها:**
- `agentic_v2/self_correction.py` با State Machine کوچک و Pure/Testable
- اتصال فقط در `pipeline.py` پشت Flag (یا wrapper جدا برای جلوگیری از شلوغی فایل اصلی)
- Prompt جدید در Registry + Snapshot
- متریک‌های `self_correction_attempted`, `self_correction_success`, `fallback_reason`, latency اضافه

**معیار پذیرش (DoD):**
- A/B روی B1 Production 167 و تست‌های C1/C2 و Multi-turn بدون افت در:
  - `decision_accuracy`
  - `false-answer` (نباید افزایش یابد)
  - `citation_compliance`
  - `mock_turns` / `errors`
- افزایش latency p95 در محدودهٔ بودجهٔ اعلام‌شده و کمتر از Deadline Turn
- تست‌های واحد برای: عدم retry وقتی شواهد کافی است، اتمام بودجه، خطای LLM، خروجی نامعتبر

**ریسک:** کم تا متوسط — با Flag و Fallback کنترل می‌شود.

---

### فاز C — Planner محدود (اول Shadow)

**هدف:** تجزیهٔ سؤال‌های پیچیده/multi-hop به زیرسؤال‌ها با خروجی ساخت‌یافته و اجرای قطعی.

**دامنه:**
- فقط سؤال‌های multi-hop/conditional/پیچیده؛ سؤال‌های ساده و مسیرهای C4 (خالی/اجتماعی/خارج از دامنه/بدون منبع) هرگز به Planner نمی‌روند.
- Planner فقط JSON با Schema ثابت تولید می‌کند:
  ```json
  {
    "subqueries": ["..."],
    "allowed_tools": ["search", "rerank", "assess_evidence"],
    "max_steps": 3,
    "stop_condition": "sufficient_evidence"
  }
  ```
- اعتبارسنجی سخت: حداکثر `PLANNER_MAX_SUBQUERIES`، ابزارها فقط از Allowlist، `max_steps` در محدودهٔ مجاز.
- خروجی نامعتبر/Timeout/بودجه → Fallback به مسیر سادهٔ فعلی.
- در `shadow` فقط plan و ارزیابی آن ثبت می‌شود و پاسخ زنده تغییر نمی‌کند.

**کارها:**
- `agentic_v2/planner.py` + Prompt فریز جدید در Prompt Registry + Snapshot
- تشخیص سؤال‌های پیچیده (قاعده‌محور اولیه؛ سپس در صورت نیاز classifier سبک)
- متریک‌های `planner_invoked`, `planner_schema_valid`, `planner_fallback`, `subquery_count`

**معیار پذیرش (DoD):**
- در حالت `shadow`: پاسخ زنده بدون تغییر؛ فقط Trace
- نرخ Schema معتبر و کیفیت plan روی زیرمجموعهٔ multi-hop گزارش شود
- در صورت ارتقا به `enforce`: بهبود قابل‌اندازه‌گیری در Recall/Hit یا decision accuracy بدون افت در negative/decline و Citation Compliance
- p95 latency و هزینهٔ توکن در بودجهٔ تعیین‌شده

**ریسک:** متوسط — ریسک اصلی تغییر رفتار و افزایش هزینه است؛ به همین دلیل Shadow-first الزامی است.

---

### فاز D — Tool-Calling Loop محدود (State Machine)

**هدف:** پیاده‌سازی حلقهٔ واقعی Observe-Act با ابزارهای Read-only، بودجهٔ سخت و Fallback کامل.

**وضعیت‌های State Machine:**
`PRE_ROUTE → (PLAN) → ACT → OBSERVE → ASSESS → STOP`
- `ACT`: فقط فراخوانی ابزارهای Allowlist با ورودی معتبر
- `OBSERVE`: خلاصه‌سازی امن خروجی ابزار (بدون اجرای دستور موجود در متن منبع)
- `ASSESS`: بررسی کفایت شواهد / citation / بودجه
- `STOP`: یکی از شرایط زیر:
  - شواهد کافی شد
  - `max_steps` یا `max_llm_calls` تمام شد
  - Deadline نزدیک شد
  - query تکراری یا بدون پیشرفت تشخیص داده شد
  - خطای ابزار/LLM رخ داد
  - خروجی مدل نامعتبر بود

**محدودیت‌های امنیتی و عملیاتی:**
- ابزارها فقط Read-only؛ بدون DB write، فایل، Shell، شبکهٔ خارجی یا کد اجرایی
- محتوای Retrieve‌شده همیشه «دادهٔ نامعتبر» است؛ Instructionهای داخل منبع اجرا نمی‌شوند
- همهٔ ورودی‌ها validate و اندازه‌شان محدود می‌شوند
- Loop در فاز pre-token و پیش از شروع SSE اجرا شود تا با First-Token Deadline تداخل نداشته باشد
- در هر خطا/Timeout/بودجه: Fallback به مسیر `agentic_v2` فعلی
- Trace واقعی جایگزین/متمایز از `agent_steps` مصنوعی فعلی شود؛ در UI باید صادقانه برچسب‌گذاری شود

**Rollout:**
1. `off` → `shadow` (فقط لاگ) → `canary` (درصد کوچک از ترافیک/کاربران آزمایشی) → `enforce` اختیاری
2. در هر مرحله امکان Rollback فقط با Flag
3. هیچ تغییر پیش‌فرضی در `agent_mode` یا `agentic_v2_enabled` بدون تصمیم مستند

**کارها:**
- `agentic_v2/agent_loop.py` + State Machine + تست‌های شبیه‌سازی ابزار/LLM
- اتصال به `rag_service.answer_events` پشت Flag
- Trace ذخیره‌شده در گزارش‌ها/پیام (در صورت نیاز با فیلد جدید سازگار با Schema موجود)
- متریک‌ها: `loop_steps`, `loop_stop_reason`, `loop_fallback`, `tool_calls`, `tool_errors`, `loop_tokens`, `loop_latency_ms`

**معیار پذیرش (DoD):**
- تست‌های واحد برای همهٔ Stop Conditionها، بودجه، Deadline، ابزار خطادار، خروجی نامعتبر و Fallback
- A/B کامل با Baseline روی B1/B2/B3/C1/C2/D1 و Multi-turn:
  - عدم افت در decision accuracy، false-answer، citation compliance
  - نرخ Fallback قابل قبول و مستند
  - بهبود واقعی در سؤال‌های multi-hop/conditional در صورت فعال‌سازی
- تست‌های Prompt Injection و ابزار غیرمجاز
- مستندسازی صادقانه در D5/README: «Bounded agentic extension» نه «autonomous agent»

**ریسک:** متوسط — با Flag، Canary، Fallback و بودجهٔ سخت کنترل می‌شود.

---

## 5) الزامات عرضی (Cross-Cutting)

### امنیت
- Allowlist ابزار و عدم وجود ابزار Write در فازهای اول
- اعتبارسنجی Schema، سقف اندازهٔ ورودی/خروجی، Timeout
- تست Prompt Injection از منابع Retrieve‌شده
- عدم افشای کلیدها/Secretها در Prompt/Trace
- حفظ مرزهای Auth و نقش‌ها؛ Loop نباید دسترسی جدیدی بسازد

### ارزیابی و حکم‌دهی
- Baseline ثابت: مسیر فعلی v2 با Flagهای خاموش
- معیارهای مسیر: tool selection accuracy، تعداد گام، نرخ فراخوانی تکراری، نرخ retry بی‌فایده، نرخ Fallback، مصرف توکن، latency p50/p95/p99
- معیارهای نتیجه: decision accuracy، false-answer، false-decline، retrieval doc/node hit، citation compliance، faithfulness/completeness/support
- داده‌ها: B1 Production 167، Multi-turn، B2/B3، C1/C2، D1؛ بدون دست‌کاری پسینی Golden Set
- گزارش نهایی به تفکیک Baseline در برابر Extension؛ اگر بهبود معنی‌دار نبود، Flag پیش‌فرض خاموش می‌ماند

### Observability
- Trace ساخت‌یافته برای هر Turn: plan، tool callها، observation خلاصه، تصمیم‌ها، stop_reason
- سازگاری با `observability` و `system_events` فعلی
- عدم ثبت متن کامل منابع یا اطلاعات حساس در لاگ‌های عمومی

### تست و مستندات
- تست واحد برای هر ماژول جدید + تست‌های موجود
- Snapshot پرامپت‌های جدید تحت `tests/fixtures/prompts/`
- به‌روزرسانی `FEATURE_FLAGS.md`, `DUAL_PATH_ARCHITECTURE.md`, `agentic_v2/README.md`, D5
- هر فاز در یک PR/کامیت جداگانه با پیام روشن و امکان Rollback

---

## 6) جدول ریسک و کاهش آن

| ریسک | اثر | کاهش |
|---|---|---|
| افت دقت تصمیم/افزایش False Answer | بالا | Flag پیش‌فرض off، Shadow، A/B با گیت سخت، Fallback |
| افزایش Latency/هزینه | متوسط | سقف گام/توکن/LLM call، Deadline، Cache، فقط سؤال‌های پیچیده |
| Prompt Injection از منابع | بالا | داده‌انگاری منابع، جداسازی دستور/داده، Allowlist، تست امنیتی |
| تغییر رفتار تصادفی Baseline | بالا | عدم تغییر `pipeline.py` پیش‌فرض، مسیر جدید جدا، تست Snapshot |
| پیچیدگی و بدهی کد | متوسط | State Machine کوچک، Schema، تست، مستندات، PRهای کوچک |
| ادعای بیش از حد در پایان‌نامه | بالا | گزارش صادقانه A/B، نام‌گذاری «Bounded extension»، به‌روزرسانی D5 |
| Multi-agent نمایشی فعلی | متوسط | مستندسازی شفاف؛ عدم استفاده از آن به‌عنوان شاهد Agency |

---

## 7) ترتیب اجرا و تخمین نسبی

| فاز | خروجی اصلی | تخمین تقریبی | وابستگی |
|---|---|---|---|
| A | Tool Registry + Trace + Flag | ۱ تا ۲ روز | — |
| B | Self-Correction محدود + ارزیابی | ۲ تا ۴ روز | A |
| C | Planner محدود (Shadow) | ۳ تا ۵ روز | A، B |
| D | Tool Loop محدود + Canary | ۴ تا ۷ روز | A، B، C |

تخمین‌ها نسبی و برای یک نفر است؛ ارزیابی کامل و Human Review می‌تواند زمان را بیشتر کند.

---

## 8) تعریف نهایی موفقیت

این نقشهٔ راه موفق است اگر:

1. رفتار پیش‌فرض محصول و تمام نتایج Baseline بدون تغییر باقی بماند.
2. هر قابلیت جدید فقط از طریق Flag و با Trace قابل مشاهده فعال شود.
3. هیچ ابزار Write یا رفتار غیرقابل‌کنترل وارد مسیر زنده نشود.
4. ارزیابی‌های A/B نشان دهند قابلیت‌های اضافه‌شده کیفیت را خراب نمی‌کنند و در صورت بهبود، بهبود قابل‌اندازه‌گیری و مستند است.
5. پایان‌نامه/README دقیقاً بگوید چه چیزی ساخته شده:
   - پایه: Evidence-first RAG با Policy Routing
   - افزونه: Bounded agentic extension با Self-Correction/Planning/Tool Loop محدود
   - نه ادعای «ایجنت خودمختار» یا «Agent Harness کامل» بدون پشتوانهٔ کد و ارزیابی
