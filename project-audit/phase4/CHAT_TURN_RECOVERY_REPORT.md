# Follow-up فاز ۴ — Recovery برای ChatTurnهای ناتمام

**تاریخ:** ۲۶ نوامبر ۲۰۲۶  
**وضعیت:** اجرا شد؛ **بدون migration**، بدون تغییر pool/WAL/busy_timeout/worker، بدون commit.

---

## ۱) مشکل

در تست restart فاز ۴، سرور وسط `/stream` کشته شد و turn در وضعیت `streaming` ماند. پس از restart:

- `streaming_turns=1` تا ابد باقی می‌ماند؛
- UI می‌توانست «در حال تولید» را برای همیشه نشان دهد؛
- assistant خالی (اگر meta نوشته شده بود) در DB می‌ماند.

---

## ۲) تغییر

| فایل | تابع / خط | تغییر |
| :--- | :--- | :--- |
| `services/chat_turn_service.py` | `recover_interrupted_turns` ۳۸۳ | turnهای `pending`/`streaming` را در startup به `failed` با `error_code='interrupted'` تبدیل می‌کند؛ assistantهای خالی همان turnها را حذف و متن جزئی را حفظ می‌کند |
| `main.py` | lifespan ۶۹–۷۶ | فراخوانی recovery بعد از recovery فاز ۲، داخل `try/except` تا boot هرگز نشکند |

### قرارداد

- در deployment فعلی **تک‌worker**، هر turn در وضعیت `pending`/`streaming` در زمان startup متعلق به process مرده است؛ بنابراین همه بازیابی می‌شوند.
- `lease_seconds` اختیاری برای آینده: اگر چند worker فعال شد، باید heartbeat/lease یا مالکیت توزیع‌شده جایگزین شود. در `main` فعلی بدون lease (همه) صدا زده می‌شود.
- حالت‌های `complete`, `partial`, `cancelled`, `unknown` دست‌نخورده می‌مانند.
- عملیات idempotent است؛ اجرای دوباره ۰ تغییر می‌دهد.
- هیچ ستون/جدول/تنظیم جدیدی اضافه نشد.

---

## ۳) شواهد

### تست مستقیم — `recovery_verify.py` (sandbox)

| بررسی | نتیجه |
| :--- | :--- |
| turn `pending` → `failed/interrupted` | ✅ |
| turn `streaming` → `failed/interrupted` | ✅ |
| turn `complete` دست‌نخورده | ✅ |
| assistant خالی حذف شد | ✅ |
| متن جزئی حفظ شد | ✅ |
| اجرای دوم idempotent (۰) | ✅ |

### تست واقعی restart — `phase4/load_test.py`

منبع: `results/phase4-20261126T184813Z.json`

| مورد | نتیجه |
| :--- | :--- |
| قبل از kill | turn=`streaming` |
| بعد از restart | turn=`failed`، `error_code=interrupted` |
| `streaming_turns` بعد از restart | **۰** |
| auto recovery | ✅ |
| retry بعدی | ۲۰۰؛ `attempt_no=2`، `complete` |

### Regression

- هر ۷ فایل تست موجود: ✅
- `phase3_verify.py`: ✅
- `cancel_abort_test.py`: ✅ (لغو عادی هنوز `cancelled` است، نه interrupted)

---

## ۴) داده و Git

- DB زنده: ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱۱۰ turn — بدون تغییر؛ `integrity=ok`.
- recovery روی DB زنده اجرا نشد چون هیچ turn ناتمامی ندارد (همه complete/unknown).
- فایل‌های تغییرکرده: `services/chat_turn_service.py`، `main.py`.
- **هیچ commit ای انجام نشد.**

---

## ۵) نتیجه

شکاف restart فاز ۴ بسته شد: پس از crash، turnهای ناتمام در startup `failed/interrupted` می‌شوند، حباب خالی حذف می‌شود و retry همان سؤال با `retry_of_turn_id` کار می‌کند.

**تنها فاز رسمی باقی‌مانده:** فاز ۵ (اختیاری: چند worker/Postgres). دادهٔ فاز ۴ ضرورت فوری آن را نشان نداد.
