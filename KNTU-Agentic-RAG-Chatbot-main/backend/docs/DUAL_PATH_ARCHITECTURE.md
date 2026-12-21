# معماری دو مسیر پاسخ (Dual-Path Architecture)

این سند مرجع تصمیم‌های معماری دربارهٔ دو مسیر تولید پاسخ در backend است:
مسیر **پایدار** (`services/generation_service.py`) و مسیر **agentic v2**
(`agentic_v2/pipeline.py` + `agentic_v2/policy_prompt.py`).

## ۱) نقش مکمل دو مسیر

| مسیر | نقش | جایگاه |
| :--- | :--- | :--- |
| پایدار (`citation.live`) | خط پایه/کنترل علمی، parity با benchmark و MVP، مسیر rollback | **منجمد (maintenance-only)**؛ فقط اصلاح باگ حیاتی/امنیتی. قابلیت جدید ابتدا در v2. |
| v2 (`policy.live` + `policy.structured`) | مسیر اصلی محصول و نوآوری پایان‌نامه: سیاست شواهد‌محور، بازیابی دوگانه/فشرده‌سازی/fusion، C1/C3، structured enforcement | توسعهٔ فعال؛ فیچرهای جدید اینجا اضافه می‌شوند. |

سرویس‌های مشترک که هر دو مسیر از آن‌ها استفاده می‌کنند: `prompts/registry.py`،
`services/llm_client.py`، `services/prompt_safety.py`، `services/source_format.py`،
`services/source_metadata.py`، `services/token_budget.py`، `agentic_v2/citations.py`،
`services/query_router.py` (C4)، `agentic_v2/citation_verifier.py` (C2) و
`services/forms_service.py`.

## ۲) جدول مالکیت اجزا

| جزء | مالکیت / تصمیم | توضیح |
| :--- | :--- | :--- |
| ترابری LLM (هدر، payload، timeout، retry، stream) | **مشترک** — `services/llm_client.py` | هر چهار مصرف‌کننده (تولید پایدار، pipeline v2، C1، C2) از یک کلاینت استفاده می‌کنند |
| متن قالب پرامپت | **جدا و عمدی** — `citation.live` برای پایدار، `policy.live`/`policy.structured` برای v2 | هر دو در registry نسخه‌دار و با snapshot بایت‌به‌بایت قفل شده‌اند |
| مونتاژ پیام | **جدا و عمدی** | پایدار: تک‌پیام user (سازگاری benchmark)؛ v2: system/user split (بهبود پیروی قواعد روی مدل 4B) |
| تشخیص قصد جدول (`TABLE_INTENT_RE`، `wants_table`) و `TABLE_DIRECTIVE` | **مشترک** — `prompts/registry.py` | aliasهای `_TABLE_INTENT_RE`/`_wants_table` در دو ماژول برای سازگاری حفظ شده‌اند |
| داده‌های ارائهٔ منبع (هویت آیین‌نامه، سال/تاریخ، وضعیت/اعتبار، فرم، هشدار) | **مشترک** — `services/source_format.py` | قالب چاپی نهایی در هر مسیر جداست (زیرا خروجی عمداً متفاوت است) |
| چیدمان رندر منبع | **جدا و عمدی** | پایدار: `[منبع: path]` + ارقام فارسی + `[i]`؛ v2: `SOURCE ID [i]` + ارقام خام + «متن منبع» |
| حافظهٔ دانشجو | هستهٔ امنیتی **مشترک** (`prompt_safety.render_student_facts`)؛ wrapper/جایگاه **جدا** | پایدار: dict و prefix بیرون قالب؛ v2: لیست fact داخل placeholder قالب system |
| پس‌پردازش و renumber استنادها | **مشترک** — `agentic_v2/citations.py` | خروجی نهایی را تغییر نمی‌دهد |
| C1 (کفایت شواهد)، C3، structured enforcement، retrieval دوگانه/fusion/condense | **فقط v2** | تمایز پژوهشی مسیر اصلی |
| C4 router و C2 verifier | **مشترک** (سرویس‌های مستقل که هر دو مسیر صدا می‌زنند) | — |

## ۳) سیاست ترابری مشترک (`services/llm_client.py`)

همهٔ فراخوانی‌ها هدر `ngrok-skip-browser-warning: true` (و در صورت وجود کلید،
`Authorization: Bearer ...`) و `Content-Type: application/json` می‌گیرند. تفاوت
سیاست‌ها با پارامتر هر فراخوانی حفظ شده است:

| مصرف‌کننده | timeout | retry ترابری | توضیح |
| :--- | :--- | :--- | :--- |
| `generation_service` (پایدار) | `config.LMSTUDIO_TIMEOUT` (پیش‌فرض ۱۲۰s) | ۰ | fallback stream→non-stream در `rag_service` حفظ شده |
| `agentic_v2/pipeline.py` (v2) | `config.LMSTUDIO_TIMEOUT` (پیش‌فرض ۱۲۰s) | ۰ (retry ترمیم JSON سیاست جای خودش است) | fallback stream→non-stream حفظ شده |
| `agentic_v2/evidence.py` (C1) | ۶۰s (پارامتر `assess`) | ۱ بار فقط روی HTTP غیر ۲۰۰ با تأخیر ۱s | fail-open به `unknown` |
| `agentic_v2/citation_verifier.py` (C2) | ۶۰s (پیش‌فرض `LlmVerifier`) | ۱ بار فقط روی HTTP غیر ۲۰۰ با تأخیر ۱s | fail-open به `unknown` |

خطای واحد `LLMUnavailable` است؛ نام‌های قبلی (`GenerationUnavailable` در
`generation_service` و `pipeline`) به‌عنوان alias حفظ شده‌اند تا قرارداد
فراخوان‌ها و تست‌ها نشکند.

## ۴) راهبرد توسعه

1. قابلیت جدید ابتدا در v2 پیاده‌سازی می‌شود؛ افزودن به مسیر پایدار فقط در حد
   حفظ parity لازم برای rollback/benchmark یا اصلاح امنیتی/باگ حیاتی است.
2. هر تغییری که خروجی پرامپت را عوض کند باید نسخهٔ prompt را ارتقا دهد و
   snapshotها و ارزیابی‌های وابسته را به‌روزرسانی کند.
3. منطق مشترکی که خروجی را تغییر نمی‌دهد (ترابری، تشخیص جدول، آماده‌سازی دادهٔ
   منبع، parse/render استناد) باید در ماژول مشترک بماند، نه کپی شود.
4. ادغام کامل دو قالب (یکی‌کردن `citation.live` و `policy.live`) فقط بعد از
   دفاع و با بازتولید snapshotها و اجرای مجدد ارزیابی‌ها انجام می‌شود.
