# Feature Flag Register (ثبت پرچم‌های ویژگی)

این سند مرجع واحد «کدام قابلیت از کجا کنترل می‌شود» برای این نسخه است و با
جدول ضمیمهٔ د-۳ پایان‌نامه هم‌خوان نگه داشته می‌شود.

قواعد کلی:

- پرچم‌های **env** هنگام import شدن `config.py` خوانده می‌شوند؛ تغییرشان نیازمند
  راه‌اندازی مجدد پردازش backend است.
- کلیدهای **پنل/`rag_settings.json`** برای هر نوبت از فایل خوانده می‌شوند و از
  صفحهٔ تنظیمات مدیریت (فقط مدیر ارشد برای C1) به‌صورت زنده تغییر می‌کنند.
- در مواردی که هم env و هم پنل وجود دارد، **env وقتی تنظیم شده باشد override
  عملیاتی اضطراری است** و بر پنل اولویت دارد.

## جدول پرچم‌های فعال

| پرچم | مقادیر | منبع و پیش‌فرض این نسخه | محل خواندن | اثر | بازگشت / نکته |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `agentic_v2_enabled` | `true` / `false` | `rag_settings.json` و صفحهٔ تنظیمات مدیریت؛ پیش‌فرض `true` | `services/rag_service.py::_agentic_v2_enabled` → `answer_events` | انتخاب مسیر v2 شواهد‌محور در برابر مسیر پایدار خطی (rollback path) برای هر نوبت | خاموش‌کردن از پنل؛ بدون راه‌اندازی مجدد |
| `AGENTIC_V2` | `1/true/on/yes` (روشن) یا هر مقدار غیرخالی دیگر (خاموش)؛ تنظیم‌نشده = بدون override | متغیر محیطی؛ پیش‌فرض تنظیم‌نشده (تصمیم با پنل) | `services/rag_service.py::_agentic_v2_enabled` | override اضطراری انتخاب مسیر؛ بر `agentic_v2_enabled` اولویت دارد | حذف/تنظیم متغیر + راه‌اندازی مجدد |
| `evidence_sufficiency_enabled` | `true` / `false` | `rag_settings.json` و پنل مدیریت (فقط مدیر ارشد)؛ پیش‌فرض `false` | `agentic_v2/pipeline.py::_evidence_sufficiency_enabled` | دروازهٔ C1 در مسیر v2 (زمانی که `STRUCTURED_POLICY_MODE` برابر `shadow` یا `enforce` است): ارزیاب `evidence.sufficiency` اجرا می‌شود و برای تصمیم `answer` با اطمینان کافی، `none→decline` و `partial→clarify`؛ `unknown` یا اطمینان کم بدون تغییر (fail-open) | خاموش‌کردن از پنل؛ بدون راه‌اندازی مجدد |
| `EVIDENCE_SUFFICIENCY_MIN_CONFIDENCE` | عدد اعشاری در `[0, 1]` | متغیر محیطی؛ پیش‌فرض `0.6` | `agentic_v2/pipeline.py` هنگام اعمال C1 | حداقل اطمینان لازم برای اعمال نتیجهٔ C1 | تغییر env + راه‌اندازی مجدد |
| `STRUCTURED_POLICY_MODE` | `off` / `shadow` / `enforce` | متغیر محیطی؛ پیش‌فرض `shadow` | `config.py` → `agentic_v2/pipeline.py` | `off`: بدون کار سیاست ساخت‌یافته؛ `shadow`: استخراج و ثبت تصمیم/اطمینان/نسخه بدون تغییر پاسخ (به‌جز C1 در صورت روشن‌بودن)؛ `enforce`: پرامپت JSON-only (`policy.structured`) + یک تلاش ترمیم + اعمال قطعی قوانین تصمیم و استناد | تغییر env + راه‌اندازی مجدد |
| `DETERMINISTIC_ROUTER_MODE` | `off` / `shadow` / `enforce` | متغیر محیطی؛ پیش‌فرض `enforce` | `agentic_v2/pipeline.py` و `services/rag_service.py` | مسیریاب قطعی C4: در `enforce` پیام‌های خالی/اجتماعی/خارج از حوزه/بدون منبع بدون فراخوانی LLM پاسخ داده می‌شوند؛ `shadow` فقط ثبت می‌کند | تغییر env + راه‌اندازی مجدد |
| `CITATION_VERIFIER_MODE` | `off` / `log` | متغیر محیطی؛ پیش‌فرض `off` | `agentic_v2/pipeline.py` و `services/rag_service.py` | در `log` راستی‌آزمای C2 (`citation.verify`) بعد از تولید اجرا و فقط ثبت می‌شود؛ پاسخ و استنادها هرگز تغییر نمی‌کنند (مسیر پایدار و v2) | تغییر env + راه‌اندازی مجدد |
| `DUAL_RETRIEVAL_ENGINE_RERANK` | `0`/`1` (بولین env) | متغیر محیطی؛ پیش‌فرض `0` | `config.py` → `agentic_v2/pipeline.py` (`collect_evidence`) | در حالت پیش‌فرض، دو شاخهٔ بازیابی ریرنک موتور را رد می‌کنند و مشتری یک `/rerank` دسته‌ای می‌فرستد؛ مقدار `1` ریرنک داخلی موتور را روی هر شاخه برمی‌گرداند (D1) | تغییر env + راه‌اندازی مجدد |
| `NODE_AWARE_RETRIEVAL` | `0`/`1` (بولین env) | متغیر محیطی؛ پیش‌فرض `0` (رفتار فاز ۱ دقیقاً حفظ می‌شود) | `config.py` → `agentic_v2/pipeline.py` (`collect_evidence` / `_node_aware_single_evidence`) | فاز ۲: استخر عمیق‌تر hybrid (`NODE_AWARE_POOL_K`) سپس `/rerank` با زمینهٔ مسیر سلسله‌مراتبی و تقویت جزئی قصد گره/موجودیت؛ در نوبت‌های بدون تاریخچه و دارای تاریخچه | تغییر env به `0` + راه‌اندازی مجدد |
| `NODE_AWARE_POOL_K` | عدد صحیح مثبت | متغیر محیطی؛ پیش‌فرض `32` | `agentic_v2/pipeline.py` | عمق استخر کاندیدهای hybrid که پیش از `/rerank` از موتور گرفته می‌شود | تغییر env + راه‌اندازی مجدد |
| `NODE_AWARE_PATH_CONTEXT` | `0`/`1` | متغیر محیطی؛ پیش‌فرض `1` | `config.py` → `services/node_rerank.py::build_passage` | افزودن مسیر فشردهٔ گره به ابتدای متن ارسالی به `/rerank` (مسیر: ...) | `0` = فقط متن قطعه (رفتار قدیمی) |
| `NODE_AWARE_BOOST_ALPHA` | عدد اعشاری ≥ ۰ | متغیر محیطی؛ پیش‌فرض `0.05` | `services/node_rerank.py::rank_sources` | وزن تقویت مبتنی بر تطابق صریح ماده/تبصره/بند/«درس X» با مسیر/متن کاندید | `0` = بدون تقویت |
| `NODE_AWARE_DEDUP` | `none` / `text` / `path` / `both` | متغیر محیطی؛ پیش‌فرض `path` | `services/node_rerank.py::rank_sources` | حذف مسیرهای تکراری دقیق هنگام پرکردن سهمیهٔ نهایی تا شواهد تکراری جای منابع متمایز را نگیرند | تغییر env + راه‌اندازی مجدد |

## پرچم‌های حذف‌شده

| پرچم | وضعیت | جایگزین |
| :--- | :--- | :--- |
| `EVIDENCE_SUFFICIENCY_MODE` | حذف شد؛ در هیچ مسیر اجرایی خوانده نمی‌شد (کد مرده) | کلید `evidence_sufficiency_enabled` در پنل/`rag_settings.json` |

یادداشت: گزارش‌های ارزیابی تاریخی (مثلاً گزارش‌های `testing/reports/...` پیش از
این تغییر) که به `EVIDENCE_SUFFICIENCY_MODE=off` اشاره می‌کنند، توصیف وضعیت
نسخهٔ خودشان‌اند و بازنویسی نمی‌شوند؛ از این نسخه به بعد مرجع، جدول بالاست.
