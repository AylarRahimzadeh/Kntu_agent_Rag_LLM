# Gold Dataset — Persian University Regulations RAG Evaluation

دیتاست مرجع (ground truth) برای ارزیابی موتور Advanced Agentic RAG روی ۹ آیین‌نامهٔ آموزشی دانشگاه صنعتی خواجه نصیرالدین طوسی.

## فایل‌ها
- `gold_qa.jsonl` — دیتاست اصلی، هر خط یک رکورد JSON.

## Schema هر رکورد
```json
{
  "id": "q001",
  "question": "متن پرسش (طبیعی، بدون نام آیین‌نامه)",
  "ground_truth_answer": "پاسخ مرجع، صرفاً مستند به متن اسناد",
  "relevant": [
    {"doc": "<filename>.md", "node": "ماده ۲ > تبصره ۱"}
  ],
  "category": "factual | multi_hop | negative | numeric | conditional",
  "lexical_overlap": "high | paraphrase | mixed | none",
  "source": "llm_generated_unverified"
}
```

### توضیح فیلدها
- **`relevant`**: لیستی از جفت‌های `{doc, node}`. این فیلد یکپارچه، relevance را در سطح **گره (node)** و به‌همراه **سند** نگه می‌دارد تا متریک بازیابیِ چندسندی درست محاسبه شود.
  - `node` = مسیر داخلی هدینگ‌های مارک‌داون با جداکنندهٔ ` > `؛ **نام ریشهٔ سند (H1) آورده نمی‌شود** چون `doc` نقش ایزوله‌سازی را دارد.
  - کلمات هدینگ‌ها **عیناً** از متن سند آمده‌اند (بدون نگرانی از نیم‌فاصله/نوع اعداد؛ تطبیق نهایی بر عهدهٔ لایهٔ پیش‌پردازش مشترک harness است).
  - برای پرسش‌های `negative`، این لیست **خالی** است (`[]`).
- **`category`**:
  - `factual` — پرسش مستقیم با یک پاسخ مشخص.
  - `numeric` — پاسخ عددی/کمی (واحد، درصد، نمره، مدت).
  - `multi_hop` — پاسخ نیازمند ترکیب چند گره (در یک یا چند سند).
  - `negative` — پاسخ در کل corpus وجود ندارد (برای سنجش «نمی‌دانم» گفتنِ صادقانه).
  - `conditional` — پرسش کلی که پاسخش به وضعیت کاربر (مقطع/شرایط) بستگی دارد؛ پاسخ مرجع شامل منطق شرطی است (رفتار agentic).
- **`lexical_overlap`**: میزان هم‌پوشانی واژگانیِ پرسش با متن سند (`high` / `paraphrase` / `mixed` / `none`). برای تحلیل منصفانهٔ dense در برابر sparse و جلوگیری از بایاس.

## آمار (نسخهٔ فعلی: ۶۲ پرسش)
| دسته | تعداد |
|------|------|
| factual | ۲۱ |
| numeric | ۲۳ |
| conditional | ۸ |
| multi_hop | ۵ |
| negative | ۵ |
| **جمع** | **۶۲** |

پوشش اسناد (تعداد پرسش‌هایی که حداقل یک گره از آن سند دارند):
`taghir_reshteh_dakheli` ۶ · `aeen_nameh_kahad` ۷ · `dastoorolamal_emtehanat` ۷ · `paziresh_esteedad_derakhshan` ۵ · `tashilat_shahed_isarghar` ۷ · `Dastour_Alamal_PhD` ۱۲ · `elhaghiyeh_phd_pajouhesh_mehvar` ۳ · `shiveh_nameh_dastyar_amoozeshi` ۵ · `shiveh_nameh_amoozesh` ۱۲.

پرسش‌های چندسندی (cross-document): q045 (دو شیوهٔ دکتری)، q061 (تغییر رشته در مقاطع مختلف).

## روش ساخت و راستی‌آزمایی (Provenance)
- **روش هیبریدی:** پرسش‌ها و پاسخ‌ها توسط مدل زبانی (Claude Opus) و مستقیماً از روی متن ۹ سند تولید شده‌اند؛ هر پاسخ به یک span مشخص در متن گره خورده است.
- وضعیت فعلی همهٔ رکوردها: `source: "human_verified"` (پس از بازبینی توسط پژوهشگر).
- توصیه: در صورت هر اصلاح بعدی، تغییرات را از طریق git پیگیری کنید تا تاریخچهٔ بازبینی حفظ شود.
- اصول رعایت‌شده: پاسخ صرفاً از متن (بدون دانش بیرونی)؛ پرسش‌های blind (بدون ذکر نام آیین‌نامه) برای جلوگیری از over-fit؛ توزیع متوازن دسته‌ها و تنوع واژگانی برای بی‌طرفی.

## نکات برای harness ارزیابی
- relevance را در سطح **node** بسنجید، نه chunk؛ هر گرهٔ مرجع را بر اساس `hierarchy_path` به chunk(های) حاوی آن نگاشت کنید. این کار باعث می‌شود ground truth مستقل از استراتژی chunking باقی بماند.
- برای پرسش‌های `negative`، متریک هدف «خودداری از پاسخ» (refusal/abstention) است، نه recall.
- پرسش‌های `conditional` برای ارزیابی لایهٔ agentic مناسب‌اند (آیا سیستم منطق شرطی/پرسش مقطع را مدیریت می‌کند).

## `multiturn_gold.jsonl` / `resolved_multiturn_gold.jsonl` (گام ۲ — ۳۶ گفتگو)
دیتاست مکمل، مخصوص سنجش لایهٔ agentic تحت **تاریخچهٔ واقعی** (نه فقط سوال تنها).
هر رکورد یک گفتگوی دو‌نوبتی است: `history` (نوبت اول واقعی، از همان ۹ سند)، `question`
(پیام پیرو با ارجاع ضمنی/حذف/تغییر موضوع)، `gold_rewrite` (بازنویسیِ مرجعِ انسانی برای
مقایسهٔ کیفی—نه امتیازدهی خودکار)، و `relevant` با همان schema بالا (خالی = پاسخ واقعاً
در سند نیست). دسته‌ها: `coreference`، `topic_pivot`، `cumulative`، `comparative`،
`comparative_negative`، `rewrite_drift_negative`، `negative_followup`. تولید و راستی‌آزمایی:
مشابه `gold_qa.jsonl`، مستقیماً از متن ۹ سند؛ `resolved_multiturn_gold.jsonl` با همان
`NodeResolver` تولید شده (۳۳/۳۳ جفت resolved، صفر مبهم/نامعلوم). هارنس مربوطه:
`backend/agentic_v2/eval_multiturn.py` که به‌جای `history=[]`، تاریخچهٔ واقعی را به
`pipeline.collect_evidence` می‌دهد و برای اولین‌بار فشرده‌سازی + بازیابی دوگانه +
هم‌جوشی لنگرمحور را واقعاً می‌سنجد.

## نسخهٔ توسعه‌یافته — `gold_qa_extended.jsonl` (۱۲۷ پرسش، ۲۳ سند)

این نسخه، بنچمارک ۹ سندی بالا را **دست‌نخورده** نگه می‌دارد و پوشش را به کل پیکرهٔ
پروژه گسترش می‌دهد. فایل اصلی `gold_qa.jsonl`، `resolved_gold.jsonl`،
`gold_qa_500.jsonl` و `multiturn_gold.jsonl` بدون تغییر باقی مانده‌اند.

### پیکرهٔ ارزیابی (`eval_corpus/`)

- ۹ سند هرمی اصلی (همان ۹ سندی که `gold_qa.jsonl` بر آن‌ها ساخته شده) — کپی
  دست‌نخورده، تا ۶۲ پرسش موجود بدون بازنویسی ۱۰۰٪ resolve شوند.
- ۱۴ سند پروژه که نسخهٔ هرمی نداشتند (`2_text`, `3_text`, `4_OCR`, `4_text`,
  `5_OCR`, `6_OCR`, `7_OCR`, `7_text`, `10_text` تا `15_text`) — نسخهٔ ارزیابی
  با عنوان H1 و (در صورت نیاز) هدینگ «ماده/تبصره»؛ فقط برای ارزیابی.
- **هیچ فایلی در `KNTU-Agentic-RAG-Chatbot-main/backend/uploaded_docs/corpus`
  یا کد اپ تغییر نکرده است.** ساخت این پوشه با
  `python evaluation/dataset/build_eval_corpus.py` تکرارپذیر است.

### آمار

| دسته | تعداد (کل ۱۲۷) |
|------|------|
| factual | ۳۱ |
| numeric | ۶۸ |
| conditional | ۱۳ |
| multi_hop | ۷ |
| negative | ۸ |

پوشش: **۲۳ از ۲۳ سند** (۹ سند اصلی + ۱۴ سند پروژه). ۶۵ پرسش جدید پس از
بازبینی پژوهشگر با `source: "human_verified"` ثبت شده‌اند (تنها یک رکورد از
۶۲ پرسش اصلی هنوز `llm_generated_unverified` است و دست‌نخورده مانده).

### تصمیم ۴-الف (۱۴۰۵/۰۸/۲۳)

بنچمارک ۹ سندی قبلی **legacy** می‌ماند و دست‌نخورده است:

- `gold_qa.jsonl` / `resolved_gold.jsonl`
- `gold_qa_500.jsonl` / `resolved_gold_500.jsonl`
- `multiturn_gold.jsonl` / `resolved_multiturn_gold.jsonl`

بنچمارک جدید و رسمی برای ۲۳ سند، `gold_qa_extended.jsonl` است. گسترش ۵۰۰تایی
(۴-ب) و چندنوبتی (۴-پ) تا پس از تثبیت baseline و با فایل‌های نسخه‌دار جداگانه
به تعویق افتاده است. دلیل: در ۱۴ سند جدید، ۹ سند فقط یک گرهٔ جدولی دارند؛
تولید انبوه پرسش روی آن‌ها recall را مصنوعی بالا می‌برد و مقایسه با ۵۰۰ قبلی
را بی‌اعتبار می‌کند.

### فریز و نسخه

- نسخهٔ دیتاست: `v1-extended-127`
- هش ترکیبی ۲۳ سند: در `eval_corpus/MANIFEST.json` (`combined_sha256`)
- هش فایل‌های gold/resolved و آمار کامل: `EXTENDED_MANIFEST.json`
- پس از این فریز، هر تغییر در پیکره یا پرسش‌ها باید نسخه را بالا ببرد.

### فایل‌ها و بازتولید

| فایل | توضیح |
|------|------|
| `gold_qa_extended.jsonl` | ۶۲ پرسش اصلی + ۶۵ پرسش جدید |
| `resolved_gold_extended.jsonl` | همان ۱۲۷ پرسش + `node_id` (۱۴۰/۱۴۰ resolved) |
| `resolved_gold_extended_problems.txt` | گزارش گره‌های حل‌نشده (خالی) |
| `gold_qa_extended_review.md` | بازبینی انسانی: پرسش/پاسخ + متن واقعی گره |
| `build_extended_gold.py` | سازندهٔ فایل‌ها و اعتبارسنجی resolve |
| `EXTENDED_MANIFEST.json` | نسخه، آمار، هش فایل‌ها و تصمیم ۴-الف |

```powershell
cd Agentic-RAG-Edu-main
python evaluation/dataset/build_eval_corpus.py
python evaluation/dataset/build_extended_gold.py
```

`runner.index_corpus` و `Inspector.from_paths` باید به‌جای مسیر قبلی،
`evaluation/dataset/eval_corpus/` را بگیرند.
