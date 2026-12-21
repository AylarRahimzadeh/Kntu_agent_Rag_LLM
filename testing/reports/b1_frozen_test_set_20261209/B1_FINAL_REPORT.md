# B1 — گزارش نهایی مجموعهٔ آزمون منجمد (production)

**تاریخ نهایی‌سازی:** ۲۰۲۶-۱۲-۲۱  
**نسخه:** `v2-b1-167-final`  
**وضعیت:** `accepted=true`، `status=final_single_reviewer`

## ۱. دامنه و تصمیم‌ها

- مرجع ارزیابی production، **۱۶۷ سؤال** از ۱۹۲ سؤال candidate v2 است.
- ۲۵ سؤال به‌دلیل وابستگی به سه سند ناموجود/متفاوت در production حذف شدند و در `b1_production_drop.jsonl` ثبت‌اند.
- ۲۰ سؤال `table_based` در مجموعهٔ نهایی حفظ شدند و با نقشهٔ اصلاح‌شدهٔ اسناد به production متصل‌اند.
- ۶۶ مورد pending توسط reviewer A بازبینی شد؛ ۱۰ مورد `degree`، ۷ مورد `time_sensitive`، ۵ مورد `multi_part` اصلاح شد و `table_based` بدون تغییر ماند.
- طبق تصمیم پروژه، برچسب‌های reviewer A مبنا قرار گرفت و kappa بین‌annotator **ادعا نمی‌شود** (`kappa=null`, `kappa_policy=not_claimed_single_reviewer`). فایل‌های A/B یکسان فقط به‌عنوان provenance نگه داشته شده‌اند.

## ۲. فایل نهایی و هش

| فایل | نقش | SHA256 |
|---|---|---|
| `b1_production_167_reviewed.jsonl` | دادهٔ نهایی ۱۶۷ سؤالی | `3758fb184fcac72003be07e010da56ae0f824b1281eb856ba41e9733344cd8c7` |
| `freeze_production_167_final.json` | manifest نهایی | — |
| `validate_production_167_reviewed.json` | validate مکانیکی | — |
| `b1_production_drop.jsonl` | ۲۵ سؤال حذف‌شده | — |
| `production_doc_map.json` | نگاشت اسناد eval به production | — |

## ۳. ترکیب نهایی

| مورد | مقدار |
|---|---:|
| total | ۱۶۷ |
| factual | ۲۹ |
| numeric | ۸۸ |
| multi_hop | ۲۰ |
| negative | ۲۰ |
| conditional | ۱۰ |
| table_based | ۲۰ |
| time_sensitive | ۵۶ |
| multi_part | ۳۵ |
| missing labels | ۰ |

توزیع مقطع: `bachelor=54`، `all=77`، `doctorate=34`، `master=2`.

## ۴. نتایج بازیابی B1

روش: `testing/b1_retrieval_only.py`، top_k=10، فیلتر `status=current`.

| ایندکس | table20 doc_hit | table20 node_hit | non-table147 doc_hit | non-table147 node_hit | all167 doc_hit | all167 node_hit |
|---|---:|---:|---:|---:|---:|---:|
| `phase3-v1` (۱۸۶۱ قطعه) | ۰٫۲۰ (۴/۲۰) | ۰٫۰۰ | ۰٫۷۰۸ | ۰٫۲۴۴ | ۰٫۶۴۷ | ۰٫۲۱۱ |
| `phase3-v2-table` (۳۴۹۱ قطعه) | **۰٫۲۵ (۵/۲۰)** | ۰٫۰۰ | **۰٫۷۴۸** | **۰٫۲۵۲** | **۰٫۶۸۹** | **۰٫۲۱۸** |

- ایندکس جدول‌محور روی کل ۱۶۷ سؤال بهتر است و در ۱۴۷ سؤال غیرجدولی رگرسیون ندارد.
- روی ۲۰ سؤال جدولی فقط یک سؤال بهتر شد و `node_hit` هنوز صفر است؛ «حل کامل جدول» نیازمند مرحلهٔ بعدی است.

## ۵. فایل‌های پشتیبان و گزارش‌ها

- `README.md` — نمای کلی B1
- `HUMAN_REVIEW_GUIDE.md` — راهنمای بازبینی انسانی
- `PRODUCTION_REBUILD.md` — تصمیم و نقشهٔ اسناد
- `kappa_status.json` — وضعیت `WAIVED_SINGLE_REVIEWER`
- `testing/reports/b1_retrieval_phase3v1_20261221/` — baseline بازیابی
- `testing/reports/b1_retrieval_table_engine_20261221/` — A/B ایندکس جدول
- `testing/reports/table_ab_20261221/README.md` — جمع‌بندی A/B جدول

## ۶. محدودیت‌ها

- ۲۵ سؤال از سه سند ناموجود/متفاوت حذف شده‌اند.
- ۴۵ سؤال legacy از `gold_qa_500` هنوز `llm_generated_unverified` هستند.
- ۲۰ سؤال جدولی authored هستند و نیاز به بازبینی انسانی دارند.
- برچسب‌های `multi_hop` و `time_sensitive` هنوز heuristic هستند.
- kappa بین‌annotator محاسبه/ادعا نمی‌شود.
- بازیابی جدولی ضعیف است؛ ادعای «پوشش جدول» باید با احتیاط و همراه با سنجهٔ فعلی گزارش شود.
