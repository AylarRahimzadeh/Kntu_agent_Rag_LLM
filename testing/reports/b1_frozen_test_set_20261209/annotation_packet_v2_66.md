# بستهٔ بازبینی انسانی B1 — ۶۶ مورد pending

این فایل فقط برای دو annotator انسانی است. labelهای «پیشنهادی» ماشینی‌اند و
**به‌تنهایی معتبر نیستند**؛ ستون نهایی را خود annotator پر می‌کند.

- کل سؤال‌ها: 192
- pending: 66 (llm_generated_unverified=46، ai_drafted_pending_human=20)
- human_verified: 126

## قواعد

1. هر annotator مستقلاً پر می‌کند؛ قبل از اتمام، بین دو نفر بحث نشود (برای kappa).
2. هر ردیف: `degree_final` ∈ {bachelor, master, doctorate, all}،
   و `time_sensitive_final` / `multi_part_final` / `table_based_final` ∈ {true, false}.
3. اگر شاهد در سند نیست یا مبهم است: در `notes` بنویس و label را خالی نگذار؛
   برای سؤال مبهم/بی‌پاسخ `category=negative` را هم بازبینی کن.
4. برای kappa، حداقل ۳۰٪ (۵۸ مورد) توسط هر دو نفر کدگذاری شود.

---

### q023 — conditional
**سؤال:** چطور می‌توانم به‌عنوان استعداد درخشان وارد مقطع بالاتر شوم؟
**پاسخ مرجع:** بستگی به مقطع مقصد دارد: برای ورود به دورهٔ کارشناسی، مواردی مانند دارندگان نشان طلا/نقره/برنز المپیادهای دانش‌آموزی، دانشجوی نمونهٔ کشوری کاردانی و رتبه‌های جشنوارهٔ جوان خوارزمی مشمول‌اند؛ برای ورود به کارشناسی ارشد، رتبه‌های اول تا پانزدهم المپیاد دانشجویی، دانشجوی نمونهٔ کشوری کارشناسی و رتبهٔ اول دورهٔ کارشناسی مشمول‌اند. در هر حال باید در آزمون سراسری دورهٔ بالاتر شرکت کنید و حدنصاب حداقل ۹۰ درصد نمرهٔ آخرین پذیرفته‌شده را کسب کنید.
**شاهد:** `paziresh_esteedad_derakhshan.md` → ماده ۱ > الف- دوره کارشناسی (پیوسته و ناپیوسته) · `paziresh_esteedad_derakhshan.md` → ماده ۱ > ب- دوره کارشناسی ارشد ناپیوسته
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-001 — negative
**سؤال:** آیین‌نامه اجرایی دوره دکتری، حداکثر تعداد دانشجویانی که هر استاد راهنما می‌تواند هم‌زمان راهنمایی کند را مشخص کرده است؟
**پاسخ مرجع:** خیر؛ این آیین‌نامه فقط می‌گوید حداکثر تعداد دانشجویان دکتری هر استاد راهنما بر اساس «شیوه‌نامه تعیین ظرفیت راهنمایی دانشجوی مقطع دکتری» تعیین می‌شود؛ عدد مشخصی در خود این سند ذکر نشده است.
**شاهد:** —
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-002 — negative
**سؤال:** آیا شیوه‌نامه اجرایی آموزش، مبلغ یا فرمول دقیق هزینه اخذ مجدد یک درس برای دانشجوی مشمول آموزش رایگان را مشخص کرده است؟
**پاسخ مرجع:** خیر؛ فقط اصل الزام به تصمیم‌گیری در این‌باره توسط هیئت امنای دانشگاه ذکر شده و مبلغ یا فرمول محاسبه در خود این سند نیامده است.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-003 — negative
**سؤال:** آیا دستورالعمل اجرایی امتحانات، نوع دقیق مجازات انضباطی کمیته انضباطی برای دانشجوی متقلب (مانند اخراج یا تعلیق) را مشخص کرده است؟
**پاسخ مرجع:** خیر؛ فقط ذکر شده دانشجو به کمیته انضباطی معرفی و نمره ۰/۲۵ در درس مربوطه برای او ثبت می‌شود؛ نوع مجازات انضباطی دقیق در این سند مشخص نشده است.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-004 — negative
**سؤال:** آیا هیچ‌یک از اسناد بررسی‌شده، امکان دریافت هم‌زمان تسهیلات استعداد درخشان و تسهیلات شاهد و ایثارگر توسط یک دانشجوی واحد را مشخص کرده است؟
**پاسخ مرجع:** خیر؛ هیچ‌کدام از آیین‌نامه پذیرش استعداد درخشان و آیین‌نامه تسهیلات شاهد و ایثارگر، امکان یا نحوه ترکیب هم‌زمان این دو مجموعه تسهیلات برای یک دانشجو را مشخص نکرده‌اند.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-005 — negative
**سؤال:** آیا در هیچ‌یک از اسناد بررسی‌شده، حداکثر تعداد صفحات مجاز رساله دکتری یا پایان‌نامه کارشناسی ارشد مشخص شده است؟
**پاسخ مرجع:** خیر؛ هیچ‌کدام از اسناد بررسی‌شده سقفی برای تعداد صفحات رساله یا پایان‌نامه مشخص نکرده‌اند.
**شاهد:** —
**پیشنهادی:** degree=`master` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-006 — negative
**سؤال:** آیا سقفی برای تعداد دانشجویانی که هر عضو هیئت علمی می‌تواند هم‌زمان به‌عنوان دستیار آموزشی داشته باشد، در شیوه‌نامه دستیار آموزشی ذکر شده است؟
**پاسخ مرجع:** خیر؛ شیوه‌نامه دستیار آموزشی سقف ساعت فعالیت و نرخ حق‌الزحمه هر دستیار را مشخص کرده، اما هیچ سقفی برای تعداد هم‌زمان دستیاران تحت نظر یک عضو هیئت علمی ذکر نکرده است.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-007 — negative
**سؤال:** آیا مبلغ دقیق شهریه هر واحد درسی دوره‌های کهاد (برحسب ریال) در آیین‌نامه دوره‌های کهاد مشخص شده است؟
**پاسخ مرجع:** خیر؛ آیین‌نامه کهاد فقط معیار معافیت از شهریه (معدل نیم‌سال قبل حداقل ۱۷) را مشخص کرده، اما مبلغ دقیق شهریه هر واحد را ذکر نکرده است.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-008 — negative
**سؤال:** آیا حداقل معدل ورود به دوره دکترای پژوهش‌محور در الحاقیه مربوط به آن مشخص شده است؟
**پاسخ مرجع:** خیر؛ الحاقیه دکترای پژوهش‌محور شرایط استاد راهنما، سنوات، واحدها و معافیت از آزمون جامع را ذکر می‌کند، اما حداقل معدل ورود به این دوره را مشخص نکرده است.
**شاهد:** —
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-009 — negative
**سؤال:** آیا مبلغ دقیق شهریه دانشجوی «شهریه‌پرداز» در شیوه‌نامه عمومی آموزش ذکر شده است؟
**پاسخ مرجع:** خیر؛ شیوه‌نامه عمومی آموزش صرفاً مفهوم «شهریه‌پرداز» را تعریف می‌کند (آموزش دانشجو در ازای پرداخت هزینه)، بدون ذکر مبلغ دقیق شهریه.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-010 — negative
**سؤال:** آیا الحاقیه دستورالعمل اجرایی دوره دکتری پژوهش‌محور، امکان اخذ درس به‌صورت میهمان در دانشگاه دیگر را برای دانشجویان این دوره مشخص کرده است؟
**پاسخ مرجع:** خیر؛ الحاقیه پژوهش‌محور فقط استثنائات مربوط به واحدهای درسی، سنوات، شرایط استاد راهنما، انتخاب استاد مشاور، آزمون جامع، دفاع از پروپوزال و مجوز دفاع از رساله را ذکر می‌کند و به قواعد اخذ درس میهمان اشاره‌ای ندارد.
**شاهد:** —
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-011 — negative
**سؤال:** آیا آیین‌نامه پذیرش استعداد درخشان مشخص کرده است که آیا یک داوطلب واجد شرایط می‌تواند هم‌زمان از بیش از یک ردیف پذیرش ویژه (مثلاً هم مدال المپیاد و هم رتبه اول دوره کاردانی) بهره‌مند شود؟
**پاسخ مرجع:** خیر؛ آیین‌نامه صرفاً ردیف‌های واجد شرایط را به‌صورت فهرستی جداگانه ذکر کرده و نحوه یا امکان ترکیب هم‌زمان چند ردیف را برای یک داوطلب مشخص نکرده است.
**شاهد:** —
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-neg-012 — negative
**سؤال:** آیا حداکثر تعداد صفحات مجاز طرح پیشنهادی رساله (پروپوزال) دکتری در آیین‌نامه اجرایی دکتری مشخص شده است؟
**پاسخ مرجع:** خیر؛ آیین‌نامه محتوای لازم طرح پیشنهادی (معرفی موضوع، مرور فعالیت‌های پیشین، روش تحقیق، نوآوری‌های مورد انتظار) را مشخص کرده، اما سقفی برای تعداد صفحات آن ذکر نکرده است.
**شاهد:** —
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-001 — multi_hop
**سؤال:** تشخیص موجه بودن غیبت دانشجو در جلسه امتحان به دلیل مشکلات پزشکی بر عهده چه کسی است و در سیستم آموزشی چگونه ثبت می‌شود؟
**پاسخ مرجع:** تشخیص بر عهده شورای آموزشی دانشکده است (در سایر موارد بر عهده کمیسیون بررسی موارد خاص دانشگاه)؛ در صورت تشخیص موجه توسط شورای دانشکده «حذف پزشکی» و در صورت تشخیص توسط کمیسیون «غیبت موجه» در سیستم آموزشی گلستان ثبت می‌شود.
**شاهد:** `dastoorolamal_emtehanat.md` → ماده ۶: غیبت موجه > ۶.۱ · `dastoorolamal_emtehanat.md` → ماده ۶: غیبت موجه > ۶.۲
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-002 — multi_hop
**سؤال:** حذف پزشکی یک یا چند درس با چه شرایطی و با تصویب چه شورایی امکان‌پذیر است؟
**پاسخ مرجع:** با تصویب شورای آموزشی دانشکده و در سه حالت: بستری‌شدن بیمار پیش از امتحان، ناتوانی ناگهانی برای شرکت با تأیید پزشک دانشکده پیش از شروع، یا نامساعدشدن حال دانشجو حین جلسه امتحان با تأیید پزشک دانشکده.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۷ > تبصره ۲
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-003 — multi_hop
**سؤال:** تعداد واحدهای جبرانی برای دوره کارشناسی پیوسته حداکثر چند واحد است و چه تأثیری بر سنوات و شهریه دارد؟
**پاسخ مرجع:** حداکثر ۱۰ واحد است؛ این واحدها در تعداد واحد گذرانده و میانگین محاسبه نمی‌شوند، بابت آن‌ها سنوات اضافه به دانشجو تعلق نمی‌گیرد، اما دانشجو موظف به پرداخت شهریه آن‌ها طبق مصوبه هیأت امناست.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۷ > تبصره ۱۵
**پیشنهادی:** degree=`bachelor` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-004 — multi_hop
**سؤال:** چه دو دسته از دانشجویان دکتری، طبق دو سند مقرراتی جداگانه، از گذراندن آزمون جامع کتبی معاف‌اند؟
**پاسخ مرجع:** دانشجویان غیرایرانی مشمول تبصره ۲ ماده ۴ (طبق آیین‌نامه اجرایی دکتری) و دانشجویان دوره دکترای پژوهش‌محور (طبق الحاقیه پژوهش‌محور)، هر دو از گذراندن آزمون جامع کتبی معاف‌اند.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۲- آزمون جامع > تبصره ۱ · `elhaghiyeh_phd_pajouhesh_mehvar.md` → ۵- آزمون جامع
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-005 — multi_hop
**سؤال:** طول مدت مجاز تحصیل در دوره دکترای عادی (آموزشی-پژوهشی) با دوره دکترای پژوهش‌محور چه تفاوتی دارد؟
**پاسخ مرجع:** دوره عادی حداقل ۶ و حداکثر ۸ نیم‌سال است (با امکان افزایش تا ۲ نیم‌سال دیگر)؛ دوره پژوهش‌محور حداقل ۳ و حداکثر ۴ سال است (با امکان افزایش تا یک نیم‌سال دیگر).
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۵- طول مدت مجاز تحصیل > ۱-۵ · `elhaghiyeh_phd_pajouhesh_mehvar.md` → ۲- سنوات
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-006 — multi_hop
**سؤال:** در دوره دکترای عادی و دوره دکترای پژوهش‌محور، از ۳۶ واحد کل، چند واحد آموزشی و چند واحد پژوهشی است؟
**پاسخ مرجع:** در دوره عادی ۱۲ واحد آموزشی و ۲۴ واحد پژوهشی است؛ در دوره پژوهش‌محور ۶ واحد آموزشی و ۳۰ واحد پژوهشی است.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۴- برنامه تحصیلی دوره > ۱-۴ · `elhaghiyeh_phd_pajouhesh_mehvar.md` → ۱- واحدهای درسی
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-007 — multi_hop
**سؤال:** دانشجوی عادی در طول دوره تحصیلی چند بار مجاز به تغییر رشته است، و این تعداد برای دانشجوی شاهد و ایثارگر چه تفاوتی دارد؟
**پاسخ مرجع:** دانشجوی عادی فقط یک بار مجاز به تغییر رشته است؛ اما دانشجوی شاهد و ایثارگر با تشخیص ستاد حداکثر دو بار می‌تواند تغییر رشته دهد.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۲۰ · `tashilat_shahed_isarghar.md` → آیین نامه تسهیلات آموزشی ویژه دوره های کاردانی، کارشناسی ناپیوسته و پیوسته > ۱۶ - تبصره الحاقی به تبصره ماده ۲۳:
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-008 — multi_hop
**سؤال:** گذراندن دروس جبرانی چقدر به سنوات دکتری اضافه می‌کند، و چند نیم‌سال مشروطی متوالی در کارشناسی پیوسته باعث محرومیت می‌شود؟
**پاسخ مرجع:** دروس جبرانی دکتری (۶ واحد) یک نیم‌سال به سنوات می‌افزاید؛ سه نیم‌سال مشروطی متوالی یا متناوب در کارشناسی پیوسته باعث محرومیت از تحصیل می‌شود.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۰- درس‌های جبرانی > تبصره ۲ · `shiveh_nameh_amoozesh.md` → ماده ۱۶
**پیشنهادی:** degree=`bachelor` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-009 — multi_hop
**سؤال:** دانشجو چند روز فرصت اعتراض به نمره ثبت‌شده دارد، و مدرس چند روز فرصت بازبینی اوراق و پاسخ به اعتراضات در مقطع کارشناسی دارد؟
**پاسخ مرجع:** دانشجو حداکثر ۳ روز فرصت ثبت اعتراض دارد؛ مدرس نیز حداکثر ۱۰ روز (در کاردانی/کارشناسی) فرصت بازبینی اوراق و پاسخ به اعتراضات دارد.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۳ > تبصره ۲ · `shiveh_nameh_amoozesh.md` → ماده ۸ > تبصره ۲
**پیشنهادی:** degree=`bachelor` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-010 — multi_hop
**سؤال:** دانشجوی عادی چند ماه فرصت دارد درخواست انصراف خود را پس بگیرد، و این مهلت برای دانشجوی دکتری چه تفاوتی دارد؟
**پاسخ مرجع:** دانشجوی عادی (طبق شیوه‌نامه عمومی) تا ۲ ماه فرصت دارد؛ اما دانشجوی دکتری طبق آیین‌نامه دکتری فقط تا ۱ ماه فرصت دارد.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۰ · `Dastour_Alamal_PhD.md` → ماده ۳۰- انصراف از تحصیل > ۱-۳۰
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-011 — multi_hop
**سؤال:** بیشترین سقف افزایش سنوات به‌دلیل شرایط خاص، بین دانشجوی عادی کارشناسی پیوسته و دانشجوی شاهد و ایثارگر همان مقطع چند نیم‌سال تفاوت دارد؟
**پاسخ مرجع:** دانشگاه می‌تواند سنوات کارشناسی پیوسته را حداکثر ۲ نیم‌سال افزایش دهد؛ دانشجوی شاهد و ایثارگر همان مقطع، افزون بر این، دو نیم‌سال دیگر به‌طور خاص به حداکثر سنواتش اضافه می‌شود — یعنی می‌تواند تا ۴ نیم‌سال بیشتر از حالت پایه فرصت داشته باشد.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۴ > تبصره ۱ · `tashilat_shahed_isarghar.md` → آیین نامه تسهیلات آموزشی ویژه دوره های کاردانی، کارشناسی ناپیوسته و پیوسته > ۶ - تبصره الحاقی به ماده ۱۵
**پیشنهادی:** degree=`bachelor` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-012 — multi_hop
**سؤال:** معیار پذیرش دانشجوی استعداد درخشان برای ورود به مقطع بالاتر (حدنصاب حداقل ۹۰٪ نمره آخرین پذیرفته‌شده) با معیار پذیرش دانشجوی شاهد و ایثارگر دکتری (حداقل ۷۰٪ نمره آخرین پذیرفته‌شده) چه تفاوتی دارد؟
**پاسخ مرجع:** دانشجوی استعداد درخشان باید حداقل ۹۰٪ نمره آخرین پذیرفته‌شده را کسب کند؛ دانشجوی شاهد و ایثارگر داوطلب دکتری فقط باید حداقل ۷۰٪ آن نمره را کسب کند — یعنی آستانه برای دانشجوی شاهد و ایثارگر ۲۰ واحد درصد پایین‌تر است.
**شاهد:** `paziresh_esteedad_derakhshan.md` → ماده ۱ · `tashilat_shahed_isarghar.md` → آیین نامه تسهیلات آموزشی مقطع دکتری (Ph.D) > ۱ - تبصره های الحاقی به ماده ۳:
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-multi-013 — multi_hop
**سؤال:** مهلت اعلام نتیجه آزمون جامع دکتری (۲ هفته) با مهلت اعلام نتیجه دفاع از طرح پیشنهادی رساله (۲ هفته) چگونه مقایسه می‌شود؟
**پاسخ مرجع:** هر دو مهلت یکسان است: نتیجه آزمون جامع باید حداکثر تا ۲ هفته پس از برگزاری اعلام شود، و نتیجه ارزیابی طرح پیشنهادی رساله نیز حداکثر ظرف ۲ هفته پس از برگزاری به مدیریت تحصیلات تکمیلی دانشگاه منعکس می‌شود.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۲- آزمون جامع > ۷-۲۲ · `Dastour_Alamal_PhD.md` → ماده ۲۳- دفاع از طرح پیشنهادی رساله (ارزیابی پژوهشی) > ۷-۲۳
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-001 — numeric
**سؤال:** قرارداد دستیار آموزشی با دانشجو برای چه مدتی منعقد می‌شود؟
**پاسخ مرجع:** برای مدت یک نیم‌سال تحصیلی.
**شاهد:** `shiveh_nameh_dastyar_amoozeshi.md` → ماده ۴. شرایط و نحوه انتخاب دستیار آموزشی > ۴-۲
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-002 — numeric
**سؤال:** مدت قرارداد دستیار آموزشی در هر نیم‌سال تحصیلی چند ماه است؟
**پاسخ مرجع:** ۴/۵ ماه (چهار و نیم ماه).
**شاهد:** `shiveh_nameh_dastyar_amoozeshi.md` → ماده ۶. وظایف دانشکده > ۶-۱
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-003 — numeric
**سؤال:** حداقل و حداکثر مدت مجاز سنوات تحصیل در دوره دکترای پژوهش‌محور چقدر است؟
**پاسخ مرجع:** حداقل ۳ و حداکثر ۴ سال است؛ در صورت ضرورت با تصویب شورای تحصیلات تکمیلی دانشگاه حداکثر تا یک نیم‌سال دیگر افزوده می‌شود.
**شاهد:** `elhaghiyeh_phd_pajouhesh_mehvar.md` → ۲- سنوات
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-004 — numeric
**سؤال:** دانشجویان غیرایرانی دوره دکتری باید ۶ واحد درسی خود را حداکثر تا پایان چه نیم‌سالی بگذرانند؟
**پاسخ مرجع:** حتی‌الامکان در اولین نیم‌سال تحصیل و حداکثر تا پایان نیم‌سال دوم.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۱۴- واحدهای درسی در مرحله آموزشی > ۲-۱۴
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-005 — numeric
**سؤال:** نتیجه آزمون جامع دکتری حداکثر ظرف چند مدت باید به دانشجو اعلام شود؟
**پاسخ مرجع:** حداکثر تا ۲ هفته پس از برگزاری آزمون.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۲- آزمون جامع > ۷-۲۲
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-006 — numeric
**سؤال:** دانشجوی دکتری باید طرح پیشنهادی رساله خود را حداقل چقدر پیش از جلسه ارزیابی در اختیار هیأت داوران قرار دهد؟
**پاسخ مرجع:** حداقل دو هفته قبل از برگزاری جلسه ارزیابی.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۳- دفاع از طرح پیشنهادی رساله (ارزیابی پژوهشی) > ۱-۲۳
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-007 — numeric
**سؤال:** پس از قطعیت‌یافتن «قبول مشروط» دفاع از طرح پیشنهادی رساله، نتیجه آن حداکثر ظرف چه مدتی به مدیریت تحصیلات تکمیلی دانشگاه اعلام می‌شود؟
**پاسخ مرجع:** حداکثر ظرف مدت دو هفته.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۳- دفاع از طرح پیشنهادی رساله (ارزیابی پژوهشی) > ۹-۲۳
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-008 — multi_hop
**سؤال:** طول مدت تحصیل دانشجوی دکتری تا زمان شروع مرحله پژوهشی چند ترم است و اگر در این مدت دفاع از طرح پیشنهادی موفق نشود، چه امکانی دارد؟
**پاسخ مرجع:** ۴ ترم است؛ در صورت عدم موفقیت، دانشجو می‌تواند به شرط احراز یکی از شرایط مشخص (مانند عدم اتمام دروس به دلایل موجه، اخذ درس جبرانی، یک‌بار مردودی آزمون جامع، یا استفاده از یک نیم‌سال مرخصی با احتساب) از شورای آموزشی دانشگاه برای ترم پنجم مجوز ثبت‌نام بگیرد.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۳- دفاع از طرح پیشنهادی رساله (ارزیابی پژوهشی) > ۱۰-۲۳
**پیشنهادی:** degree=`doctorate` · time_sensitive=`0` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-009 — multi_hop
**سؤال:** نسخه‌های رساله دکتری باید حداقل چقدر قبل از جلسه دفاع در اختیار هیأت داوران قرار گیرد و چه پیش‌نیازی دیگری لازم است؟
**پاسخ مرجع:** حداقل سه هفته قبل از جلسه دفاع؛ همچنین باید پیش از آن جلسه پیش‌دفاع برگزار شود یا تأیید کتبی حداقل ۳ نفر از داوران مبنی بر کفایت انجام تحقیق اخذ گردد.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۵- دفاع از رساله > ۶-۲۵
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-010 — factual
**سؤال:** تاریخ دانش‌آموختگی دانشجوی دکتری چه روزی محسوب می‌شود؟
**پاسخ مرجع:** روز جلسه دفاعی که منجر به پذیرش رساله دکتری (حداکثر با اصلاحات جزئی) شود.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۲۷- تاریخ دانش‌آموختگی > ۱-۲۷
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-011 — factual
**سؤال:** درخواست انصراف از تحصیل پس از سپری‌شدن دو ماه از تاریخ درخواست، در چه شورایی بررسی و تصویب می‌شود؟
**پاسخ مرجع:** در شورای آموزشی دانشکده بررسی و تصویب می‌شود.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۰ > تبصره ۱
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-012 — factual
**سؤال:** اگر دانشجو در نیم‌سالی هیچ واحدی انتخاب نکند، این وضعیت چگونه تلقی می‌شود؟
**پاسخ مرجع:** به‌عنوان انصراف از تحصیل تلقی می‌شود؛ در صورت عدم پیگیری دانشجو و عدم تعیین تکلیف وضعیت او، در پایان همان نیم‌سال به‌عنوان انصراف از تحصیل اعمال می‌شود.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۰ > تبصره ۴
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-013 — numeric
**سؤال:** دانشجویان پس از ثبت نمره توسط استاد درس، حداکثر ظرف چند روز می‌توانند به نمره خود اعتراض کنند؟
**پاسخ مرجع:** حداکثر ظرف سه روز در سامانه آموزش دانشگاه (گلستان).
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۳ > تبصره ۲
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-014 — numeric
**سؤال:** شهریه افزایش سنوات تحصیلی از چه نیم‌سالی طبق تعرفه هیأت امنا از دانشجویان مشمول آموزش رایگان دریافت می‌شود؟
**پاسخ مرجع:** از نیم‌سال تحصیلی دهم.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۴ > تبصره ۲
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-015 — numeric
**سؤال:** حداقل مدت مجاز برای دانش‌آموختگی در دوره کارشناسی پیوسته چند نیم‌سال تحصیلی است؟
**پاسخ مرجع:** ۶ نیم‌سال تحصیلی.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۴ > تبصره ۴
**پیشنهادی:** degree=`bachelor` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-016 — factual
**سؤال:** درس پروژه کارشناسی در صورت عدم اتمام تا پایان نیم‌سال بعدی چه نمره‌ای می‌گیرد؟
**پاسخ مرجع:** نمره صفر برای آن درس در کارنامه درج می‌شود.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۶ > تبصره ۵
**پیشنهادی:** degree=`bachelor` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-017 — numeric
**سؤال:** دانشجو در شرایط خاص با گذراندن حداکثر چند واحد درسی می‌تواند آن واحدها را در بازه تابستان اخذ کند؟
**پاسخ مرجع:** حداکثر ۸ واحد درسی، با تأیید گروه آموزشی، در شرایطی که دانشجو با گذراندن همان واحدها دانش‌آموخته شود.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۷ > تبصره ۴
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-018 — numeric
**سؤال:** دانشجوی دوره کاردانی ناپیوسته و کارشناسی پیوسته با رعایت سنوات مجاز، حداکثر چند نیم‌سال می‌تواند از مرخصی تحصیلی با احتساب در سنوات استفاده کند؟
**پاسخ مرجع:** در دوره کاردانی و کارشناسی ناپیوسته یک نیم‌سال، و در دوره کارشناسی پیوسته تا دو نیم‌سال.
**شاهد:** `shiveh_nameh_amoozesh.md` → ماده ۱۹
**پیشنهادی:** degree=`bachelor` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-019 — numeric
**سؤال:** وقفه تحصیلی دانشجوی شاهد و ایثارگر به‌دلیل معالجات پزشکی صدمات جنگ حداکثر تا چند نیم‌سال می‌تواند باشد و آیا امکان ادامه تحصیل دارد؟
**پاسخ مرجع:** حداکثر تا میزان ۲ نیم‌سال؛ با تأیید ستاد و پزشک دانشگاه می‌تواند ادامه تحصیل دهد و آن مدت جزو سنوات تحصیلی محسوب نمی‌شود.
**شاهد:** `tashilat_shahed_isarghar.md` → آیین نامه تسهیلات آموزشی ویژه دوره های کاردانی، کارشناسی ناپیوسته و پیوسته > ۱۴ - تبصره الحاقی به ماده ۲۱ :
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-time-020 — factual
**سؤال:** مهلت زمانی اعلام نمرات نهایی دروس و رسیدگی به اعتراض دانشجویان دکتری در هر نیم‌سال توسط چه مرجعی تعیین می‌شود؟
**پاسخ مرجع:** توسط شورای آموزشی دانشگاه تعیین می‌شود.
**شاهد:** `Dastour_Alamal_PhD.md` → ماده ۱۰- اعلام نمره نهایی در یک نیم‌سال تحصیلی > ۱-۱۰
**پیشنهادی:** degree=`doctorate` · time_sensitive=`1` · multi_part=`1` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-001 — numeric
**سؤال:** درس «ریاضی ۱» در برنامه پیشنهادی دروس مشترک چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «| نیمسال اول | ریاضی 1 | ۳ |» · `3_text.md` → نیمسال اول > ریاضی 1
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-002 — numeric
**سؤال:** درس «مدارهای الکتریکی ۱» در چه نیم‌سالی پیشنهاد شده و چند واحد است؟
**پاسخ مرجع:** نیمسال دوم، ۳ واحد
**شاهد:** «| نیمسال دوم | مدارهای الکتریکی 1 | ۳ |» · `3_text.md` → نیمسال دوم > مدارهای الکتریکی 1
**پیشنهادی:** degree=`` · time_sensitive=`1` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-003 — numeric
**سؤال:** پیش‌نیاز درس «معادلات دیفرانسیل» چیست؟
**پاسخ مرجع:** ریاضی ۲
**شاهد:** «| نیمسال دوم | معادلات دیفرانسیل | ۳ | پایه | ریاضی 2 |» · `3_text.md` → نیمسال دوم > معادلات دیفرانسیل
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-004 — numeric
**سؤال:** هم‌نیاز درس «مدارهای الکتریکی ۱» چیست؟
**پاسخ مرجع:** معادلات دیفرانسیل
**شاهد:** «| نیمسال دوم | مدارهای الکتریکی 1 | ۳ | اصلی | فیزیک 2 | معادلات دیفرانسیل |» · `3_text.md` → نیمسال دوم > مدارهای الکتریکی 1
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-005 — numeric
**سؤال:** درس «تربیت بدنی ۱» چند واحد است؟
**پاسخ مرجع:** ۱ واحد
**شاهد:** «| نیمسال دوم | تربیت بدنی 1 | ۱ | عمومی |» · `3_text.md` → نیمسال دوم > تربیت بدنی 1
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-006 — numeric
**سؤال:** درس «الکترونیک ۳» در گرایش الکترونیک چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «| الکترونیک ۳ (۳) |» · `10_text.md` → جدول دروس > الکترونیک ۳
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-007 — numeric
**سؤال:** درس «آز الکترونیک ۳» چند واحد است؟
**پاسخ مرجع:** ۱ واحد
**شاهد:** «| آز الکترونیک ۳ * (۱) |» · `10_text.md` → جدول دروس > آز الکترونیک ۳
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-008 — numeric
**سؤال:** درس «مدارهای مجتمع CMOS» در گرایش الکترونیک چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «| مدارهای مجتمع CMOS (۳) |» · `10_text.md` → جدول دروس > مدارهای مجتمع CMOS
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-009 — numeric
**سؤال:** درس «پروژه» در گرایش الکترونیک چند واحد است؟
**پاسخ مرجع:** ۱ واحد
**شاهد:** «| پروژه (۱) |» · `10_text.md` → جدول دروس > پروژه
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-010 — numeric
**سؤال:** درس «کارآموزی» در گرایش الکترونیک چند واحد است؟
**پاسخ مرجع:** ۲ واحد
**شاهد:** «| کارآموزی (۲) |» · `10_text.md` → جدول دروس > کارآموزی
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-011 — numeric
**سؤال:** جمع واحدهای دروس عمومی در برنامه گرایش سیستم‌های دیجیتال چند واحد است؟
**پاسخ مرجع:** ۲۲ واحد
**شاهد:** «**جمع واحدهای دروس عمومی**: ۲۲» · `11_text.md` → جمع واحدها > دروس عمومی
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-012 — numeric
**سؤال:** جمع واحدهای دروس تخصصی الزامی مشترک در این برنامه چند واحد است؟
**پاسخ مرجع:** ۵۵ واحد
**شاهد:** «**جمع واحدهای دروس تخصصی الزامی (دروس مشترک)**: ۵۵» · `11_text.md` → جمع واحدها > دروس تخصصی الزامی مشترک
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-013 — numeric
**سؤال:** جمع واحدهای دروس تخصصی الزامی مختص هر بسته چند واحد است؟
**پاسخ مرجع:** ۱۵ واحد
**شاهد:** «**جمع واحدهای دروس تخصصی الزامی (مختص هر بسته)**: ۱۵» · `11_text.md` → جمع واحدها > دروس تخصصی الزامی مختص بسته
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-014 — numeric
**سؤال:** جمع واحدهای دروس تخصصی اختیاری چند واحد است؟
**پاسخ مرجع:** ۱۶ واحد
**شاهد:** «**جمع واحدهای دروس تخصصی اختیاری**: ۱۶» · `11_text.md` → جمع واحدها > دروس تخصصی اختیاری
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-015 — numeric
**سؤال:** درس «میدان‌ها و امواج» در گرایش مخابرات چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «میدانها و امواج | ۳» · `14_text.md` → جدول دروس > میدان‌ها و امواج
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-016 — numeric
**سؤال:** درس «مخابرات دیجیتال» چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «مخابرات دیجیتال | ۳» · `14_text.md` → جدول دروس > مخابرات دیجیتال
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-017 — numeric
**سؤال:** درس «آز مخابرات دیجیتال» چند واحد است؟
**پاسخ مرجع:** ۱ واحد
**شاهد:** «آز مخابرات دیجیتال* | ۱» · `14_text.md` → جدول دروس > آز مخابرات دیجیتال
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-018 — numeric
**سؤال:** درس «فیزیولوژی ۱» در گرایش بیوالکتریک چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «فیزیولوژی ۱ (۳)» · `15_text.md` → جدول دروس > فیزیولوژی ۱
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-019 — numeric
**سؤال:** درس «مبانی بیوالکترونیک» چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «مبانی بیوالکترونیک (۳)» · `15_text.md` → جدول دروس > مبانی بیوالکترونیک
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---

### b1v2-table-020 — numeric
**سؤال:** درس «تجهیزات عمومی بیمارستانی» چند واحد است؟
**پاسخ مرجع:** ۳ واحد
**شاهد:** «تجهیزات عمومی بیمارستانی (۳)» · `15_text.md` → جدول دروس > تجهیزات عمومی بیمارستانی
**پیشنهادی:** degree=`` · time_sensitive=`0` · multi_part=`0` · table_based=``

| annotator | degree_final | time_sensitive | multi_part | table_based | notes |
|---|---|---|---|---|---|
| A | | | | | |
| B | | | | | |

---


## فایل‌های آماده

| فایل | کاربرد |
|---|---|
| `annotation_packet_v2_66.md` | همین بسته؛ ۶۶ مورد pending با شاهد و جای label نهایی |
| `annotation_worklist_v2.csv` | worklist کامل ۱۹۲ مورد برای annotator اصلی |
| `annotator_A.csv` / `annotator_B.csv` | نمونهٔ kappa (۵۸ مورد، ۳۰٪) برای دو نفر مستقل |
| `kappa_sample_ids.json` | seed و IDهای نمونهٔ kappa برای بازتولید |

### بعد از پر شدن

```powershell
cd D:\Thesis\kntu-rag-release

# 1) توافق بین دو annotator
python testing\b1_annotation.py kappa --a testing\reports\b1_frozen_test_set_20261209\annotator_A.csv --b testing\reports\b1_frozen_test_set_20261209\annotator_B.csv --column degree_final

# 2) اعتبارسنجی مکانیکی
python testing\b1_annotation.py validate --input testing\reports\b1_frozen_test_set_20261209\gold_qa_b1_v2_candidate.jsonl --out testing\reports\b1_frozen_test_set_20261209\validate_v2_final.json

# 3) فریز نهایی (فقط بعد از kappa)
python testing\b1_annotation.py freeze --input testing\reports\b1_frozen_test_set_20261209\gold_qa_b1_v2_candidate.jsonl --out testing\reports\b1_frozen_test_set_20261209\freeze_v2_final.json --version v2-b1-192-final
```

> `freeze` فعلی `accepted=false` و `kappa=null` دارد؛ تا وقتی CSVها برنگردند
> و kappa ثبت نشود، این وضعیت عمدی است.
