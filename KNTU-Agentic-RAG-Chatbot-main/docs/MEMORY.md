# حافظهٔ دانشجو (Student Memory)

سند مرجع اینکه چه چیزی در حافظه ذخیره می‌شود، چگونه خودکار استخراج می‌شود، با چه
اولویتی بازنویسی می‌شود، و کجای پرامپت تزریق می‌گردد.

آخرین به‌روزرسانی: ۱۴۰۵/۰۸/۰۵ (2026-10-27)

---

## ۱. دو لایهٔ حافظه

| لایه | محل ذخیره | دامنه | چه‌کسی می‌نویسد |
|---|---|---|---|
| کوتاه‌مدت (تاریخچه) | جدول `chat_messages` | یک گفتگو | هر پیام کاربر/دستیار |
| بلندمدت (فکت‌ها) | جدول `student_facts` | سراسری برای هر کاربر | پروفایل (دستی)، مدیر، و **استخراج خودکار** |

موتور v2 در هر نوبت ۶ پیام آخر همان گفتگو را به‌عنوان تاریخچه می‌خواند
(`agentic_v2/pipeline.py::_load_history`) — این همان حافظهٔ کوتاه‌مدت است و
ربطی به فکت‌های بلندمدت ندارد.

## ۲. ساختار `student_facts`

| ستون | معنا |
|---|---|
| `username` | کاربر مالک فکت |
| `key` | کلید فکت (فهرست مجاز در ادامه) |
| `value` | مقدار متنی |
| `source` | `admin` \| `declared` \| `inferred` |
| `expires_term` | ترم انقضا (رزرو شده؛ فعلاً استفاده نمی‌شود) |
| `updated_at` | زمان آخرین تغییر |

### کلیدهای مجاز

`term`, `entry_year`, `status`, `units_passed`, `major`

هر کلید دیگری (حتی اگر در متن پیدا شود) ذخیره **نمی‌شود**.

## ۳. اولویت منابع (Precedence)

```
admin  >  declared  >  inferred
```

- `admin` (کارشناس آموزش) توسط هیچ‌کس بازنویسی یا حذف نمی‌شود.
- `declared` (ورود دستی خود دانشجو در پروفایل) توسط استخراج خودکار بازنویسی **نمی‌شود**.
- `inferred` (استخراج خودکار) فقط کلید خالی را پر می‌کند یا مقدار قبلیِ
  `inferred` خودش را به‌روز می‌کند.

## ۴. ثبت دستی (Profile)

| متد | مسیر | توضیح |
|---|---|---|
| `GET` | `/api/auth/facts` | فهرست فکت‌های کاربر |
| `POST` | `/api/auth/facts` | افزودن/به‌روزرسانی (`source` پیش‌فرض `declared`) |
| `DELETE` | `/api/auth/facts/{id}` | حذف (فکت `admin` حذف نمی‌شود) |
| `DELETE` | `/api/auth/facts` | پاک‌کردن همهٔ فکت‌های غیر‑admin |

نمونه:

```powershell
$H = @{'X-Demo-User'='student'}
Invoke-RestMethod http://127.0.0.1:8000/api/auth/facts -Headers $H
$b = [Text.Encoding]::UTF8.GetBytes('{"key":"term","value":"ترم ۵","source":"declared"}')
Invoke-RestMethod http://127.0.0.1:8000/api/auth/facts -Method Post `
  -ContentType 'application/json; charset=utf-8' -Headers $H -Body $b
```

## ۵. استخراج خودکار (Auto-capture)

بعد از ذخیرهٔ پیام کاربر، در **هر دو** اندپوینت چت اجرا می‌شود:

- `POST /api/chat/stream` → `_capture_inferred_memory` قبل از شروع پاسخ
- `POST /api/chat/query` → همان تابع

### قاعده‌ها

1. **دروازهٔ اول‌شخص** — فقط پیامی که نشانهٔ خودگویی دارد بررسی می‌شود:
   `من …`, `هستم`, `دارم`, `شدم`, `گذراندم`, `ورودی`, `رشته‌ام`, `دانشجوی`.
   بنابراین «ترم ۵ چند واحد دارد؟» هیچ فکتی نمی‌سازد.
2. **دروازهٔ پرسش** — پیامی که با `؟` تمام شود و فعل اول‌شخص نداشته باشد نادیده
   گرفته می‌شود.
3. **فهرست مجاز** — فقط پنج کلید بخش ۲.
4. **پاک‌سازی مقدار** — برای `major`، عبارت‌های اضافی حذف می‌شود:
   «رشته من مهندسی برق است» → `مهندسی برق`.
5. **بی‌اثری در تکرار** — همان مقدار دوباره نوشته نمی‌شود.
6. **ایمنی** — هر خطا فقط لاگ می‌شود؛ نوبت چت هرگز به‌خاطر حافظه نمی‌شکند.

### نمونه‌های واقعی

| پیام کاربر | نتیجه |
|---|---|
| «سلام، من ترم ۶ هستم و ۴۰ واحد پاس کردم و دانشجوی رشته مهندسی برق هستم» | `term` (اگر declared نباشد)، `units_passed=40`، `major=مهندسی برق` با `source=inferred` |
| «شرایط ثبت‌نام در ترم ۵ چیست؟» | هیچ |
| «من ترم ۵ هستم» در حالی که `term` قبلاً declared است | هیچ تغییری (اولویت declared) |

پیاده‌سازی: `services/fact_extractor.py::extract_facts_for_memory` و
`services/memory_service.py::save_inferred_facts`.

## ۶. تزریق در پرامپت

فکت‌ها در هر نوبت از DB خوانده و به **همهٔ مسیرهای پاسخ** داده می‌شوند:

```
routers/chat.py  (DB → {key: value})
   ├─ مسیر واقعی:  _generate_events → stream_generate → build_prompt
   │                → بلوک «[حافظه دانشجو]» + تمپلیت استنادی
   ├─ مسیر v2:     answer_events → _facts_as_prompt_list
   │                → policy_prompt.build_policy_messages(student_facts=…)
   └─ مسیر mock:   _mock_answer → بنر «بر اساس حافظه دانشجو: …»
```

بلوک تزریقی:

```
[حافظه دانشجو — اطلاعاتی که خود دانشجو ثبت کرده است]
- مقطع: کارشناسی ارشد
- term: ترم 5 هستم

این اطلاعات را برای شخصی‌سازی پاسخ ... در نظر بگیر، اما برای قوانین و مقررات
فقط به منابع شماره‌دار استناد کن و چیزی از خودت نساز.
```

نکته‌ها:

- اگر هیچ فکتی نباشد، تمپلیت پایه **بایت‌به‌بایت** دست‌نخورده می‌ماند (تا نتایج
  بنچمارک قابل مقایسه بمانند).
- فکت‌ها «شاهد» نیستند؛ مدل اجازه ندارد برای قوانین به آن‌ها استناد کند.
- `source` در پرامپت هم می‌آید (`declared` / `inferred`)، پس مدل می‌داند کدام
  اطلاعات اعلام‌شده و کدام استنباط‌شده است.

## ۷. تست و بررسی

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe tests\test_memory_injection.py     # ۷ تست
.\.venv\Scripts\python.exe tests\test_memory_autocapture.py   # ۷ تست
.\.venv\Scripts\python.exe tests\test_memory.py               # CRUD و API
```

بررسی دستی:

```powershell
$H = @{'X-Demo-User'='student'}
# ۱) یک خودگویی بفرست
Invoke-RestMethod http://127.0.0.1:8000/api/chat/query -Method Post `
  -ContentType 'application/json; charset=utf-8' -Headers $H `
  -Body ([Text.Encoding]::UTF8.GetBytes('{"question":"من ترم ۶ هستم و ۴۰ واحد پاس کردم"}'))
# ۲) فکت‌ها را ببین
Invoke-RestMethod http://127.0.0.1:8000/api/auth/facts -Headers $H
```

## ۸. محدودیت‌ها و کارهای بعدی

- استخراج فقط **regex فارسی** است؛ عبارت‌های غیراستاندارد ممکن است از دست بروند.
  (مسیر جایگزین: استخراج با LLM/Gemini و ثبت با `source="inferred"` + آستانهٔ اطمینان.)
- `expires_term` ذخیره می‌شود ولی هیچ‌جا منقضی نمی‌کند؛ فکت‌های مربوط به ترم باید
  دستی بازبینی شوند.
- مقدار `term` دو شکل دارد: `ترم 5` (استخراج) و `ترم 5 هستم` (ورود دستی). برای
  مقایسه/نمایش یکسان‌سازی نشده است.
- استخراج فقط از پیام **کاربر** انجام می‌شود، نه از پاسخ دستیار.
- فکت‌ها سراسری‌اند (به گفتگو یا ترم خاص گره نخورده‌اند).

## ۹. نقشهٔ فایل‌ها

| فایل | نقش |
|---|---|
| `services/fact_extractor.py` | regex استخراج + دروازهٔ خودگویی + فهرست مجاز |
| `services/memory_service.py` | CRUD فکت‌ها و `save_inferred_facts` (سیاست اولویت) |
| `routers/chat.py` | `_capture_inferred_memory` و خواندن فکت‌ها در هر نوبت |
| `services/generation_service.py` | `_format_memory` + تزریق در `build_prompt` |
| `agentic_v2/pipeline.py` | `_facts_as_prompt_list` + انتقال به policy prompt |
| `agentic_v2/policy_prompt.py` | جای‌گاه `{student_facts}` در تمپلیت |
| `tests/test_memory_injection.py` | تست مسیر تزریق |
| `tests/test_memory_autocapture.py` | تست استخراج و سیاست نوشتن |
