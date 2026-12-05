# افزونهٔ سخت‌افزاری پایان‌نامه (شبیه‌سازی‌محور)

این پوشهٔ کار مستقل برای بخش سخت‌افزاری پروژهٔ KNTU Agentic RAG است. هدف،
**تغییر پروژهٔ نرم‌افزاری نیست**؛ یک مشارکت جدید در سطح کارشناسی
الکترونیک دیجیتال است که روی همان سامانه سوار می‌شود.

> **دامنهٔ فعلی:** این پوشه به‌عنوان کار مستقل نگهداری می‌شود و **فصل
> سخت‌افزاری در ساختار فعلی پایان‌نامه پیش‌بینی نشده است**؛ افزودن آن به
> پایان‌نامه یک تصمیم جداگانه است و فعلاً انجام نمی‌شود. دامنهٔ پیکره نیز
> همین **۲۲ سند** موجود در `final_database` است؛ سند دیگری در پروژه وجود ندارد.
>
> گزارش فنی آمادهٔ ارائه به استاد راهنما در
> `../Report/Hardware/Hardware_Report.md` (به‌همراه نسخه‌های `.docx` و `.pdf`)
> قرار دارد.

## مسیر انتخاب‌شده

- **C (اول):** خط لولهٔ متن فارسی روی تراشه — UTF-8 → نرمال‌سازی → توکن‌سازی → هش.
- **A (بعد، اگر زمان بود):** شتاب‌دهندهٔ بازیابی برداری دودویی — XNOR/Popcount + top-k.

هر دو در سطح **RTL و شبیه‌سازی** انجام می‌شوند؛ به برد FPGA نیازی نیست.
خروجی نهایی: RTL قابل سنتز، تست‌بنچ، گزارش سنتز/توان، و ارزیابی نرم‌افزاری.

## وضعیت فعلی

**آخرین به‌روزرسانی: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۲۱)**

### C.0 — آماده‌سازی (تمام)

- [x] شناسایی **پیکرهٔ پروژه**: ۲۲ PDF یکتا در `final_database` (۱۵ متنی + ۷ اسکن)
- [x] تبدیل **هر ۲۲ PDF** به مارک‌داون کانونی در
      `backend/uploaded_docs/corpus/<stem>.md` (۲۲ فایل، یک فایل به‌ازای هر PDF)
- [x] بازیابی صفحه‌به‌صفحهٔ دو سند شکست‌خورده (`3_OCR` و `6_OCR`)
- [x] پاک‌سازی ۱۹ نسخهٔ تکراری مارک‌داون آپلودشده (با backup zip)
- [x] تعریف پروفایل `HW-PersianNorm v1`
- [x] مدل طلایی پایتون + **۳۴ تست** (همه سبز)
- [x] بررسی ابزار: **Vivado 2019.1 + xsim** روی همین ماشین نصب و تست دود شده است

### C.1 — UTF-8 decoder (تمام)

- [x] تولید بردار تست از ۲۲ سند (`python/gen_vectors.py`)
- [x] `rtl/utf8_decoder.sv`: FSM جریانی با سیاست «یک FFFD و یک بایت جلو» و صف replay
- [x] `tb/tb_utf8_decoder.sv` + `run_decoder_tests.ps1`
- [x] شبیه‌سازی xsim: **۳۹/۳۹ بردار پاس** (۲۲ سند + ۱۷ بردار مرزی/فاز)

### C.2 — mapper + tokenizer + hasher (تمام)

- [x] `rtl/persian_mapper.sv`: نگاشت code point مطابق `map_code_point`
- [x] `rtl/persian_tokenizer.sv`: توکن‌سازی جریانی، طول اشباع‌شده، `is_number` و PHT-64
- [x] `rtl/text_frontend.sv`: اتصال decoder → mapper → tokenizer
- [x] `tb/tb_text_frontend.sv` + `run_frontend_tests.ps1`
- [x] تست تفاضلی full frontend: **۳۹/۳۹ بردار توکن پاس**

### C.3 — سنتز و گزارش (تمام)

- [x] سنتز و پیاده‌سازی out-of-context با Vivado 2019.1 روی `xc7a35tcsg324-1`
- [x] بهینه‌سازی هش با تجزیهٔ `prime` به جمع شیفت‌ها (Fmax ۵۴٫۶ → ۷۹٫۵ MHz)
- [x] گزارش area / Fmax / power در `data/synth/p13.0/`
- [x] توان مبتنی بر SAIF از شبیه‌سازی gate-level (High Confidence، ۱۰۰٪ تطبیق net)
- [x] اندازه‌گیری throughput واقعی: **۷۶٫۹۲ MB/s** و **۷٫۵۹ M token/s**
- [ ] (اختیاری) نسخهٔ دو مرحله‌ای برای Fmax بالاتر از ۱۰۰ MHz (با نصف throughput)

## ساختار

```
hardware/
├─ python/
│  ├─ inventory_project_corpus.py # نقشهٔ PDF ↔ job ↔ مارک‌داون
│  ├─ batch_convert_gemini.py     # تبدیل دسته‌ای ۲۲ PDF به مارک‌داون (resumable)
│  ├─ recover_failed_gemini.py    # بازیابی صفحه‌به‌صفحهٔ اسناد RECITATION
│  ├─ dedupe_gemini_markdown.py   # حذف نسخه‌های تکراری مارک‌داون
│  ├─ analyze_markdown_corpus.py  # آمار لایهٔ آپلودهای تاریخی
│  ├─ extract_corpus.py           # استخراج PDF خام (آزمون فشار)
│  ├─ analyze_corpus.py           # آمار PDFهای استخراج‌شده
│  ├─ hw_profile.py               # مدل طلایی (مرجع دقیق رفتار RTL)
│  ├─ gen_vectors.py              # تولید بردار تست از پیکره برای xsim
│  ├─ synth_report.py             # خلاصه‌سازی گزارش‌های Vivado
│  ├─ throughput_report.py        # تبدیل شمارش چرخه به MB/s و token/s
│  └─ ...
├─ tests/                         # pytest برای مدل طلایی و بردارها (۳۴ تست)
├─ synth/
│  ├─ synth_frontend.tcl          # سنتز + opt/place/route خارج از بستر
│  ├─ export_funcsim.tcl          # استخراج netlist قابل شبیه‌سازی
│  ├─ log_saif_gl.tcl             # ثبت SAIF از شبیه‌سازی gate-level
│  ├─ read_saif_gl_power.tcl      # read_saif + report_power
│  └─ run_saif_power.ps1          # جریان کامل توان SAIF
├─ rtl/
│  ├─ utf8_decoder.sv             # decoder جریانی ۱–۴ بایتی با صف replay
│  ├─ persian_mapper.sv           # نگاشت/حذف/جداکنندهٔ code point
│  ├─ persian_tokenizer.sv        # توکنایزر جریانی + هش PHT-64
│  └─ text_frontend.sv            # اتصال decoder → mapper → tokenizer
├─ tb/
│  ├─ tb_utf8_decoder.sv          # تست تفاضلی decoder در برابر codepoints.hex
│  └─ tb_text_frontend.sv         # تست تفاضلی full frontend در برابر tokens.hex
├─ run_decoder_tests.ps1          # اجرای همهٔ بردارهای decoder
├─ run_frontend_tests.ps1         # اجرای همهٔ بردارهای توکن
├─ data/                          # آمار، لاگ، OCR و بردارهای تولیدشده (کاملاً git-ignore)
└─ pyproject.toml
```

پیکرهٔ کانونی خارج از این پوشه است:
`KNTU-Agentic-RAG-Chatbot-main/backend/uploaded_docs/corpus/`.

## پروفایل `HW-PersianNorm v1`

| قاعده | تصمیم | دلیل |
|---|---|---|
| UTF-8 | ۱ تا ۴ بایت؛ بایت نامعتبر → U+FFFD | پوشش کامل فارسی/لاتین/ایموجی |
| ی/ک عربی | `ي→ی`، `ك→ک` | یکسان‌سازی رایج فارسی |
| همزه‌دار | `أ/إ/ٱ→ا`، `ة→ه`، `ى→ی` | مطابق نرمال‌ساز پروژه |
| اعراب و کشیده | حذف، بدون شکستن توکن | «کِتاب» = «کتاب» |
| ارقام | عربی/فارسی → ASCII | پرس‌وجوهای عددی و BM25 |
| ZWNJ | کاراکتر داخل توکن (جداکننده نیست) | هم‌راستا با `hazm.WordTokenizer` |
| خط تیره | داخل کلمه می‌ماند؛ تنها «-» حذف می‌شود | «الف-ب» یک توکن |
| نقطه | جداکننده (v1) | «۱۲.۵» → «۱۲» و «۵»؛ محدودیت مستند |
| نقطه‌گذاری | جداکننده؛ توکن فقط علائم تولید نمی‌شود | توکن‌های محتوایی برای BM25 |
| هش | PHT-64: FNV-1a روی code pointها | بدون نیاز به بازکدگذاری UTF-8 در سخت‌افزار |
| طول توکن | جریانی؛ طول تا ۶۵۵۳۵ اشباع می‌شود | بدون بافر توکن |

مدل طلایی: `python/hw_profile.py`. هر تغییر در این جدول باید نسخهٔ پروفایل را
بالا ببرد و هش‌های رگرسیون تست را به‌روز کند.

## آمار پیکرهٔ پروژه

دامنه فقط **۲۲ سند** داخل `final_database` است (۱۵ متنی + ۷ اسکن)؛ سند
دیگری در پروژه وجود ندارد. دو لایه داریم:

| لایه | تعداد | متن | توکن |
|---|---|---|---|
| PDF خام (`final_database`) | ۱۵ PDF متنی | ۳۶۷٬۰۴۶ کاراکتر | ۶۲٬۹۷۹ |
| مارک‌داون کانونی (`uploaded_docs/corpus`) | **۲۲ سند** (۱۵ متنی + ۷ اسکن) | **۵۱۲٬۳۱۳** کاراکتر | **۸۵٬۸۱۹** |

آمار مارک‌داون پس از حذف front-matter منشأ (provenance) و با مدل طلایی
`hw_profile.py` محاسبه شده است: **۶٬۶۵۳ توکن یکتا**، **۰ برخورد هش ۶۴ بیتی**،
حداکثر طول توکن **۲۱**، ZWNJ **۳٬۱۷۷** مورد، «می‌» **۴۷۰** در برابر «می » **۸۹۷**.

- هر ۲۲ PDF اکنون مارک‌داون دارند: ۱۴ سند با `batch_convert_gemini.py`،
  ۶ سند از خروجی‌های تأییدشدهٔ قبلی پروژه، و ۲ سند (`3_OCR`، `6_OCR`) با
  بازیابی صفحه‌به‌صفحه. دو شکست اولیه با خطای RECITATION رخ داد، نه با
  کمبود داده.
- مارک‌داون کانونی برای ارزیابی معنایی/BM25 مناسب است؛ PDF خام فقط برای آزمون
  فشار و مقیاس.
- با چانک ۵۱۲ توکنی، ۸۵٬۸۱۹ توکن مارک‌داون تقریباً **۱۶۸ چانک** می‌دهد.
  ایندکس ۲۵۶ بیتی این حجم چند کیلوبایت است. پس مسیر A را به‌صورت
  **مطالعهٔ مقیاس‌پذیری** (N = ۱k, 10k, 100k) و با تأکید بر
  انرژی/آفلاین/حریم خصوصی روایت کنید، نه «۱۰۰ برابر سریع‌تر از GPU».

### یافته‌های مهم

1. **مارک‌داون کانونی کامل و تمیز است.** خروجی Gemini در
   `backend/uploaded_docs/corpus/` ذخیره می‌شود و front-matter آن منشأ
   (PDF، SHA-256، صفحات، مدل، زمان) را ثبت می‌کند؛ ۶ سند قدیمی‌تر که از
   مسیر آپلود پروژه آمده‌اند front-matter ندارند.
2. **پوشش پیکره ۲۲ از ۲۲ است.** ادعای قبلی «فقط ۷ از ۲۲» مربوط به وضعیت
   قبل از اجرای batch است و دیگر معتبر نیست.
3. **لایهٔ متنی PDF خام خراب است.** در `final_database/Text_based` حرف «لا»
   به‌صورت «ال» ذخیره شده (۸۷ مورد «اسالم»، ۲۷ «اخالق»، ۴۲ «اطالعات»).
   مارک‌داون Gemini این مشکل را ندارد. پس ارزیابی معنایی/BM25 روی مارک‌داون
   انجام شود و PDF خام فقط برای آزمون فشار و مقیاس استفاده شود.
4. **دو سند بازیابی‌شده باید نمونه‌گیری کیفی شوند.** `3_OCR` و `6_OCR` چون
   صفحه‌به‌صفحه مونتاژ شده‌اند، ممکن است در مرز صفحات ناهمگونی داشته باشند.

## اجرا

```powershell
cd hardware

# نقشهٔ پیکرهٔ پروژه: PDF ↔ job ↔ مارک‌داون
uv run python python/inventory_project_corpus.py

# آمار لایهٔ آپلودهای تاریخی (نه پیکرهٔ کانونی)
uv run python python/analyze_markdown_corpus.py

# (اختیاری) استخراج PDF خام برای آزمون فشار
uv run python python/extract_corpus.py
uv run python python/analyze_corpus.py

# تست مدل طلایی و بردارها
uv run pytest

# نمونهٔ توکن‌سازی
uv run python python/hw_profile.py --text "می‌شود ماده ۱۲"
```

تبدیل و بازیابی پیکره (یک‌بار انجام شده؛ نیازمند کلید Gemini در بک‌اند):

```powershell
cd ..\KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe ..\..\hardware\python\batch_convert_gemini.py
.\.venv\Scripts\python.exe ..\..\hardware\python\recover_failed_gemini.py 3_OCR 6_OCR
```

خروجی‌های این مرحله از قبل در `uploaded_docs/corpus/` موجودند؛ برای کار RTL
لازم نیست دوباره اجرا شوند.

## بردارهای تست

`python/gen_vectors.py` هر ۲۲ سند کانونی را به یک بردار سه‌فایلی تبدیل می‌کند
که تست‌بنچ SystemVerilog می‌تواند بدون وابستگی به پایتون بخواند. خروجی در
`data/vectors/` (git-ignore) ساخته می‌شود:

| فایل | قالب |
|---|---|
| `<base>.bytes.hex` | هر خط یک بایت UTF-8 با دو رقم هگز؛ مناسب `$readmemh` |
| `<base>.codepoints.hex` | هر خط یک code point با ۸ رقم هگز؛ مرجع decoder |
| `<base>.tokens.hex` | هر خط یک توکن: `<hash:16hex> <len:4hex> <is_number:0|1>` |
| `<base>.sizes` | یک خط: `<nbytes> <ncodepoints>` برای خواندن ساده در SV |
| `<base>.meta` | کلید/مقدار: `profile`، `format_version`، `bytes`، `codepoints`، `tokens`، SHA-256 و منشأ |
| `<base>.debug.txt` | اختیاری با `--debug-text`؛ متن mapped برای اشکال‌زدایی |

قرارداد تست‌بنچ decoder: بایت‌ها را به ترتیب بده، هر `out_cp` را با خط متناظر
`codepoints.hex` مقایسه کن، و در پایان `eof` را فعال کن تا sequence ناقص به
`U+FFFD` تبدیل شود. قرارداد تست‌بنچ توکن (گام بعد): هر توکن خروجی را با
`tokens.hex` مقایسه کن. `edge/saturation` طول `0xffff` را برای توکن
۷۰٬۰۰۰ کاراکتری آزمون می‌کند.

```powershell
# تولید ۳۹ بردار: ۲۲ سند + ۱۷ بردار مرزی/فاز
.venv\Scripts\python.exe python/gen_vectors.py --expect 22

# بازمحاسبهٔ همهٔ بردارها با مدل طلایی و بررسی SHA-256
.venv\Scripts\python.exe python/gen_vectors.py --verify
```

آمار فعلی: **۳۹ بردار**، ۸۶۹٬۳۷۷ بایت / ۵۱۲٬۳۴۶ code point / ۸۵٬۸۱۹ توکن
برای پیکره، به‌همراه ۱۲۹٬۵۷۹ بایت / ۱۲۲٬۸۶۲ code point / ۹٬۹۲۰ توکن
بردار مرزی و فاز؛ **۰ برخورد هش**. بزرگ‌ترین بردار `2_text` با ۴۳۳٬۲۵۵ بایت
و ۲۶۳٬۶۵۴ code point است.

## UTF-8 decoder

`rtl/utf8_decoder.sv` یک decoder جریانی با handshake آماده/معتبر است:

- `in_valid` / `in_byte` / `in_ready` برای جریان بایت ورودی.
- `out_valid` / `out_cp` / `out_ready` برای code point خروجی.
- `eof` پایان ورودی را اعلام می‌کند و `done` بعد از خالی شدن کامل خط لوله
  بالا می‌رود.
- سیاست خطا دقیقاً مطابق مدل طلایی است: یک `U+FFFD` و یک بایت جلو. بایت‌هایی
  که قبلاً به‌عنوان continuation مصرف شده‌اند در یک صف سه‌تایی replay می‌شوند؛
  بنابراین `E0 80 80` سه `U+FFFD` می‌دهد، نه یکی.

```powershell
# اجرای کامل: کامپایل + elaborate + همهٔ ۳۹ بردار
powershell -ExecutionPolicy Bypass -File .\run_decoder_tests.ps1
```

نتیجه در `data/decoder_test.log` و `data/decoder_results.json` ذخیره می‌شود.
آخرین اجرا: **۳۹/۳۹ پاس** (شامل `edge/random_bytes` با ۵۰٬۰۰۰ بایت تصادفی
قطعی و `edge/random_mixed`).

شبیه‌سازی دستی:

```powershell
$bin = "C:\Xilinx\Vivado\2019.1\bin"
& "$bin\xvlog.bat" -sv rtl/utf8_decoder.sv tb/tb_utf8_decoder.sv
& "$bin\xelab.bat" -debug typical tb_utf8_decoder -s sim_decoder
# ابتدا current.* را از بردار دلخواه کپی کنید (runner این کار را خودکار می‌کند)
& "$bin\xsim.bat" sim_decoder -runall
```

## Text frontend

`rtl/text_frontend.sv` سه مرحله را به هم وصل می‌کند:

```
UTF-8 bytes → utf8_decoder → persian_mapper → persian_tokenizer → tokens
```

- `persian_mapper.sv` دقیقاً همان جدول `map_code_point` را پیاده می‌کند:
  حذف اعراب/کشیده، یکسان‌سازی ی/ک/همزه، نگاشت ارقام، و تفکیک
  حرف/رقم/ZWNJ/خط‌تیره از جداکننده.
- `persian_tokenizer.sv` طول را تا `0xffff` اشباع می‌کند، `is_number` را
  فقط برای ارقام ASCII نگه می‌دارد، و هش PHT-64 را با همان
  `offset = 0xCBF29CE484222325` و `prime = 0x100000001B3` روی code pointهای
  mapped محاسبه می‌کند.
- توکنی که فقط از ZWNJ/خط‌تیره تشکیل شده باشد حذف می‌شود، ولی جداکننده
  همیشه بافر توکن را reset می‌کند (این مورد با `edge/zwnj_reset` آزمون شده است).
- ضرب ۶۴×۶۴ بیتی هش در نسخهٔ v1 ترکیبی است؛ در سنتز باید Fmax و مصرف DSP
  گزارش شود. اگر نیاز بود، نسخهٔ pipeline‌شده در گام بهینه‌سازی اضافه می‌شود.

```powershell
# اجرای کامل full frontend: کامپایل + elaborate + همهٔ ۳۹ بردار
powershell -ExecutionPolicy Bypass -File .\run_frontend_tests.ps1
```

نتیجه در `data/frontend_test.log` و `data/frontend_results.json` ذخیره می‌شود.
آخرین اجرا: **۳۹/۳۹ پاس**؛ بزرگ‌ترین سند (`2_text`: ۴۳۳٬۲۵۵ بایت و ۴۱٬۳۷۲
توکن) در حدود ۳٫۵ ثانیه شبیه‌سازی می‌شود.

## سنتز و منابع

جریان سنتز، **out-of-context** روی قطعهٔ `xc7a35tcsg324-1` (Artix-7 35T،
سرعت -1) با Vivado 2019.1 است. بعد از سنتز، `opt_design`، `place_design` و
`route_design` هم اجرا می‌شوند تا اعداد post-route گزارش شوند.

### نتیجهٔ نهایی (پس از بهینه‌سازی هش)

| پارامتر | مقدار |
|---|---|
| دورهٔ ساعت | 13.000 ns (76.92 MHz) |
| WNS | **+0.421 ns** (MET) |
| WHS | **+0.066 ns** |
| Fmax تخمینی | **≈ 79.5 MHz** |
| LUT | 471 از 20٬800 (2.26%) |
| Flip-Flop | 232 از 41٬600 (0.56%) |
| DSP48E1 | **0** از 90 |
| Block RAM | 0 |
| توان کل | 0.073 W |
| توان دینامیک | 0.004 W |
| توان استاتیک | 0.068 W |
| اطمینان توان | Medium (vectorless) |

### مقایسه با نسخهٔ اول

| پارامتر | قبل (ضرب کامل) | بعد (جمع شیفت‌ها) |
|---|---|---|
| دورهٔ ساعت | 19.0 ns | **13.0 ns** |
| WNS | +0.685 ns | +0.421 ns |
| Fmax تخمینی | 54.6 MHz | **79.5 MHz** |
| LUT | 328 | 471 |
| DSP48E1 | 7 | **0** |
| توان دینامیک | 0.005 W | 0.004 W |

**چگونه؟** به‌جای پایپ‌لاین چندچرخه‌ای، ضرب ۶۴×۶۴ بیتی حذف شد. ثابت
`FNV_PRIME = 0x1_0000_001B3` برابر است با `2^40 + 0x1B3`، و
`0x1B3 = 256+128+32+16+2+1`. بنابراین:

```
y = h ^ cp
h_next = (y<<40) + (y<<8) + (y<<7) + (y<<5) + (y<<4) + (y<<1) + y
```

این تغییر **بدون افزایش latency و بدون کاهش throughput**، Fmax را حدود
۴۵٪ بالا برد و ۷ DSP را آزاد کرد. مسیر بحرانی اکنون خود گام هش است
(`u_decoder/out_cp_r_reg[21]/C` → `u_tokenizer/hash_r_reg[61]/D`،
تأخیر 12.484 ns، 23 سطح منطقی، 13 CARRY4).

اگر هدف فرکانس بالاتر از ۱۰۰ MHz باشد، گام بعدی یک نسخهٔ دو مرحله‌ای با
یک چرخه stall به ازای هر code point است؛ ولی throughput نصف می‌شود.

```powershell
# سنتز + پیاده‌سازی + گزارش‌ها
C:\Xilinx\Vivado\2019.1\bin\vivado.bat -mode batch `
  -source synth/synth_frontend.tcl -tclargs 13.0 1 -nojournal

# خلاصه‌سازی گزارش‌ها در summary.json و summary.md
.venv\Scripts\python.exe python/synth_report.py --run-dir data/synth/p13.0
```

گزارش‌های خام (`utilization_route.rpt`، `timing_route.rpt`،
`power_route.rpt`) و خلاصه در `data/synth/p13.0/` هستند.

## توان مبتنی بر SAIF

توان `power_route.rpt` یک تخمین **vectorless** است. برای توان واقعی‌تر،
شبیه‌سازی gate-level از netlist سنتزشده انجام می‌شود، SAIF ثبت می‌شود و
`read_saif` آن را روی checkpoint نهایی اعمال می‌کند:

| منبع فعالیت | توان کل | توان دینامیک | توان استاتیک | اطمینان | تطبیق net |
|---|---|---|---|---|---|
| Vectorless | 0.073 W | 0.004 W | 0.068 W | Medium | — |
| SAIF — `1_text` | **0.076 W** | **0.008 W** | 0.068 W | **High** | 1176/1176 (100%) |
| SAIF — `2_text` | **0.076 W** | **0.008 W** | 0.068 W | **High** | 1176/1176 (100%) |

نکته‌ها:

- SAIF از **شبیه‌سازی gate-level** (`text_frontend_funcsim.v`) گرفته شده است،
  نه از RTL؛ به همین دلیل ۱۰۰٪ netها با checkpoint مطابقت دارند.
- TB در حالت gate-level تا پایان پالس GSR (`glbl.GSR`) صبر می‌کند و ساعت
  شبیه‌سازی با 13 ns (هم‌فرکانس با قید سنتز) تنظیم شده است.
- دو سند `1_text` و `2_text` تقریباً همان توان متوسط را می‌دهند؛ SAIF نرخ
  سوییچ متوسط را ثبت می‌کند، نه حجم کل سند.
- SAIFهای خام در `data/saif/` و گزارش‌ها در `data/synth/p13.0/power_saif_*.rpt`
  ذخیره می‌شوند.

```powershell
# ۱) استخراج netlist قابل شبیه‌سازی از checkpoint
C:\Xilinx\Vivado\2019.1\bin\vivado.bat -mode batch `
  -source synth/export_funcsim.tcl -nojournal

# ۲) شبیه‌سازی gate-level + SAIF + گزارش توان
powershell -ExecutionPolicy Bypass -File .\synth\run_saif_power.ps1 `
  -Vector corpus/2_text
```

## اندازه‌گیری Throughput واقعی

TB تعداد چرخه‌های فعال را از اولین بایت تا `done` می‌شمارد و runner آن را
در `data/frontend_results.json` ذخیره می‌کند. `throughput_report.py` این
اعداد را به MB/s و token/s تبدیل می‌کند.

| پارامتر | مقدار |
|---|---|
| ساعت | 13.0 ns (76.92 MHz) |
| پیکره | ۲۲ سند، ۸۶۹٬۳۷۷ بایت |
| توکن | ۸۵٬۸۱۹ |
| چرخهٔ فعال | ۸۶۹٬۴۵۵ |
| Throughput | **۷۶٫۹۲ MB/s** |
| نرخ توکن | **۷٫۵۹ M token/s** |
| چرخه به ازای بایت | **۱٫۰۰۰۱** |
| بازدهی نسبت به سقف ۱ بایت/چرخه | **۱۰۰٪** |

یعنی front-end عملاً هر چرخه یک بایت می‌پذیرد و هیچ stall محسوسی ندارد؛
اختلاف ۷۸ چرخه با تعداد بایت‌ها مربوط به flush نهایی هر سند است. این عدد
در حالت `out_ready = 1` و بدون backpressure خروجی اندازه‌گیری شده است.

```powershell
# اجرای همهٔ بردارها همراه با شمارش چرخه
powershell -ExecutionPolicy Bypass -File .\run_frontend_tests.ps1

# تولید گزارش throughput
.venv\Scripts\python.exe python/throughput_report.py
```

گزارش‌ها: `data/throughput.md` و `data/throughput.json`.

## تقسیم کار

**من انجام می‌دهم:** مدل طلایی، آماده‌سازی پیکرهٔ پروژه (PDF + Gemini)،
RTL، تست‌بنچ، تست تفاضلی، اسکریپت‌های xsim/Vivado، گزارش area/Fmax/power،
ارزیابی توکن/BM25، نمودارها و پیش‌نویس گزارش فنی (در صورت تصمیم برای افزودن
به پایان‌نامه، متن فصل).

**شما انجام می‌دهید:** تأیید دامنهٔ پروفایل و روایت پایان‌نامه، هماهنگی با
استاد راهنما، تصمیم دربارهٔ معیارهای ارزیابی و پیکره، بازبینی و مالکیت متن
نهایی، و دفاع.

**من نمی‌توانم:** نوآوری را بدون مرور ادبیات تضمین کنم، اندازه‌گیری جعلی
تولید کنم، یا تصمیم آکادمیک/اخلاقی شما را بگیرم.

## گام بعدی پیشنهادی

1. تأیید پروفایل بالا (یا اصلاح قواعد).
2. (اختیاری) نسخهٔ دو مرحله‌ای هش برای Fmax بالاتر از ۱۰۰ MHz.
3. سپس، در صورت زمان: مسیر A.
