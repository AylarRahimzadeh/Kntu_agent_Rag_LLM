# B2/B3 — ارزیابی واقعی end-to-end (pilot)

**تاریخ:** 2026-12-13
**مدل generation/judge:** `gemma-4-e4b` روی LM Studio (ngrok)
**Engine:** Kaggle live — `boot_id=844c8938b00a432bb132f382e46b975a`، ۱۸۶۱ chunk
**Policy mode:** `shadow` (تصمیم ثبت می‌شود، پاسخ تغییر نمی‌کند)
**دیتاست:** `b1_production_kept.jsonl` (۱۰۴ سؤال معتبر روی ۱۸۳ سند production)

## روش

`testing/b1_real_eval.py` هر سؤال را از مسیر واقعی می‌فرستد:

```
POST /api/chat/query  →  /search (engine)  →  prompt  →  LM Studio
```

و برای هر آیتم ثبت می‌کند: پاسخ، منابع، `policy_decision`، latency،
citationها، بازیابی در سطح doc/node، و قضاوت LLM.

قاضی (اختیاری) با همان مدل محلی و prompt ثابت سه نمرهٔ ۰–۳ می‌دهد:
faithfulness، completeness، support.

## Pilot — ۲۴ سؤال stratified

| متریک | مقدار |
|---|---|
| نرخ موفقیت | ۲۴/۲۴ |
| mock turns | ۰ |
| تصمیم درست | ۱۸/۲۴ = **۰.۷۵** |
| بازیابی در سطح doc | **۰.۶۷** |
| citation compliance | **۱.۰** (۱۸ پاسخ citationدار) |
| faithfulness (میانگین) | **۲.۱۴ / ۳** |
| completeness | **۲.۰۹ / ۳** |
| support | **۲.۳۲ / ۳** |
| latency p50 / p95 / p99 | **۵.۷ / ۱۰.۸ / ۱۳.۱ ثانیه** |

### Confusion matrix (B3، pilot)

| انتظار | پاسخ | clarify | decline |
|---|---:|---:|---:|
| answer | ۱۸ | ۱ | ۰ |
| decline | ۰ | **۵** | ۰ |

**یافتهٔ مهم:** همهٔ ۵ سؤال negative با `clarify` جواب داده شده‌اند، نه
`decline`. یعنی سیاست فعلی (در حالت shadow) برای «بی‌پاسخ» به‌جای رد صریح،
درخواست شفاف‌سازی می‌دهد. این دقیقاً همان شکافی است که C1 (sufficiency) و C3
(stale/negative policy) باید تصمیم بگیرند.

### بازیابی

- `doc_hit=0.67` روی ۲۴ نمونه؛ خطاها بیشتر در numeric/time_sensitive دیده شد.
- `node_hit` با تطبیق نرمال‌شده پایین است؛ breadcrumb گلد و engine از نظر
  ساختار («ماده ۱ > ...») یکسان نیستند. برای گزارش نهایی، `doc_hit` معیار
  اصلی است و node در سطح evidence بررسی می‌شود.

## اجرای کامل

```
testing/reports/b2_b3_full_20261213/
  items.jsonl     ← ۱۰۴ آیتم
  summary.json    ← همان متریک‌ها + confusion کامل
```

با ۱۰۴ سؤال، هر کلاس (negative=۲۰، multi_hop=۲۸، …) حداقل ۲۰ نمونه دارد و
confusion matrix قابل استناد می‌شود.

## بازتولید

```powershell
# backend با .env پروژه و LM Studio
uvicorn main:app --port 8000

# pilot
python testing\b1_real_eval.py --gold testing\reports\b1_frozen_test_set_20261209\b1_production_kept.jsonl `
  --sample 24 --judge --out-dir testing\reports\b2_b3_pilot_20261213

# full (resumable؛ خطاها در اجرای بعدی retry می‌شوند)
python testing\b1_real_eval.py --gold testing\reports\b1_frozen_test_set_20261209\b1_production_kept.jsonl `
  --all --judge --out-dir testing\reports\b2_b3_full_20261213
```

## محدودیت‌ها

- مدل `gemma-4-e4b` کوچک است؛ اعداد faithfulness/completeness به همان مدل
  وابسته‌اند و باید در گزارش ذکر شود (judge = همان مدل مولد، سوگیری دارد).
- `shadow` یعنی تصمیم‌ها اجرا نمی‌شوند؛ B3 تصمیم *سیاست* را می‌سنجد، نه
  رفتار نهایی کاربر.
- ۱۰۴ سؤال فعلی هنوز شامل ۸۸ جایگزین نشدهٔ B1 است (تصمیم «ب»)؛ عدد فعلی
  baseline است، نه عدد نهایی thesis.
- هیچ عددی برای مراحل ناموفق ساخته نشد؛ اجرای ناقص به‌عنوان error ثبت می‌شود.
