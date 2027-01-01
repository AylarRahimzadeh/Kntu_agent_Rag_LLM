# گزارش بهینه‌سازی سرعت پاسخ‌دهی — Adaptive Rerank Budget + ONNX/int8 Reranker

**تاریخ اجرا:** ۲۰۲۶-۱۲-۳۱ / ۲۰۲۷-۰۱-۰۱ روی سرور CPU (`185.194.188.29`)  
**محدوده:** فقط مسیر بازیابی/ررنک؛ چانک‌ها (۴۰۴۰)، embedding (ParsBERT)، reranker model
(`safora/reranker-xlm-roberta-large`)، پرامپت‌ها، `LLM_REASONING_EFFORT=none` و
`CITATION_VERIFIER_MODE=off` بدون تغییر ماندند. reindex انجام نشد.

## ۱) تغییرات

### الف) Adaptive Rerank Budget (بک‌اند)
- `backend/services/query_router.py`: کلاسیفایر قطعی `classify_rerank_complexity(question, history)`
  با برچسب‌های `simple` / `normal` / `complex` (بدون LLM؛ محافظه‌کارانه: هر سیگنال
  جدول/چندبخشی/مقایسه/شرط/چندمرحله‌ای/عددی چندمرحله‌ای/طولانی → `complex`) و
  `classify_history_dependency` برای تفکیک follow-up خودکفا از وابسته.
- `backend/agentic_v2/pipeline.py`: اعمال بودجه در `collect_evidence`،
  `_node_aware_single_evidence` و مسیر dual-arm:
  - `simple`: ۸ کاندید، ۱ کوئری
  - `normal`: ۱۲ کاندید، ۱ کوئری
  - `complex/table/multi-part`: ۲۰ کاندید، ۱ کوئری
  - follow-up خودکفا: یک بازو، ۱ کوئری، ۹ کاندید (بدون `_condense`)
  - follow-up وابسته: dual-arm با سقف ۸+۸ (حداکثر ۱۶ کاندید) و حفظ ۲ کوئری anchored
  - router C4 (`empty/social/out_of_scope/no_source`) مثل قبل بدون rerank
  - telemetry در `retrieval_meta` و لاگ `observability.log_stage("rerank", ...)`:
    `complexity`, `complexity_reasons`, `table_intent`, `history_dependency`,
    `rerank_pool`, `rerank_queries`, `rerank_ms`, `rerank_status`, `rerank_budget`
  - دو‌مرحله‌ای اختیاری پشت فلگ `ADAPTIVE_RERANK_TWO_STAGE_ENABLED` پیاده‌سازی شد
    (پیش‌فرض خاموش؛ در سرور هم خاموش است).
- `backend/config.py` و `.env.example`: افزودن فلگ‌های env و امکان rollback سریع.

### ب) ONNX/int8 Reranker (موتور)
- `Agentic-RAG-Edu-main/modules/retrieval/cross_encoder_reranker.py`: backend اختیاری
  `onnx_int8` با `RERANK_BACKEND=onnx_int8` و `RERANK_ONNX_DIR=...`؛ در نبود/خطای
  مدل/سشن/توکنایزر یا خطای زمان اجرا به PyTorch/Sentence-Transformers برمی‌گردد.
  خروجی logits با همان sigmoid مدل تک‌برچسبی به احتمال `[0,1]` تبدیل می‌شود تا
  `_display_score` و رتبه‌بندی هم‌مقیاس بمانند. `max_length=512` و batch قابل تنظیم
  رعایت می‌شود؛ در مسیر ONNX جفت‌ها قبل از batching بر اساس طول مرتب می‌شوند تا
  padding هدر نرود (`RERANK_BATCH_SIZE=2` روی سرور).
- `Agentic-RAG-Edu-main/serving/engine_manager.py`: افزودن `reranker_backend` به
  `/health` و `backend` به پاسخ `/rerank`.
- مدل: `/opt/kntu/models/safora-reranker-xlm-roberta-large-int8/` شامل
  `model_int8.onnx` (~۱٫۳۳GB، self-contained) + توکنایزر محلی؛ ساخته‌شده از کش
  `/var/lib/kntu/hf` با `torch.onnx.export` (opset 17) و
  `onnxruntime.quantization.quantize_dynamic(..., QInt8, MatMul)`.
- وابستگی‌ها: `onnxruntime 1.32.0` از قبل نصب بود؛ برای export/quantize فقط
  `onnx==1.17.0` و `ml_dtypes==0.5.4` به venv موتور اضافه شدند (مسیر serving
  فقط `onnxruntime` را import می‌کند). pinهای قبلی و `tqdm` دست نخوردند.

## ۲) A/B کیفیت روی ۱۶۷ سؤال B1 + ۲۰ جدولی

روش: استخرهای top-40 کش‌شدهٔ Phase 2 + امتیازهای torch کش‌شده + امتیازهای ONNX
جمع‌آوری‌شده از همان مدل/پساژها (۱۴۷ سؤال مثبت، شامل ۲۰ سؤال table-20) و همان
قاعدهٔ انتخاب production (`node_rerank.rank_sources`, alpha=0.05, path dedup, top-10).
فایل‌ها: [`AB_REPORT.md`](./AB_REPORT.md)، [`ab_summary.json`](./ab_summary.json)،
[`onnx_scores.jsonl`](./onnx_scores.jsonl).

| حالت | میانگین pool | doc@4 | strict@4 | alias@4 | doc@10 | strict@10 | alias@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed pool=12 (فعلی) | 12.0 | 0.8912 | 0.5374 | 0.7755 | 0.8980 | 0.5442 | 0.7891 |
| adaptive (torch) | 18.5 | 0.9184 | 0.5442 | 0.8231 | 0.9320 | 0.5714 | 0.8435 |
| adaptive + ONNX | 18.5 | 0.9184 | 0.5510 | 0.8163 | 0.9320 | 0.5714 | 0.8435 |

- delta نسبت به fixed برای adaptive+ONNX: `doc@4 +2.72pp`, `strict@4 +1.36pp`,
  `alias@4 +4.08pp`, `doc@10 +3.4pp`, `strict@10 +2.72pp`, `alias@10 +5.44pp`.
- table-20: `doc@4 0.75→0.85`, `alias@4 0.75→0.85`, `doc@10 0.75→0.90`,
  `alias@10 0.75→0.90` (در adaptive و adaptive+ONNX یکسان).
- توزیع پیچیدگی روی ۱۴۷ مثبت: simple=3، normal=23، complex=121 (B1 عمدتاً
  چندبخشی/شرطی/جدولی است؛ برای سؤال‌های سادهٔ واقعی pool=8 اعمال می‌شود).
- همبستگی امتیاز ONNX/int8 با torch روی همین ۱۴۷ سؤال: میانگین Pearson
  `0.9849` (میانه `0.9909`)، میانگین Spearman `0.9615` (میانه `0.972`)،
  top-1 agreement `0.9048`، MAE `0.025`.

### A/B سناریوهای چندنوبتی (۱۲ سناریوی متنوع از gold)
فایل: [`multiturn_ab12.json`](./multiturn_ab12.json) — ۱۲ سناریو (coreference،
topic_pivot، cumulative، comparative؛ ۳ مورد از هر دسته) روی موتور ONNX.

| حالت | doc_hit@4 | strict@4 | alias@4 | میانگین زمان بازیابی |
| :--- | ---: | ---: | ---: | ---: |
| fixed pool=12 (dual 12+12) | 0.9167 | 0.4167 | 0.7500 | 20.16s |
| adaptive+ONNX (dual 8+8) | 0.9167 | 0.4167 | 0.6667 | 12.70s |

یک مورد (`mt003`) از alias@4 جا افتاد (۱ از ۱۲؛ افت ۸٫۳pp در نمونهٔ کوچک) در
حالی که doc/strict ثابت ماندند. تست کاهش بودجه به ۶+۶ روی همین ۱۲ سناریو افت
بیشتری داد (`doc_hit 0.667→0.583`, `alias 0.417→0.333`)؛ بنابراین بودجهٔ
۸+۸ (سقف مجاز تسک) حفظ شد تا کیفیت فدای چند ثانیه نشود.

## ۳) کارایی ONNX روی `/rerank` (CPU 4 threads)

بنچمارک endpoint با ۶۰ چانک واقعی (passageهای ۱۲۰۰ کاراکتری):

| pairs | PyTorch قبل | ONNX/int8 بعد | سرعت |
| ---: | ---: | ---: | ---: |
| 12 (۱ کوئری × ۱۲) | 4.94s | 0.90s | ~5.5× |
| 24 (۱ کوئری × ۲۴) | 24.59s | 4.57s | ~5.4× |
| 48 (۲ کوئری × ۲۴) | 50.03s | 9.16s | ~5.5× |
| 32 (۲ کوئری × ۱۶) | 18.08s | 3.92s | ~4.6× |

## ۴) زمان پاسخ زنده قبل/بعد

قبل (سرور فعلی، fixed pool=12، rerank با PyTorch؛ اجرای زنده روی دامنه):

| سناریو | قبل | بعد (adaptive+ONNX) |
| :--- | ---: | ---: |
| تکی ساده («معدل ورود به دوره کهاد چقدره؟») | 11.96s | **5.20–7.25s** |
| تکی پیچیده/جدولی («جمع واحدهای ... سیستم‌های دیجیتال») | 9.30s | **8.66–13.43s** |
| ادامه‌دار ساده/خودکفا | 17.53s | **5.22–6.18s** |
| ادامه‌دار وابسته («شرایطش چیه؟») | 116.27s | **16.7–21.2s** |

فایل نتایج زنده: [`live_after.json`](./live_after.json). زمان ادامه‌دار وابسته
با وجود کاهش ~۶ برابر نسبت به baseline، به‌دلیل حفظ ۸+۸ کاندید و ۲ کوئری
anchored و نوسان LLM کمی بالاتر از سقف هدف ۱۶s است؛ کاهش به ۶+۶ کیفیت
multi-turn را پایین آورد و انجام نشد.

## ۵) Smoke و کیفیت زنده

- `GET /health` موتور: `indexed_chunks=4040`, `phase3_chunks=4040`,
  `bm25_chunks=4040`, `device=cpu`,
  `embedding_model=HooshvareLab/bert-fa-base-uncased`,
  `reranker_model=safora/reranker-xlm-roberta-large`,
  `reranker_backend=onnx_int8` — [`health_after.json`](./health_after.json)
- `GET /readyz` بک‌اند: `200`, `status=ready` — [`readyz_after.json`](./readyz_after.json)
- `GET /` دامنه: `200`؛ سرویس‌ها `kntu-engine`, `kntu-backend`, `nginx` همه active.
- پرسش «معدل ورود به دوره کهاد چقدره؟»: `mock=false`, `decision=answer`,
  منبع `bachelor-regulation-004` (آیین‌نامه دوره کهاد > ماده ۴)، پاسخ «بالاتر از ۱۴»
  با ارجاع `[1]`.
- چند پرسش زندهٔ دیگر: جدول «درس الکترونیک ۳ ... چند واحد است؟» → «۳ واحد» با
  ارجاع؛ پرسش شرطی غیبت کلاسی → پاسخ با ارجاع؛ پرسش منفی کهاد → پاسخ بدون
  ارجاع جعلی/محتاطانه. (پرسش «ریاضی ۱» در یک تست اولیه با وجود بازیابی سند
  مرتبط توسط مدل امتناع شد؛ این رفتار مدل است و سنجه‌های بازیابی table-20 در
  A/B بهبود یافته‌اند.)

## ۶) تست بار کوچک ۱/۲/۴ هم‌زمان

فایل: [`load_small.json`](./load_small.json) — سؤال‌های متفاوت، همه `200` و `mock=false`.

| هم‌زمانی | زمان کل دیوار | زمان تک‌درخواست‌ها |
| ---: | ---: | :--- |
| 1 | 4.82s | 4.82s |
| 2 | 7.20s | 5.25s, 7.20s |
| 4 | 16.28s | 5.96s, 10.91s, 16.27s, 15.65s |

**ظرفیت به‌روزشده:** با ۴ هسته و `CHAT_MAX_CONCURRENCY=4`، در عمل ۴ درخواست
هم‌زمان با سؤال‌های متفاوت در ~۱۶ ثانیه کامل می‌شوند (قبل از بهینه‌سازی فقط
۲–۳ کاربر فعال با زمان خوب پوشش داده می‌شد). برآورد جدید: **~۶–۸ کاربر فعال**
(۱ سؤال در دقیقه)، با ۲ درخواست هم‌زمان ~۷ ثانیه و ۴ درخواست هم‌زمان ~۱۶ ثانیه.

## ۷) تست‌ها

- بک‌اند (با `NODE_AWARE_RETRIEVAL=0`): `667 passed` (شامل ۱۰ تست جدید
  `tests/test_adaptive_rerank.py`).
- `testing/tests`: `53 passed`.
- موتور: تست‌های `test_cross_encoder_onnx_backend.py` (۳ تست)،
  `test_reranker_score.py`، `test_engine_rerank_flag.py` — همه pass.
- snapshot پرامپت‌ها: هر دو check بدون تغییر OK (پرامپت تغییر نکرد).

## ۸) Rollback

```bash
# خاموش کردن Adaptive Rerank (بازگشت به pool ثابت ۱۲):
sed -i 's/^ADAPTIVE_RERANK_ENABLED=.*/ADAPTIVE_RERANK_ENABLED=0/' /etc/kntu/backend.env
systemctl restart kntu-backend

# برگشت ررنکر به PyTorch:
sed -i 's/^RERANK_BACKEND=.*/RERANK_BACKEND=torch/' /etc/kntu/engine.env
systemctl restart kntu-engine
```

بکاپ کامل فایل‌های کد و env قبل از تغییرات:
`/opt/kntu/backups/adaptive_onnx_20261231/` (روی سرور). مدل ONNX می‌تواند روی
دیسک بماند چون در حالت `torch` استفاده نمی‌شود؛ reindex لازم نیست.

## ۹) env نهایی سرور (فقط کلیدهای جدید؛ بدون مقدار حساس)

- `/etc/kntu/backend.env` (permission `600`):
  `ADAPTIVE_RERANK_ENABLED=1`, `RERANK_SIMPLE_POOL_K=8`, `RERANK_NORMAL_POOL_K=12`,
  `RERANK_COMPLEX_POOL_K=20`, `RERANK_DUAL_MAX_PER_ARM=8`,
  `RERANK_FOLLOWUP_SELF_POOL_K=9`, `ADAPTIVE_RERANK_TWO_STAGE_ENABLED=0`,
  `LLM_REASONING_EFFORT=none` و `CITATION_VERIFIER_MODE=off` حفظ شدند.
- `/etc/kntu/engine.env` (permission `600`):
  `RERANK_BACKEND=onnx_int8`,
  `RERANK_ONNX_DIR=/opt/kntu/models/safora-reranker-xlm-roberta-large-int8`,
  `RERANK_ONNX_MODEL=safora/reranker-xlm-roberta-large`,
  `RERANK_ONNX_INTRA_OP_THREADS=4`, `RERANK_ONNX_INTER_OP_THREADS=1`,
  `RERANK_BATCH_SIZE=2`.

## ۱۰) نمودارهای زمان پاسخ به تفکیک نوع سوال (کل ۱۶۷ پرسش B1)

داده‌های اندازه‌گیری زندهٔ کامل روی **هر ۱۶۷ پرسش مجموعهٔ B1** (۱۴۷ مثبت +
۲۰ منفی؛ ۱۶۷/۱۶۷ پاسخ `status=200` و `mock=false`؛ تصمیم‌ها: ۱۵۱ `answer`
و ۱۶ `decline`؛ میانهٔ کل ۹٫۳۷s): [`b1_167_live.json`](./b1_167_live.json) و
[`b1_167_questions.jsonl`](./b1_167_questions.jsonl). خلاصه بر حسب نوع سوال:

| نوع سوال | n | زمان زنده (میانه) | زمان زنده (میانگین) | rerank (میانگین) |
| :--- | ---: | ---: | ---: | ---: |
| واقعیت‌محور (factual) | 29 | 9.20s | 9.59s | 4.90s |
| عددی (numeric، غیرجدولی) | 68 | 8.68s | 9.14s | 4.44s |
| شرطی (conditional) | 10 | 10.04s | 11.04s | 5.31s |
| چندمرحله‌ای (multi-hop) | 20 | 12.16s | 13.31s | 6.69s |
| جدولی (table-20) | 20 | 7.62s | 7.50s | 4.29s |
| منفی / خارج از شواهد | 20 | 10.67s | 10.75s | 5.21s |

نکتهٔ روش‌شناختی: فایل کوچک‌تر [`response_time_by_type.json`](./response_time_by_type.json)
(۳ پرسش از هر نوع) فقط برای تفکیک مستقیم زمان بازیابی/rerank در بخش ۱۱
نگه داشته شده و مبنای نتیجه‌گیری کلی نیست؛ نمودارهای ۶-۹ و ۶-۱۰ با دادهٔ کامل
۱۶۷ پرسشی بازتولید شدند.

نمودارها در `payannameh_draft/figures/` (PNG + SVG):
- `fig_6_9_response_time_by_question_type` — توزیع زمان پاسخ زندهٔ ۱۶۷ پرسش B1 به تفکیک نوع (جعبه‌ای + نقاط)
- `fig_6_10_response_time_components` — سهم rerank از میانگین زمان پاسخ زنده در برابر سایر مراحل (۱۶۷ پرسش)
- `fig_6_11_rerank_time_by_type` — توزیع زمان rerank (ONNX) روی ۱۴۷ پرسش مثبت B1 به تفکیک دسته و پیچیدگی

اسکریپت بازتولید: `testing/generate_response_time_figures.py`.

## ۱۱) Fast-path پرسش‌های ادامه‌دار وابسته (فعال‌شده)

تغییرات پیاده‌سازی‌شده در `backend/services/query_router.py` و
`backend/agentic_v2/pipeline.py`:

- `is_elliptical_followup`: تشخیص قطعی follow-upهای واقعاً کوتاه/ضمیرمحور
  (مثل «شرایطش چیه؟»، «مهلتش چقدره؟»، «معدلش چقدره؟» و «اگه ردش بشم چی میشه؟»)
  برای استفاده از **فقط کوئری condensed** با یک بازوی جستجو، یک کوئری rerank
  و استخر ۹ کاندیدی؛ topic-pivotهایی که موضوع جدید صریح دارند روی مسیر
  dual-arm ۸+۸ می‌مانند.
- `ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE`: در dual-armها جستجوی بازوی خام هم‌زمان
  با فراخوانی LLM فشرده‌سازی شروع می‌شود (همان کوئری‌ها و کاندیدها، فقط
  هم‌پوشانی زمان).
- فلگ‌های فعال روی سرور: `ADAPTIVE_FOLLOWUP_SINGLE_ARM=1`،
  `ADAPTIVE_FOLLOWUP_OVERLAP_CONDENSE=1`، `RERANK_FOLLOWUP_SINGLE_POOL_K=9`.

### A/B کیفیت و زمان (۳۱ سناریوی مثبت چندنوبتی، بازیابی زنده)

فایل: [`followup_fastpath_ab.json`](./followup_fastpath_ab.json)

| حالت | doc_hit | strict@4 | canonical | alias@4 | میانگین بازیابی | میانهٔ بازیابی | dual / single |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| فعلی (dual-arm همه) | 0.8065 | 0.2903 | 0.5161 | 0.5806 | 13.05s | 14.83s | 27 / 4 |
| fast-path جدید | 0.8387 | 0.2903 | 0.5484 | 0.6129 | 10.38s | 10.59s | 23 / 8 |

- هیچ افت کیفیتی رخ نداد؛ تنها تفاوت معنادار `mt008` بود که از no-hit به
  alias-hit تبدیل شد (`doc_hit +3.22pp`, `canonical +3.22pp`, `alias +3.22pp`).
- نسخهٔ اولیهٔ قاعده (تهاجمی‌تر) سه topic-pivot را اشتباه single-arm می‌کرد و
  `doc_hit` را ~۳pp پایین می‌آورد؛ بنابراین رد و قاعده محدود به follow-upهای
  کوتاه/ضمیرمحور شد (آستانهٔ content token ≤ ۲ و طول ≤ ۲۴ کاراکتر).
- ۲۳ dual-arm باقی‌مانده overlap خوردند؛ `rerank_ms` میانگین از `7664ms` به
  `6982ms` رسید.

### اندازه‌گیری زندهٔ بعد از فعال‌سازی

فایل: [`live_fastpath.json`](./live_fastpath.json) — پنج follow-up (۳ وابسته +
۲ خودکفا) روی دامنه:

| نوع | قبل از fast-path | بعد از فعال‌سازی |
| :--- | ---: | ---: |
| ادامه‌دار وابسته (۳ نمونه) | میانه 21.98s (بازه 17.1–23.7s) | **میانه 8.14s (بازه 5.49–13.80s)** |
| ادامه‌دار خودکفا (۲ نمونه) | میانه 5.21s | 8.0s (نوسان نمونهٔ کوچک؛ مسیر تک‌بازویی تغییری نکرد) |

همهٔ پاسخ‌ها `status=200`, `mock=false`, `decision=answer` بودند. این ۳ نمونه
فقط یک **sanity check end-to-end** برای مسیر زنده هستند؛ نتیجه‌گیری آماری دربارهٔ
fast-path بر A/B کامل ۳۱ سناریوی مثبت چندنوبتی (جدول بالا و بخش ۱۲) استوار است.

## ۱۲) نمودارها و دیاگرام‌های آکادمیک روند تسریع (فیگورهای پایان‌نامه)

- `fig_6_12_followup_fastpath_diagram` — دیاگرام معماری fast-path ادامه‌دار
  (سه مسیر خودکفا / وابسته کوتاه-ضمیرمحور / وابسته با موضوع صریح + هم‌پوشانی
  condensation و rerank نهایی ONNX)
- `fig_6_13_followup_latency_trend` — روند تکامل طراحی fast-path روی **۳۱ سناریوی
  مثبت چندنوبتی**: خط پایه (13.05s، doc_hit 80.65٪) / نسخهٔ تهاجمی ردشده
  (7.43s، 77.42٪) / fast-path نهایی (10.38s، 83.87٪) + تفکیک میانگین زمان
  بازیابی به rerank و سایر مراحل (بدون دادهٔ سه‌نمونه‌ای)
- `fig_6_14_followup_quality_latency_pareto` — مرز کیفیت–زمان در ۳۱ سناریوی
  چندنوبتی (خط پایه، نسخهٔ تهاجمی ردشده، fast-path نهایی انتخاب‌شده)
- `fig_6_15_followup_paired_before_after` — مقایسهٔ جفت‌شدهٔ **هر ۳۱ سناریو**
  قبل/بعد از fast-path (نمودار جعبه‌ای + خطوط زوجی، تفکیک دسته‌ای، بازهٔ اطمینان
  ۹۵٪ بوت‌استرپ برای کاهش میانگین)

همه در `payannameh_draft/figures/` با فرمت PNG و SVG ذخیره شده‌اند؛ اسکریپت
بازتولید: `testing/generate_followup_fastpath_figures.py`.
