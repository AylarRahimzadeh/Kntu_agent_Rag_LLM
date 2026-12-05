# گزارش فاز ۷ — پایگاه دانش v2 و ارزیابی A/B

تاریخ: ۲۰۲۶-۱۲-۰۴  
وضعیت: مسیر local کامل ✅ · مسیر remote ⛔ BLOCKED  
تصمیم: **`phase3-v2` برای rollout پیشنهاد می‌شود؛ production فعلاً روی v1 می‌ماند تا مسیر امن remote آماده شود.**

---

## ۱. خلاصهٔ اجرایی

- `chunks_v2.jsonl` از `kntu_corpus_all.json` ساخته شد: **۱۸۶۱ چانک / ۱۸۲ سند**
  با **همان `chunk_id`های v1** و بدون رکورد جدید یا حذف‌شده.
- متن اصلاح‌شده، `text_original`، `corrections`، `page`های کامل‌تر و
  `cross_refs` ساختاریافته در JSONL نگه داشته شدند.
- `phase3_indexer.py` و `chroma_store.py` برای ذخیرهٔ Metadata جدید گسترش
  یافتند؛ **هیچ فیلد قبلی حذف نشد**.
- `rag_prompt.py` یک header فشردهٔ استنادی گرفت: عنوان، سال، تصویب، ماده،
  تبصره، بند، صفحه، وضعیت، تاریخ اجرا و موضوع. رشد اندازهٔ Prompt فقط
  **۵.۶۳٪** (میانگین **+۲۹ نویسه** در هر چانک) است.
- ایندکس محلی v2 با `build_id=phase3-v2` ساخته شد: **Chroma 1861 / BM25 1861**.
- ارزیابی A/B روی ۳۰ سؤال طلایی: کیفیت بازیابی v2 **بهتر نشد**؛ در حالت
  degree-filter کمی بدتر شد. معیارهای page/citation/leakage برابر ماندند.
- **ارزیابی صفحه‌محور (۲۵ پراب جدید):** بازیابی v1 و v2 دقیقاً یکسان ماند
  (recall@8 chunk = ۸۰٪، MRR = ۰.۳۸۲ در هر دو)، اما `page_accuracy` از
  **۰٪ به ۸۰٪** و `page_presence@8` از **۷٪ به ۵۱٪** رسید. این همان شکاف
  قبلی را پر می‌کند: v2 همان منبع را می‌آورد و صفحهٔ قابل استناد هم دارد.
- طبق قاعدهٔ تصمیم ROADMAP، v2 اکنون در معیار صفحه/استناد **بهتر** است و
  latency local آن بدتر نیست؛ بنابراین برای rollout پیشنهاد می‌شود. اما
  production فعلاً عوض نشد، چون remote در دسترس نیست و `replace_all=true`
  می‌تواند v1 را پاک کند.
- v1 local و همهٔ فایل‌های منبع با checksum اولیه **دست‌نخورده** ماندند.
  وضعیت remote production قابل تأیید مجدد نبود، چون `/health` هم ۴۰۴ می‌دهد.
- Push و latency remote انجام نشد و `BLOCKED` ثبت شد. `backend/.env` URL/key
  دارد، ولی `/health` و `/chunks/status` پاسخ **۴۰۴** می‌دهند؛ URL کهنه است یا
  موتور پشت تونل نیست.

---

## ۲. ورودی‌ها و checksum

| فایل | SHA-256 | وضعیت |
|---|---|---|
| `dataset-audit/kntu_knowledge_base/corpus/kntu_corpus_all.json` | `02e0afdf…84d20b` | بدون تغییر |
| `dataset-audit/knowledge/chunks.jsonl` | `480a565d…b16c17` | بدون تغییر |
| `dataset-audit/knowledge/articles.jsonl` | `0b1e9488…e74064` | بدون تغییر |
| `dataset-audit/knowledge/cross_refs.jsonl` | `d9d04fe4…d5cf1` | بدون تغییر |
| `dataset-audit/knowledge/gold_questions.jsonl` | `034ddb18…c7d11f` | بدون تغییر |
| `dataset-audit/manifest.csv` | `7988465a…df9128` | بدون تغییر |

فایل خروجی اصلی:

| فایل | مقدار |
|---|---|
| `dataset-audit/knowledge_v2/chunks_v2.jsonl` | ۷,۴۱۳,۵۱۱ بایت · ۱۸۶۱ خط |
| SHA-256 | `3ca8343df41afce08667633aa2eb9e93561ff6d51cf6e3cc5a9504ede74ab9e9` |

---

## ۳. ساخت `chunks_v2.jsonl`

اسکریپت: `dataset-audit/phase7_build_chunks_v2.py`

ورودی‌ها:

- `kntu_corpus_all.json` برای متن، ساختار، صفحه، ارجاع و Metadata جدید.
- `knowledge/chunks.jsonl` فقط برای join روی `chunk_id` جهت
  `token_estimate` و `image_url`.

خروجی‌ها:

- `knowledge_v2/chunks_v2.jsonl`
- `knowledge_v2/chunks_v2_stats.json`

### ۳.۱. اسکیمای خروجی

فیلدهای v1 حفظ شدند و این فیلدها اضافه شدند:

`scope`، `applicable_degrees`، `semantic_unit_id`، `article_node_id`،
`prev_id`، `next_id`، `clause_count`، `has_corrections`، `correction_count`،
`source_sha256`، `metadata_status`، `missing_fields`، `dates`،
`text_original`، `corrections`، `vector_text`، `total_parts` واقعی.

- `degree` طوری ساخته شد که معادل v1 باشد: `all → ["all"]` و بقیه
  `applicable_degrees`. این تطابق برای هر ۱۸۶۱ رکورد بررسی شد.
- `text` = متن اصلاح‌شده؛ `text_original` = متن v1.
- `vector_text` export با خروجی `build_vector_text` ایندکسر یکسان بود
  (۰ اختلاف) و دوباره استفاده شد.

### ۳.۲. نتیجهٔ اعتبارسنجی

| بررسی | نتیجه |
|---|---|
| ۱۸۶۱ رکورد / ۱۸۶۱ `chunk_id` یکتا | ✅ |
| مجموعهٔ `chunk_id` برابر v1 | ✅ |
| ۱۸۲ سند | ✅ |
| ۱۲ سند مقرره‌ای / ۳۸۸ چانک | ✅ |
| ۱۷۰ سند غیرمقرره‌ای / ۱۴۷۳ چانک | ✅ |
| `text_original` برابر متن v1 | ✅ ۱۸۶۱/۱۸۶۱ |
| متن خالی / hierarchy خالی | ✅ ۰ |
| `prev_id`/`next_id` معتبر و متقارن | ✅ |
| `degree` برابر v1 | ✅ |
| `clause_count` و `corrections` برابر منبع | ✅ |
| سند حذف‌شده `bachelor-regulation_amendment-001` | ✅ وجود ندارد |
| `token_estimate` join شده | ✅ ۱۸۶۱/۱۸۶۱ |

### ۳.۳. آمار دادهٔ v2

| شاخص | مقدار |
|---|---:|
| چانک با اصلاح | ۱۳۴ |
| کل اصلاح‌ها | ۱۶۹ |
| اصلاح واژه‌ای/عبارتی (بدنه) | ۵۹ مورد در ۴۴ چانک |
| نرمال‌سازی نویسه | ۱۱۰ چانک |
| چانک با صفحه | ۱۰۴۷ (v1: ۳۱۷) |
| چانک با ارجاع متقابل | ۱۰۰ (v1: ۳۹) |
| چانک با `clause_count > 0` | ۱۱ |
| `scope`: common / shared / specific | ۲۸۲ / ۱۹ / ۱۵۶۰ |
| `total_parts > 1` | ۳۲۷ چانک |

**هشدار داده (نه خطای build):** دو گرهٔ
`bachelor-regulation-002:a2:n0` و `bachelor-regulation-002:a8:n0`
هرکدام دو رکورد با `part=1` و `total_parts=1` دارند. این ناسازگاری از منبع
می‌آید و بدون حدس‌زدن قابل اصلاح نیست؛ در `chunks_v2_stats.json` ثبت شده است.

---

## ۴. گسترش Metadata ایندکس

### `serving/phase3_indexer.py`

- `total_parts` از رکورد خوانده می‌شود (fallback = ۱)؛ این مقدار در v1 همیشه ۱
  بود.
- `hierarchy_path` در صورت وجود از export گرفته می‌شود (شامل بخش/تبصره/بند)؛
  برای رکوردهای v1 همان مسیر قدیمی ساخته می‌شود.
- فیلدهای جدید به Metadata اضافه شدند:
  `scope`، `article_node_id`، `semantic_unit_id`، `prev_id`، `next_id`،
  `clause_count`، `has_corrections`، `correction_count`، `source_sha256`،
  `metadata_status`.
- `text_original`، `corrections` و `clauses` کامل **به Chroma نمی‌روند**؛
  فقط `clause_count` و فلگ‌های اصلاح ذخیره می‌شوند.

### `modules/vector_store/chroma_store.py`

`chroma_store` فهرست سفید Metadata دارد؛ بدون این تغییر، فیلدهای جدید در
Chroma ذخیره نمی‌شدند. فیلدهای جدید به `_PHASE3_SCALAR_DEFAULTS` اضافه شدند
بدون تغییر رفتار v1. این فایل در پلن تأییدشده به دامنهٔ تغییرات اضافه شد.

### اندازهٔ Metadata

| سنجه | max | p95 | mean |
|---|---:|---:|---:|
| بدون `vector_text` | ۳,۳۳۲ بایت | ۲,۵۷۶ | ۲,۱۰۹.۸ |
| کامل (شامل `vector_text`) | ۶,۰۲۳ بایت | ۴,۵۵۷ | ۲,۹۸۸.۲ |

معیار «کمتر از ۴KB» برای Metadata جدید برقرار است. مقدار کامل به‌دلیل
`vector_text` است که از v1 هم در Chroma ذخیره می‌شد و برای BM25/reranker لازم
است.

---

## ۵. Prompt فشردهٔ استنادی

فایل: `modules/generation/rag_prompt.py`

Header جدید (فقط فیلدهای موجود):

```text
[سند: <title> | سال: <year> | تصویب: <approval_date> | ماده: <article_no>
 | تبصره: <note_no> | بند: <clause_no> | صفحه: <page>
 | وضعیت: <status> | اجرا: <effective_date> | موضوع: <topic>]
[منبع: <hierarchy_path>]
```

- `status` با برچسب فارسی نمایش داده می‌شود (`current → جاری`).
- `-`، `None` و `0` نمایش داده نمی‌شوند.
- `text_original`، `corrections`، `clauses` و `dates` هرگز خوانده نمی‌شوند.
- `getattr(chunk, "metadata", {})` باعث شد تست‌های قدیمی Prompt که
  `SimpleNamespace` بدون metadata می‌سازند هم پاس شوند (۵ تست قبلاً fail بود).

اندازه‌گیری روی هر ۱۸۶۱ چانک (`knowledge_v2/prompt_audit.json`):

| سنجه | مقدار |
|---|---:|
| میانگین نویسه قبل / بعد | ۵۱۶.۹۷ → ۵۴۶.۱۰ |
| میانگین رشد | +۲۹.۱۳ نویسه |
| p95 رشد | +۴۵ نویسه |
| حداکثر رشد | +۶۲ نویسه |
| رشد نسبی | **۵.۶۳٪** |
| تخمین توکن اضافه (mean) | ۷.۲۸ |
| نشت `text_original`/`corrections`/`clauses`/`dates` | ۰ |

---

## ۶. ایندکس محلی `phase3-v2`

دستور ساخت:

```powershell
.\Agentic-RAG-Edu-main\.venv_phase3\Scripts\python.exe `
  .\dataset-audit\phase3_build_index.py `
  --chunks .\dataset-audit\knowledge_v2\chunks_v2.jsonl `
  --work-dir .\dataset-audit\knowledge_v2\phase3_index `
  --collection persian_rag__phase3_v2_local `
  --build-id phase3-v2
```

| بررسی | نتیجه |
|---|---|
| Chroma | ۱۸۶۱ |
| BM25 | ۱۸۶۱ |
| `build_id=phase3-v2` | ۱۸۶۱ |
| متن اصلاح‌شده در ایندکس | ۱۸۶۱/۱۸۶۱ برابر JSONL |
| Metadata جدید روی همهٔ ردیف‌ها | ✅ |
| چانک اصلاح‌شده `all-regulation-001:a13:n2` | صفحه ۵، ۱ اصلاح، متن اصلاح‌شده |
| جستجوی «ماده ۴۳» با فیلتر master | رتبه ۲ |
| جستجوی «ماده ۴۳» با فیلتر bachelor | رتبه ۲ |
| v1 Chroma / `build_id=phase3-v1` (local) | ۱۸۶۱ / ۱۸۶۱ (دست‌نخورده) |

خروجی ماشینی: `knowledge_v2/index_verification.json` — ۱۸ بررسی، ۰ خطا.

> نکته: عبارت بلندتر «ماده ۴۳ شیوه نامه اجرایی آموزش» با فیلتر bachelor
> ماده ۴۳ را در top-8 نمی‌آورد؛ این حساسیت به phrasing از قبل وجود دارد و
> با پرس‌وجوی دقیق ROADMAP («ماده ۴۳») رفتار v1 و v2 یکسان است.

---

## ۷. ارزیابی A/B

### ۷.۱. بدون فیلتر مقطع (۳۰ سؤال)

| متریک | v1 | v2 | تغییر |
|---|---:|---:|---:|
| recall@1 | 3.3% | 3.3% | 0 |
| recall@3 | 56.7% | 56.7% | 0 |
| recall@5 | 80.0% | 80.0% | 0 |
| recall@8 | 86.7% | 86.7% | 0 |
| MRR | 0.361 | 0.367 | **+0.006** |
| citation_precision | 30.8% | 30.8% | 0 |
| degree_leakage | 31.2% | 31.7% | **+0.4pp (بدتر)** |
| page_accuracy | 100% | 100% | 0 |
| context_recall@8 (graph) | 90.0% | 90.0% | 0 |

### ۷.۲. با فیلتر مقطع (۳۰ سؤال)

| متریک | v1 | v2 | تغییر |
|---|---:|---:|---:|
| recall@1 | 13.3% | 10.0% | **−3.3pp** |
| recall@3 | 50.0% | 50.0% | 0 |
| recall@5 | 80.0% | 80.0% | 0 |
| recall@8 | 90.0% | 90.0% | 0 |
| MRR | 0.397 | 0.375 | **−0.022** |
| citation_precision | 35.0% | 35.0% | 0 |
| degree_leakage | 0% | 0% | 0 |
| page_accuracy | 100% | 100% | 0 |

### ۷.۳. Latency محلی (retrieval-only، ۳۰ سؤال، degree-filtered)

| سنجه | v1 | v2 | تغییر |
|---|---:|---:|---:|
| p50 | ۲۱۴.۴ ms | ۱۵۲.۸ ms | −۲۸.۷٪ |
| p95 | ۳۷۲.۰ ms | ۲۰۹.۴ ms | −۴۳.۷٪ |
| mean | ۲۲۲.۶ ms | ۱۴۹.۵ ms | −۳۲.۸٪ |
| خطا | ۰ | ۰ | ۰ |
| میانگین منابع | ۸ | ۸ | ۰ |

این عدد latency **محلی و تک‌اجرایی** است، نه remote و نه benchmark کنترل‌شده؛
برای تصمیم‌گیری فقط نشان می‌دهد v2 بدتر نیست.

### ۷.۴. تفسیر

- کیفیت بازیابی v2 روی مجموعهٔ طلایی بهبود معنادار ندارد؛ در حالت
  degree-filter، `recall@1` و `MRR` کمی پایین‌ترند. علت محتمل، تغییر
  embedding ۱۳۴ چانک اصلاح‌شده و جابه‌جایی رتبه‌هاست.
- `page_accuracy` برای هر دو ۱۰۰٪ است، ولی این معیار فقط ۱۵ سؤال دارد و
  هر ۱۵ صفحه در v1 هم موجود بوده‌اند. بنابراین بهبود پوشش صفحه
  (۳۱۷ → ۱۰۴۷ چانک) در این مجموعهٔ طلایی دیده نمی‌شود.
- `citation_precision` و `degree_leakage` در حالت filtered برابرند.
- ارزش واقعی v2 در **دسترس‌پذیری Metadata** است: صفحه برای ۱۰۴۷ چانک،
  ارجاع ساختاریافته برای ۱۰۰ چانک، متن اصلاح‌شده برای ۱۳۴ چانک، و header
  استنادی غنی‌تر در Prompt. مجموعهٔ طلایی فعلی این قابلیت‌ها را نمی‌سنجد.

### ۷.۵. Remote — چرا BLOCKED است؟

- `backend/.env` شامل URL و API key است و `phase3_push_remote.py` آن را از
  `config` می‌خواند.
- `GET /health`، `/chunks/status?build_id=phase3-v1` و `phase3-v2` هر سه
  **404** برمی‌گردانند (HTML خود ngrok). یعنی URL کهنه است یا سرویس موتور پشت
  این تونل نیست؛ صرفاً overlay فاز ۳ نیست.
- علاوه بر این، `POST /chunks` با `replace_all=true` در ایندکسر فعلی
  `store.reset()` را صدا می‌زند و **کل collection** را پاک می‌کند؛ نه فقط
  ردیف‌های یک `build_id`. بنابراین push نسخهٔ v2 با endpoint فعلی می‌تواند
  v1 را از بین ببرد و همزیستی v1/v2 برای A/B remote ممکن نیست.
- تا آماده‌شدن overlay/collection جدا برای v2، هیچ push انجام نمی‌شود.

### ۷.۶. ارزیابی صفحه‌محور — ۲۵ پراب جدید

برای سنجش همان چیزی که مجموعهٔ ۳۰ سؤالی نمی‌سنجید،
`knowledge_v2/gold_questions_page.jsonl` ساخته شد:

- ۲۵ پراب دستی از چانک‌هایی که در v1 `page=NULL` داشتند و در v2 صفحه دارند.
- متن این چانک‌ها اصلاح نشده است؛ بنابراین v1 و v2 دقیقاً یک متن را می‌بینند.
- معیار hit در سطح **همان `chunk_id`** است، نه سطح ماده.
- توزیع: ۴ regulation، ۵ curriculum، ۶ syllabus، ۸ guide، ۱ calendar،
  ۱ instruction؛ صفحه‌ها شامل ۱، ۲، ۳، ۴، ۲۱ و ۷۰.
- اعتبارسنجی طلایی v2: **۲۵/۲۵ پاس**؛ اعتبارسنجی v1 به‌طور طبیعی برای هر ۲۵
  پراب «صفحه پیدا نشد» می‌دهد (چون صفحه در v1 وجود ندارد).

| متریک | v1 | v2 | تغییر |
|---|---:|---:|---:|
| recall@1 (chunk) | 12.0% | 12.0% | 0 |
| recall@3 (chunk) | 64.0% | 64.0% | 0 |
| recall@5 (chunk) | 68.0% | 68.0% | 0 |
| recall@8 (chunk) | 80.0% | 80.0% | 0 |
| MRR (chunk) | 0.382 | 0.382 | 0 |
| page_accuracy | **0.0%** | **80.0%** | **+80.0pp** |
| page_presence@8 | **7.0%** | **51.0%** | **+44.0pp** |
| citation_precision | 28.0% | 28.0% | 0 |
| degree_leakage | 0% | 0% | 0 |

بدون فیلتر مقطع هم نتیجه پایدار است: `page_accuracy` از ۰٪ به ۷۶٪ و
`page_presence@8` از ۵٪ به ۴۷.۵٪، در حالی که recall/MRR هر دو نسخه یکسان
است. ۵ پراب در هر دو نسخه در top-8 نیامدند (۵/۲۵)؛ این شکست مشترک است و
تفاوت صفحه را مخدوش نمی‌کند.

خروجی‌ها:

- `dataset-audit/phase7_page_eval.md` (با فیلتر مقطع)
- `dataset-audit/phase7_page_eval.json`
- `dataset-audit/phase7_page_eval_nofilter.md`
- `dataset-audit/phase7_page_eval_nofilter.json`
- `dataset-audit/knowledge_v2/gold_questions_page.jsonl`
- `dataset-audit/knowledge_v2/gold_questions_page_stats.json`

---

## ۸. تصمیم

طبق معیار ROADMAP:

- در مجموعهٔ ۳۰ سؤالی استاندارد، کیفیت بازیابی v2 **mixed/neutral** است.
- در مجموعهٔ ۲۵ پراب صفحه‌محور، v2 در **صفحه/استناد بهتر** است:
  `page_accuracy` ۰٪ → ۸۰٪ و `page_presence@8` ۷٪ → ۵۱٪، با بازیابی
  کاملاً یکسان.
- latency local v2 بدتر نیست.
- بنابراین طبق قاعدهٔ «بهتر در استناد/صفحه و latency نه‌بدتر»، **v2
  پیشنهاد می‌شود**.

**تصمیم:** `phase3-v2` کاندید رسمی rollout است. با این حال production فعلاً
روی `phase3-v1` می‌ماند، چون:

1. remote (`/health` و `/chunks/status`) پاسخ ۴۰۴ می‌دهد و قابل تأیید نیست.
2. `replace_all=true` در endpoint فعلی کل collection را reset می‌کند و
   می‌تواند v1 را از بین ببرد؛ مسیر امنِ collection جدا برای v2 وجود ندارد.
3. A/B remote و تأیید نهایی انجام نشده است.

هیچ متغیر محیطی، `build_id` یا ایندکس production تغییر نکرد. قدم بعدی:
آماده‌سازی collection/endpoint جدا برای v2، سپس push، latency remote و
تأیید نهایی.

---

## ۹. Rollback

هیچ سوییچی انجام نشده، بنابراین rollback فوری لازم نیست. اگر در آینده v2
فعال شد:

1. `RAG_PHASE3_CHUNKS` را به `dataset-audit/knowledge/chunks.jsonl` برگردان.
2. `build_id=phase3-v1` را دوباره بررسی کن.
3. Kaggle را restart کن.
4. `/chunks/status?build_id=phase3-v1` باید `phase3_count=1861` و
   `bm25_count=1861` بدهد.

---

## ۱۰. عدم رگرسیون

| بررسی | نتیجه |
|---|---|
| `verify_dataset.py` | ✅ EXIT 0 |
| `verify_outline_docs.py` | ✅ EXIT 0، problems=0 |
| `phase3_verify.py` | ✅ ۲۴ بررسی PASS، ۰ FAIL |
| `verify_knowledge_base.py` | ✅ ۵۷,۴۹۶ بررسی، ۰ FAIL |
| تست‌های engine (prompt/indexer/chroma/generation) | ✅ ۳۵ passed |
| تست‌های backend (degree filter/prompts) | ✅ ۱۳ passed |
| v1 Chroma/BM25 (local) | ✅ ۱۸۶۱/۱۸۶۱ |
| v1 remote | ⛔ قابل تأیید نبود (`/health` 404) |
| checksum منابع | ✅ همه بدون تغییر |

---

## ۱۱. فایل‌ها

### جدید

- `dataset-audit/phase7_build_chunks_v2.py`
- `dataset-audit/knowledge_v2/chunks_v2.jsonl`
- `dataset-audit/knowledge_v2/chunks_v2_stats.json`
- `dataset-audit/knowledge_v2/prompt_audit.json`
- `dataset-audit/knowledge_v2/index_verification.json`
- `dataset-audit/knowledge_v2/phase3_index/`
- `dataset-audit/phase7_prompt_audit.py`
- `dataset-audit/phase7_verify_v2.py`
- `dataset-audit/phase7_latency_eval.py`
- `dataset-audit/phase7_eval_v1.md` / `phase7_eval_v2.md`
- `dataset-audit/phase7_eval_v1_degree.md` / `phase7_eval_v2_degree.md`
- `dataset-audit/phase7_latency_v1.json` / `phase7_latency_v2.json`
- `dataset-audit/phase7_build_page_gold.py`
- `dataset-audit/phase7_page_eval.py`
- `dataset-audit/knowledge_v2/gold_questions_page.jsonl`
- `dataset-audit/knowledge_v2/gold_questions_page_stats.json`
- `dataset-audit/phase7_page_eval.md` / `phase7_page_eval.json`
- `dataset-audit/phase7_page_eval_nofilter.md` / `phase7_page_eval_nofilter.json`
- `project-audit/phase7_v2_rag/PREFLIGHT_PHASE7.md`
- `project-audit/phase7_v2_rag/PHASE7_REPORT.md`
- the phase-7 handoff (archived; not included)

### تغییرکرده

- `Agentic-RAG-Edu-main/serving/phase3_indexer.py`
- `Agentic-RAG-Edu-main/modules/vector_store/chroma_store.py`
- `Agentic-RAG-Edu-main/modules/generation/rag_prompt.py`
- `Agentic-RAG-Edu-main/tests/test_phase3_indexing.py`
- `Agentic-RAG-Edu-main/tests/test_rag_prompt.py`
- `project-audit/phase7_v2_rag/ROADMAP.md`

### دست‌نخورده

`phase3-v1`، `manifest.csv`، `knowledge/chunks.jsonl`،
`knowledge/articles.jsonl`، `knowledge/cross_refs.jsonl`،
`final_database/`، `final_database_md/`.

---

## ۱۲. ریسک‌ها و شکاف‌ها

| مورد | وضعیت | توضیح |
|---|---|---|
| Remote push/latency | ⛔ BLOCKED | `/health` و `/chunks/status` پاسخ ۴۰۴ می‌دهند؛ URL کهنه یا موتور پشت تونل نیست. `replace_all=true` هم کل collection را reset می‌کند و v1 را تهدید می‌کند. |
| ۲ گرهٔ multipart ناسازگار | ⚠️ warning | `part=1, total_parts=1` برای دو رکورد تکراری؛ از منبع، بدون حدس اصلاح نشد. |
| مجموعهٔ طلایی ۳۰ سؤالی | ℹ️ neutral | برای سنجش صفحه مناسب نیست (۱۵ سؤال صفحه، همه از قبل در v1 صفحه داشتند). این شکاف با ۲۵ پراب جدید پوشش داده شد. |
| ۲۵ پراب صفحه‌محور | ✅ نتیجه | ۵/۲۵ پراب در هر دو نسخه در top-8 نیامدند (شکست مشترک)؛ page_accuracy v2 = ۸۰٪ در برابر v1 = ۰٪. |
| حساسیت به phrasing | ⚠️ مشاهده | «ماده ۴۳» دقیقاً مطابق ROADMAP پاس می‌شود؛ عبارت بلندتر با فیلتر bachelor رتبه را جابه‌جا می‌کند. |
| کارت‌های منبع remote | ℹ️ شکاف | `/search` فعلی فیلدهای جدید (`scope`، `clause_count`، ...) را برنمی‌گرداند؛ Prompt سمت سرور از آن‌ها استفاده می‌کند. |
| اندازهٔ Metadata کامل | ℹ️ توضیح | max ۶KB با `vector_text`؛ بدون آن ۳.۳KB و زیر ۴KB. |

---

## ۱۳. دستورهای بازتولید

```powershell
cd D:\Thesis\final_match
$env:PYTHONIOENCODING='utf-8'
$py = ".\Agentic-RAG-Edu-main\.venv_phase3\Scripts\python.exe"

& $py .\dataset-audit\phase7_build_chunks_v2.py
& $py .\dataset-audit\phase7_prompt_audit.py
& $py .\dataset-audit\phase3_build_index.py `
  --chunks .\dataset-audit\knowledge_v2\chunks_v2.jsonl `
  --work-dir .\dataset-audit\knowledge_v2\phase3_index `
  --collection persian_rag__phase3_v2_local `
  --build-id phase3-v2
& $py .\dataset-audit\phase7_verify_v2.py
& $py .\dataset-audit\phase4_eval.py `
  --chunks .\dataset-audit\knowledge_v2\chunks_v2.jsonl `
  --work-dir .\dataset-audit\knowledge_v2\phase3_index `
  --collection persian_rag__phase3_v2_local `
  --output .\dataset-audit\phase7_eval_v2.md

# صفحه/استناد
& $py .\dataset-audit\phase7_build_page_gold.py
& $py .\dataset-audit\phase7_page_eval.py
& $py .\dataset-audit\phase7_page_eval.py --no-degree-filter `
  --output .\dataset-audit\phase7_page_eval_nofilter.md `
  --json .\dataset-audit\phase7_page_eval_nofilter.json
```

اجرای remote (فقط بعد از deploy/restart overlay و آماده‌شدن collection جدا):

```powershell
$env:RAG_REMOTE_URL = "https://..."
$env:RAG_REMOTE_API_KEY = "..."
& $py .\dataset-audit\phase7_latency_eval.py `
  --mode remote --label v2 --build-id phase3-v2
```

> ⚠️ `phase3_push_remote.py` اولین batch را با `replace_all=true` می‌فرستد و
> ایندکسر فعلی در این حالت کل collection را reset می‌کند. تا زمانی که
> collection/endpoint جدا برای v2 وجود ندارد، push نکن؛ وگرنه v1 از بین می‌رود.
