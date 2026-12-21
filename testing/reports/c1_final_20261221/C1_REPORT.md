# C1 — کنترل کفایت شواهد (Evidence Sufficiency)

**تاریخ:** ۲۰۲۶-۱۲-۲۱  
**وضعیت:** پیاده‌سازی و سوییچ سوپروایزر کامل؛ کالیبراسیون اولیه انجام شد؛ **پیش‌فرض خاموش** و برای فعال‌سازی عمومی نیاز به کالیبراسیون تکمیلی دارد.

---

## ۱. هدف

C1 یک طبقه‌بند سبک و مبتنی بر LLM است که **پس از بازیابی و پیش از تصمیم نهایی** بررسی می‌کند آیا شواهد بازیابی‌شده برای پاسخ به سؤال کافی هستند یا نه. خروجی آن یکی از سه سطح است:

- `sufficient`: شواهد کافی است → پاسخ داده شود.
- `partial`: بخشی از پاسخ موجود است → شفاف‌سازی (clarify) یا پاسخ محدود.
- `none`: پاسخ در شواهد نیست → امتناع (decline).

هدف C1 کاهش false-answer در سؤالات منفی است، بدون آنکه نرخ پاسخ‌دهی به سؤالات مثبت بیش از حد آسیب ببیند.

---

## ۲. پیاده‌سازی

### بک‌اند

- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/evidence.py`
  - `assess(question, sources)` با LM Studio/OpenAI-compatible endpoint
  - خروجی `level`، `confidence`، `reason`
  - `apply_sufficiency(decision, assessment, min_confidence)`:
    - `none` → `decline`
    - `partial` → `clarify`
    - فقط روی تصمیم‌های `answer` اعمال می‌شود
- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/pipeline.py`
  - تابع `_evidence_sufficiency_enabled(settings)`
  - اعمال در مسیر `structured_mode=enforce`
  - اعمال post-generation در مسیر `structured_mode=shadow` (پاسخ در `final` جایگزین می‌شود)
- `KNTU-Agentic-RAG-Chatbot-main/backend/config.py`
  - `DEFAULT_RAG_SETTINGS["evidence_sufficiency_enabled"] = False`
- `KNTU-Agentic-RAG-Chatbot-main/backend/schemas.py`
  - فیلد `evidence_sufficiency_enabled: bool = False` در `RagSettings`
- `KNTU-Agentic-RAG-Chatbot-main/backend/services/rag_service.py`
  - انتقال `settings` به pipeline
- `KNTU-Agentic-RAG-Chatbot-main/backend/tests/test_evidence_toggle.py`
  - پیش‌فرض خاموش، خواندن از settings، roundtrip ذخیره‌سازی، محدودیت سوپروایزر

### فرانت‌اند

- `KNTU-Agentic-RAG-Chatbot-main/frontend/src/pages/admin/SettingsPage.jsx`
  - سوییچ در بخش «تولید» با عنوان «کنترل کفایت شواهد (C1)»
  - توضیح صریح: روشن = رد/شفاف‌سازی در صورت ناکافی بودن شواهد؛ خاموش = رفتار فعلی
  - فقط مدیر کل سامانه (`supervisor`) به آن دسترسی دارد؛ API تنظیمات نیز با `_require_super_admin` محافظت می‌شود.

### وضعیت پیش‌فرض

- `evidence_sufficiency_enabled = False`
- در زمان مستندسازی، سوییچ در بک‌اند خاموش است.
- C1 هیچ اثر رفتاری روی محصول ندارد تا زمانی که سوپروایزر آن را روشن کند.

---

## ۳. اندازه‌گیری و کالیبراسیون

### داده و روش

- ورودی: اجرای ۱۰۴ سؤالی `testing/reports/b2_b3_20261214/`
- ۸۹ آیتم دارای منبع وارد ارزیابی C1 شدند (۷ mock و موارد بدون منبع کنار گذاشته شدند).
- ۷۹ مثبت، ۱۰ منفی.
- برچسب دودویی «پاسخ‌دادن/ندادن» از `expected_decision` گرفته شده است؛ این یک برچسب proxy است، نه برچسب انسانی «کفایت شواهد».
- اسکریپت: `testing/c1_calibration.py`
- خروجی: `testing/reports/c1_calibration_20261221/`

### نتیجهٔ پایه

| سنجه | مقدار |
|---|---:|
| `sufficient` | ۴۲ |
| `partial` | ۳۲ |
| `none` | ۱۵ |
| false-answer | ۰/۱۰ = **۰٪** |
| false-decline | ۸/۷۹ = **۱۰٫۱٪** |
| partial روی مثبت‌ها | ۲۹/۷۹ = **۳۶٫۷٪** |
| ECE دودویی | **۰٫۳۲۲** |
| Brier دودویی | **۰٫۲۷۶** |

### جاروب آستانهٔ `EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE`

| آستانه | دقت تصمیم | false-answer | false-decline | clarify روی مثبت‌ها |
| ---: | ---: | ---: | ---: | ---: |
| ۰٫۵ | ۰٫۵۵۱ | ۰٪ | ۱۰٫۱٪ | ۳۶٫۷٪ |
| ۰٫۶ | ۰٫۵۷۳ | ۰٪ | ۱۰٫۱٪ | ۳۴٫۲٪ |
| ۰٫۷ | ۰٫۶۰۷ | ۰٪ | ۱۰٫۱٪ | ۳۰٫۴٪ |
| ۰٫۸ | ۰٫۶۶۳ | ۳۰٪ | ۱۰٫۱٪ | ۲۴٫۱٪ |
| ۰٫۹ | ۰٫۸۵۴ | ۳۰٪ | ۱۰٫۱٪ | ۱٫۳٪ |
| ۱٫۰ | ۰٫۸۷۶ | ۳۰٪ | ۸٫۹٪ | ۰٪ |

### تفسیر

- C1 فعلاً **کالیبره نیست**: ECE دودویی ۰٫۳۲۲ است و مدل روی `partial` و `sufficient` عمدتاً confidence بالای ۰٫۸ می‌دهد، در حالی که `partial` روی ۳۶٫۷٪ مثبت‌ها رخ می‌دهد.
- در آستانه‌های ۰٫۶ تا ۰٫۷، false-answer صفر می‌ماند، ولی حدود ۳۰ تا ۳۴ درصد سؤال‌های مثبت به clarify تبدیل می‌شوند.
- در آستانه‌های ۰٫۸ به بالا، ارزیابی‌های کم‌اعتماد نادیده گرفته می‌شوند و false-answer به ۳۰٪ می‌رسد.
- بنابراین «روشن‌کردن C1 با آستانهٔ دستی» راه‌حل نهایی نیست؛ باید confidence کالیبره شود و رفتار `partial` (مثلاً پاسخ محدود در برابر clarify) با معیار risk–coverage انتخاب شود.

---

## ۳-۱. به‌روزرسانی با اجرای معتبر ۱۶۷ سؤالی (۲۰۲۶-۱۲-۲۱)

منبع: `testing/reports/b2_b3_20261221_valid/`
۱۳۴ آیتم دارای منبع: ۱۲۵ مثبت، ۹ منفی.

| سنجه | مقدار |
|---|---:|
| sufficient / partial / none | ۷۷ / ۵۰ / ۷ |
| false-answer | ۰/۹ = **۰٪** |
| false-decline | ۳/۱۲۵ = **۲٫۴٪** |
| partial روی مثبت‌ها | ۵۰/۱۲۵ = **۴۰٪** |
| ECE دودویی | **۰٫۲۵۰** |
| Brier دودویی | **۰٫۱۹۷** |

جاروب آستانه در این اجرا:

| آستانه | false-answer | false-decline | clarify روی مثبت‌ها |
|---:|---:|---:|---:|
| ۰٫۵ | ۰٪ | ۲٫۴٪ | ۴۰٪ |
| ۰٫۶ | ۰٪ | ۲٫۴٪ | ۲۸٫۸٪ |
| ۰٫۷ | ۰٪ | ۲٫۴٪ | ۲۷٫۲٪ |
| ۰٫۸ | ۳۳٫۳٪ | ۲٫۴٪ | ۱۸٫۴٪ |
| ۰٫۹ | ۵۵٫۶٪ | ۲٫۴٪ | ۰٫۸٪ |
| ۱٫۰ | ۵۵٫۶٪ | ۱٫۶٪ | ۰٪ |

جمع‌بندی تغییر نکرد: C1 هنوز کالیبره نیست (ECE ≈ ۰٫۲۵) و بالاترین آستانه‌ای که false-answer را صفر نگه می‌دارد ۰٫۷ است، ولی هنوز ۲۷٪ مثبت‌ها به clarify تبدیل می‌شوند.

## ۴. توصیهٔ عملیاتی

1. **C1 در حالت پیش‌فرض خاموش بماند.**
2. برای فعال‌سازی آزمایشی:
   - ابتدا حالت `shadow` (ثبت بدون تغییر رفتار) روی مجموعهٔ ۱۶۷ سؤالی نهایی.
   - سپس `enforce` با آستانهٔ محافظه‌کارانه (حداقل ۰٫۷) و گزارش false-answer/false-decline/clarify.
3. کالیبراسیون نهایی باید با:
   - split توسعه/کالیبراسیون/آزمون،
   - برچسب انسانی یا داور مستقل،
   - و در صورت امکان isotonic/Platt و conformal
   انجام شود.
4. سوییچ فقط توسط `supervisor` و با ثبت در system events/audit قابل تغییر است.

---

## ۵. محدودیت‌ها

- n=۸۹ آیتم دارای منبع؛ بازه‌های اطمینان پهن.
- برچسب‌ها proxy هستند و برچسب انسانی «کفایت شواهد» نداریم.
- C1 در زمان اندازه‌گیری روی اجرای ۱۰۴ سؤالی بوده؛ اجرای ۱۶۷ سؤالی B2 در حال انجام است و باید بعد از اتمام روی آن تکرار شود.
- C1 یک فراخوانی LLM اضافه دارد؛ اثر latency آن باید در p95 سنجیده شود.
- `partial` فعلاً به clarify تبدیل می‌شود؛ رفتار جایگزین (پاسخ محدود) هنوز پیاده نشده است.
