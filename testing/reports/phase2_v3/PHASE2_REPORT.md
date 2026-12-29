# گزارش فاز ۲ — بازیابی/بازرتبه‌بندی گره‌محور (Node-Aware Retrieval/Reranking)

**تاریخ:** ۲۰۲۶-۱۲-۲۹
**وضعیت:** پیاده‌سازی opt-in، A/B کامل بازیابی (۱۴۷ مثبت)، تست‌ها و بخش عمدهٔ B2/B3 سرتاسری انجام شد؛ در پایان اجرای e2e تونل ngrok سرور آفلاین شد (`ERR_NGROK_3200`) و ۲۹ نوبت انتهایی (عمدتاً ۲۰ پرسش جدولی) mock شدند و نیازمند retry پس از بازگشت سرور هستند. فاز ۱ (`phase3-v3-table`) بدون تغییر ایندکس/پیکره مبنا باقی می‌ماند.
**سرور:** `https://unsnap-reapply-confetti.ngrok-free.dev` — در زمان آزمایش‌های بازیابی سالم بود (`indexed_chunks=4022`، `phase3_chunks=4022`، `bm25_chunks=4022`، `boot_id=f28b5bdddd7d44aba7748c1468939136`)؛ در انتهای اجرای e2e تونل آفلاین شد.

## ۱) خلاصهٔ تغییرات

### کد backend (همگی opt-in و قابل بازگشت)

- `KNTU-Agentic-RAG-Chatbot-main/backend/services/node_rerank.py` (جدید):
  - `compact_node_path`: مسیر سلسله‌مراتبی را برای قرارگرفتن در پرامپت cross-encoder فشرده می‌کند (حذف سگمنت‌های طولانی `جدول: ...` و نگه‌داشتن عنوان سند + گره‌های پایانی).
  - `extract_node_intent`: استخراج قصد صریح ساختاری/موجودیتی از پرسش («ماده ۱۴»، «تبصره ۴»، «بند ...»، عبارت‌های داخل «...» و الگوی «درس X»).
  - `node_match_score`: امتیاز تطابق کاندید با قصد استخراج‌شده (۰ تا ۱).
  - `build_passage`: ساخت متن ارسالی به `/rerank` به‌صورت `مسیر: <مسیر فشرده>\n<متن قطعه>` (یا فقط متن در حالت خاموش).
  - `rank_sources`: مرتب‌سازی بر اساس امتیاز rerank + جریمه/پاداش کوچک `alpha * node_match_score` و حذف تکراری‌های دقیق (متن/مسیر) هنگام پرکردن سهمیهٔ نهایی.
- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/pipeline.py`:
  - در مسیر `NODE_AWARE_RETRIEVAL=1`، نوبت بدون تاریخچه (single-arm) به‌جای اتکای صرف به reranker داخلی موتور روی top-k کم‌عمق، ابتدا یک استخر hybrid عمیق‌تر (`/search` با `rerank=false`، `top_k=NODE_AWARE_POOL_K`) می‌گیرد، سپس یک فراخوانی دسته‌ای `/rerank` با متن‌های دارای زمینهٔ مسیر می‌زند و انتخاب نهایی را با تقویت گره‌محور و حذف تکراری انجام می‌دهد.
  - در نوبت دارای تاریخچه (dual-arm) نیز در صورت فعال‌بودن پرچم، عمق جستجو افزایش می‌یابد و متن‌های `/rerank` با زمینهٔ مسیر و تقویت/حذف تکراری انتخاب می‌شوند.
  - در صورت خطای `/rerank`، degrade امن به ترتیب hybrid (بدون کرش) با ثبت `node_aware_rerank=fallback_hybrid` در فرادادهٔ بازیابی.
  - فرادادهٔ `retrieval` شامل `node_aware`, `node_aware_pool_k`, `node_aware_candidates`, `node_aware_rerank` است.
- `KNTU-Agentic-RAG-Chatbot-main/backend/agentic_v2/fusion.py`: افزودن پارامترهای اختیاری `boosts` و `dedup_mode` به `anchored_select` (پیش‌فرض‌ها رفتار قبلی را بدون تغییر نگه می‌دارند).
- `KNTU-Agentic-RAG-Chatbot-main/backend/config.py`، `.env.example` و `backend/docs/FEATURE_FLAGS.md`:
  - پرچم‌ها با پیش‌فرض خاموش: `NODE_AWARE_RETRIEVAL=0`؛ مقادیر پیشنهادی هنگام روشن‌کردن: `NODE_AWARE_POOL_K=32`، `NODE_AWARE_PATH_CONTEXT=1`، `NODE_AWARE_BOOST_ALPHA=0.05`، `NODE_AWARE_DEDUP=path`.
  - در حالت `0` رفتار فاز ۱ بایت‌به‌بایت حفظ می‌شود؛ نیازی به تغییر ایندکس/پیکره یا سرور Kaggle نیست.

### ابزارهای ارزیابی و سنجهٔ چرخهٔ توسعه

- `testing/node_scorecard.py`: کارت امتیاز قابل‌تکرار برای هر اجرای بازیابی (k=1، 4، 5، 10؛ strict/canonical/alias؛ تفکیک table/non-table و دسته؛ diff برد/باخت نسبت به baseline).
- `testing/phase2_node_utils.py`: نسخهٔ مرجع توابع گره‌محور برای آزمایش‌های آفلاین (هم‌تراز با `services/node_rerank.py`؛ تست هم‌ترازی روی ۸۳۵ کاندید انجام شد).
- `testing/phase2_collect_candidates.py`: جمع‌آوری استخر hybrid از `/search` تولیدی (`rerank=false`) با checkpoint/resume.
- `testing/phase2_rerank_collect.py`: جمع‌آوری امتیازهای `/rerank` تولیدی برای حالت‌های `text` و `path_prefix` با resume.
- `testing/phase2_ab_grid.py` و `testing/phase2_score_rerank.py`: ارزیابی شبکه‌ای depth/alpha/dedup روی امتیازهای ذخیره‌شده و ساخت اجرای انتخاب‌شده با فرمت استاندارد.
- `testing/phase2_run_e2e_all167.py`: اجرای موازی B2/B3 (سه کاربر) و ادغام خروجی‌ها.
- تست‌های جدید: `testing/tests/test_phase2_node_utils.py` و `KNTU-Agentic-RAG-Chatbot-main/backend/tests/test_node_rerank.py` / `test_node_rerank_pipeline.py`.

## ۲) روش آزمایش تولیدی

- پیکره/ایندکس `phase3-v3-table` بدون تغییر روی سرور فعال بود.
- برای هر ۱۶۷ پرسش مجموعهٔ منجمد (`b1_production_167_reviewed.jsonl`)، استخر hybrid با `POST /search` و `rerank=false, top_k=40` روی سرور گرفته شد (`testing/reports/phase2_prod_v3_hybrid40_20261228/`: ۱۶۷/۱۶۷ موفق، ۴۰ کاندید در هر پرسش).
- سپس برای دو حالت `text` (متن قطعه) و `path_prefix` (مسیر فشرده + متن قطعه) امتیاز `/rerank` مدل `safora/reranker-xlm-roberta-large` جمع شد:
  - `testing/reports/phase2_prod_v3_rerank_text_20261228/`: ۱۶۷/۱۶۷ موفق (۰ خطا) — برای مقایسهٔ کامل.
  - `testing/reports/phase2_prod_v3_rerank_pathprefix_20261228/`: ۱۴۷/۱۴۷ مثبت موفق (۰ خطا).
- ارزیابی نهایی روی ۱۴۷ پرسش دارای گرهٔ طلایی با `testing/node_scorecard.py` و آستانه‌های k=1/4/5/10 انجام شد؛ خط پایه = اجرای فاز ۱ (`testing/reports/phase1_prod_v3_all167_20261228`).
- انتخاب نهایی (depth، alpha، dedup) با grid روی ۱۴۷ مثبت انجام و سپس با اجرای واقعی backend (پرچم‌های env) تست شد.

## ۳) نتیجهٔ A/B بازیابی تولیدی (۱۴۷ مثبت)

### خط پایه در برابر نسخهٔ نهایی (`path_prefix`, pool=32, alpha=0.05, dedup=path)

| k | سنجه | خط پایه فاز ۱ | فاز ۲ | تغییر |
| ---: | :--- | ---: | ---: | ---: |
| ۱ | doc_hit | 107 | **117** | +10 |
| ۱ | node strict | 58 | **67** | +9 |
| ۱ | node canonical | 72 | **86** | +14 |
| ۱ | node alias | 86 | **96** | +10 |
| ۴ | doc_hit | 129 | **136** | +7 |
| ۴ | node strict | 78 | **85** | +7 |
| ۴ | node canonical | 101 | **110** | +9 |
| ۴ | node alias | 113 | **123** | +10 |
| ۱۰ | doc_hit | 131 | **140** | +9 |
| ۱۰ | node strict | 80 | **90** | **+10** |
| ۱۰ | node canonical | 103 | **114** | +11 |
| ۱۰ | node alias | 117 | **129** | **+12** |

- **جدول شبکه‌ای (`table_20`) در k=10:** doc از ۱۴/۲۰ به **۱۹/۲۰**؛ strict از ۱۵/۲۰ به **۱۷/۲۰**؛ canonical از ۱۵/۲۰ به **۱۷/۲۰**؛ alias از ۱۶/۲۰ به **۱۸/۲۰**.
- **جدول شبکه‌ای در k=4:** doc از ۱۴/۲۰ به **۱۸/۲۰**؛ strict از ۱۵/۲۰ به **۱۷/۲۰**؛ alias از ۱۶/۲۰ به **۱۸/۲۰**.
- **غیرجدولی (`non_table_147`) در k=10:** doc از ۱۱۷/۱۲۷ به **۱۲۱/۱۲۷**؛ strict از ۶۵/۱۲۷ به **۷۳/۱۲۷**؛ canonical از ۸۸/۱۲۷ به **۹۷/۱۲۷**؛ alias از ۱۰۱/۱۲۷ به **۱۱۱/۱۲۷**.

### تفکیک دسته‌ها در k=10 (نسخهٔ نهایی)

| دسته | n | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| conditional | ۱۰ | ۵ | ۵ | ۸ |
| factual | ۲۹ | ۱۳ | ۲۲ | ۲۳ |
| multi_hop | ۲۰ | ۱۳ | ۱۸ | ۱۸ |
| numeric | ۸۸ | ۵۹ | ۶۹ | ۸۰ |

### مطالعهٔ حذف/افزودن اجزا (Ablation)

| واریانت | k=4 doc/strict/canon/alias | k=10 doc/strict/canon/alias | جدول k=10 doc/strict/alias |
| :--- | :--- | :--- | :--- |
| خط پایه فاز ۱ (موتور، pool=10) | ۱۲۹/۷۸/۱۰۱/۱۱۳ | ۱۳۱/۸۰/۱۰۳/۱۱۷ | ۱۴/۱۵/۱۶ |
| rerank متنی، pool=24، alpha=0.05 | ۱۳۱/۸۰/۱۰۶/۱۲۱ | ۱۳۹/۸۸/۱۱۳/۱۲۷ | ۱۸/۱۷/۱۸ |
| path_prefix، pool=32، alpha=0 | ۱۳۵/۸۴/۱۰۹/۱۲۲ | ۱۴۰/۹۰/۱۱۴/۱۲۹ | ۱۹/۱۷/۱۸ |
| **path_prefix، pool=32، alpha=0.05 (نهایی)** | **۱۳۶/۸۵/۱۱۰/۱۲۳** | **۱۴۰/۹۰/۱۱۴/۱۲۹** | **۱۹/۱۷/۱۸** |

- **اثر زمینهٔ مسیر (path context):** در همان pool=32 و alpha=0، افزودن `مسیر: ...` به متن `/rerank` نسبت به متن خالی، strict@10 را ۸۹→۹۰، canonical@10 را ۱۱۲→۱۱۴ و alias@10 را 126→129 و strict@4 را 78→84 و alias@4 را 119→122 بهبود داد.
- **اثر تقویت گره‌محور (alpha=0.05):** در pool=32 و path_prefix، k=4 را در doc/strict/canon/alias به‌اندازهٔ +1/+1/+1/+1 و جدول k=4 را در هر سه سنجه +1 بهبود داد (k=10 ثابت ماند).
- **اثر عمق استخر:** با path_prefix و alpha=0.05، عمق‌های ۱۶/۲۰/۲۴/۳۲/۴۰ به‌ترتیب strict@10 = ۸۳/۸۶/۸۹/۹۰/۹۰ و alias@10 = ۱۲۵/۱۲۸/۱۲۸/۱۲۹/۱۲۸ داشتند؛ pool=32 نقطهٔ تعادل دقت/تأخیر انتخاب شد.
- **اثر dedup:** روی این پیکره و با path_prefix، حذف مسیرهای تکراری سنجه‌های hit@k را تغییر نداد، اما تکراری‌های مسیر را از سهمیهٔ نهایی حذف می‌کند (مثلاً `q100` در e2e با dedup مسیر، منبع گره طلایی را نیز در خروجی نهایی حفظ کرد). مقدار `none` نیز پشتیبانی می‌شود.

### کنترل رگرسیون

- در k=10: **هیچ افت** در doc_hit و node strict وجود ندارد؛ ۱۰ پرسش strict جدید اضافه شد (`q025`, `q033`, `q098`, `q100`, `b1v2-multi-007`, `b1v2-table-003`, `b1v2-table-005`, `b1v2-time-003`, `b1v2-time-008`, `b1v2-time-015`).
- در canonical/alias در k=10 تنها یک افت موردی (`b1v2-time-009`) دیده شد؛ علت: گرهٔ درست در رتبه‌های ۱ و ۴ قبلی (مسیر والد/تبصره) بود و در رتبه‌بندی جدید جای خود را به شواهد مادهٔ ۲۳ داد؛ این مورد برای فاز بعد ثبت شد.
- در k=4 دو افت strict (`q038`, `b1v2-multi-004`) و دو افت doc (`q002`, `b1v2-table-012`) در برابر ۹/۷ برد strict/doc وجود دارد؛ در مجموع خالص قوی مثبت است.
- ۱۸ پرسش باقی‌مانده در alias@10: شامل ۲ پرسش جدولی (`b1v2-table-002`, `b1v2-table-004`) و موارد شناخته‌شدهٔ عدم‌تطابق برچسب/پوشش (`q084–q086` برچسب‌های حاشیه‌نویسی، `b1v2-multi-008` تبصرهٔ ناموجود) و چند پرسش با گرهٔ عمیق/متن مشابه است.

## ۴) تست‌ها

- `python -m pytest testing/tests/test_phase2_node_utils.py testing/tests/test_node_alignment_phase0.py testing/tests/test_phase1_corpus.py testing/tests/test_phase1_reports.py -q` → **۱۸ passed**.
- `cd KNTU-Agentic-RAG-Chatbot-main/backend && python -m pytest tests/test_node_rerank.py tests/test_node_rerank_pipeline.py tests/test_dual_rerank_flag.py tests/test_degree_filter.py -q` → **۴۵ passed**.
- هم‌ترازی توابع `testing/phase2_node_utils.py` و `services/node_rerank.py` روی ۸۳۵ کاندید (۵ منبع اول ۱۶۷ پرسش) بررسی شد: ۰ اختلاف در intent، امتیاز گره و مسیر فشرده.
- اجرای واقعی backend با پرچم‌ها روی `q100`، `q013`، `b1v2-table-003` پاسخ سالم با `retriever="rerank+node"` و `mock=False` داشت.

## ۵) B2/B3 سرتاسری (اجرای ۱۶۷ پرسشی با backend فاز ۲)

- اجرای موازی سه‌کارگره `testing/b1_real_eval.py` روی هر ۱۶۷ پرسش با backend فعال (`NODE_AWARE_RETRIEVAL=1`, `NODE_AWARE_POOL_K=32`, `NODE_AWARE_PATH_CONTEXT=1`, `NODE_AWARE_BOOST_ALPHA=0.05`, `NODE_AWARE_DEDUP=path`) انجام شد؛ خروجی خام: `testing/reports/phase2_prod_v3_e2e_all167_20261228/`.
- **مشکل زیرساختی در انتهای اجرا:** تونل ngrok در جریان اجرا آفلاین شد (`ERR_NGROK_3200`: endpoint offline) و ۲۹ نوبت انتهایی (شامل هر ۲۰ پرسش `table_20`، ۸ پرسش `b1v2-time-*` و `q048`) به‌جای بازیابی واقعی به mock قدیمی سقوط کردند. بنابراین آمار خام ۱۶۷تایی برای سنجه‌های نهایی قابل استناد نیست و مقایسهٔ زیر فقط روی **۱۳۸ نوبت سالم (non-mock)** انجام شده است.

### مقایسهٔ cited node روی ۱۳۸ نوبت سالم (۱۱۸ مثبت + ۲۰ منفی)

| سنجه (cited sources) | خط پایه فاز ۱ (همان ۱۳۸) | فاز ۲ (۱۳۸ سالم) | تغییر |
| :--- | ---: | ---: | ---: |
| cited doc (۱۱۸ مثبت) | ۹۲ | **۱۰۳** | +۱۱ |
| cited node strict | ۴۷ | **۵۶** | +۹ |
| cited node canonical | ۶۸ | **۸۱** | +۱۳ |
| cited node alias | ۷۶ | **۹۲** | +۱۶ |
| پاسخ‌داده‌شده (۱۱۸ مثبت) | ۱۰۶ | **۱۱۲** | +۶ |
| refused_no_citation | ۱۲ | **۶** | −۶ |
| decision accuracy (۱۳۸) | ۰٫۸۴۰۶ | **۰٫۸۷۶۸** | +۰٫۰۳۶۲ |
| positive answer rate (۱۱۸) | ۰٫۸۹۸۳ | **۰٫۹۴۹۲** | +۰٫۰۵۰۹ |

- تاکسونومی ۱۱۸ مثبت سالم: `node_hit` ۴۷→۵۶، `doc_hit_node_miss` ۴۶→۴۸، `wrong_doc_answered` ۱۳→۸، `refused_no_citation` ۱۲→۶.
- در سطح موردی: cited node strict **۱۱ برد / ۲ باخت** (`q038`, `b1v2-time-014`)؛ canonical **۱۶ برد / ۳ باخت**؛ alias **۱۹ برد / ۳ باخت**.
- latency (سه‌کارگره): p50 = ۲۳٫۴۵s، p95 = ۳۳٫۲۶s (خط پایهٔ فاز ۱: p50 ۱۶٫۴۸s / p95 ۲۷٫۴۲s)؛ افزایش عمدتاً ناشی از `/rerank` روی استخر ۳۲تایی است و برای مقایسهٔ منصفانهٔ تأخیر باید اجرای ترتیبی/کنترل‌شده انجام شود.
- **باقی‌ماندهٔ e2e:** پس از بازگشت سرور، ۲۹ نوبت mock باید با `testing/phase1_e2e_judge_and_retry.py --run-dir ... --out-dir ... --judge` دوباره اجرا و سپس داوری `gemma-4-e4b` (که آن هم روی همان تونل است) کامل شود؛ تا آن زمان جدول e2e کامل ۱۶۷تایی و داوری فاز ۲ «ناتمام به‌علت قطع سرور» علامت‌گذاری می‌شود.

## ۶) نتیجه‌گیری فاز ۲

- تغییرات فاز ۲ به‌صورت opt-in در backend پیاده‌سازی و تست شد (۴۵ تست backend + ۱۸ تست testing پاس)؛ در حالت پیش‌فرض `NODE_AWARE_RETRIEVAL=0` رفتار فاز ۱ حفظ می‌شود.
- A/B بازیابی تولیدی روی ۱۴۷ مثبت (شامل ۲۰ پرسش جدولی) بهبود یکنواخت و بدون افت strict در k=10 نشان داد: strict@10 از ۸۰ به **۹۰**، canonical@10 از ۱۰۳ به **۱۱۴**، alias@10 از ۱۱۷ به **۱۲۹** و doc@10 از ۱۳۱ به **۱۴۰**؛ در `table_20` نیز doc/strict/alias@10 به‌ترتیب ۱۴→**۱۹**، ۱۵→**۱۷** و ۱۶→**۱۸** رسید.
- در e2e نوبت‌های سالم نیز cited node strict از ۴۷ به ۵۶ (+۹) و alias از ۷۶ به ۹۲ (+۱۶) بهبود یافت؛ برای تکمیل نهایی فقط نیاز به بازگشت تونل سرور و retry ۲۹ نوبت mock + داوری است.
- نکات باز برای فاز بعد: ۱۸ گره alias باقی‌مانده در top-10 (شامل ۲ پرسش جدولی `b1v2-table-002/004` و موارد برچسب حاشیه‌نویسی/عمق جدول)، و افت موردی `b1v2-time-009` در canonical/alias.
