# B2/B3 — ارزیابی واقعی روی B1-production (۱۰۴ سؤال)

**تاریخ:** 2026-12-13
**اجرا:** `testing/b1_real_eval.py --all --judge`
**دیتاست:** `b1_production_kept.jsonl` (۱۰۴ سؤال معتبر روی ۱۸۳ سند production)
**Generation + Judge:** `gemma-4-e4b` روی LM Studio (ngrok)
**Engine:** Kaggle live — `boot_id=844c8938b00a432bb132f382e46b975a`،
`HooshvareLab/bert-fa-base-uncased` + `safora/reranker-xlm-roberta-large`،
۱۸۶۱ chunk, `phase3-v1`
**Policy mode:** `shadow` (تصمیم ثبت می‌شود، پاسخ تغییر نمی‌کند)
**Code state:** این baseline **قبل از** C1/C2/C3 اجرا شد.

## متریک‌ها (۱۰۴/۱۰۴ موفق، ۰ mock)

| متریک | مقدار |
|---|---|
| decision accuracy | **۰.۷۶۹** (۸۰/۱۰۴) |
| retrieval doc hit | **۰.۷۲۱** |
| retrieval node hit | ۰.۲۹۸ (تطبیق breadcrumb سخت‌گیرانه) |
| citation compliance | **۱.۰** (۸۹ پاسخ citationدار) |
| faithfulness (۰–۳) | **۲.۳۰** |
| completeness (۰–۳) | **۲.۰۶** |
| support (۰–۳) | **۲.۳۸** |
| latency p50 / p95 / p99 | **۶.۳۶ / ۱۰.۸۹ / ۱۳.۳۸ ثانیه** |

## Confusion matrix (B3)

| انتظار | answer | clarify | decline |
|---|---:|---:|---:|
| answer (۸۴) | **۸۰** | ۴ | ۰ |
| decline (۲۰) | **۹** | **۱۱** | ۰ |

- **۹ از ۲۰ سؤال negative پاسخ داده شدند** → false-answer = **۴۵٪**.
  هدف C1 «false-answer ≤ ۵٪» است؛ این بزرگ‌ترین شکاف فعلی است.
- هیچ negativeای `decline` نگرفت؛ ۱۱ مورد `clarify` شدند (امن‌تر، ولی
  سیاست مطلوب «رد صریح» است).
- در ۴ سؤال مثبت، پاسخ به `clarify` تنزل کرد (۳ مورد top score = ۰).

## به تفکیک دسته

| دسته | n | doc hit | decision درست |
|---|---:|---:|---:|
| numeric | ۳۴ | ۳۱ | ۳۴ |
| factual | ۲۴ | ۲۰ | ۲۲ |
| multi_hop | ۲۰ | ۱۹ | ۱۹ |
| conditional | ۶ | ۵ | ۵ |
| negative | ۲۰ | ۰ | ۰ |

## تحلیل false-answerها

۹ negative پاسخ‌داده‌شده، top-1 score بین ۰.۵۱ و ۰.۹۲ داشتند؛ در حالی که
پاسخ‌های درست مثبت تا ۰.۴۹ هم پایین می‌روند. یعنی **آستانهٔ score به‌تنهایی
نمی‌تواند negative را جدا کند**؛ C1 باید شواهد را معنایی بسنجد، نه فقط امتیاز.

نمونه‌ها (top score / judge support / confidence):

```
q126            0.638 / 1 / 0.6
b1v2-neg-002    0.917 / 3 / 0.7
b1v2-neg-003    0.626 / 3 / 0.6
b1v2-neg-005    0.607 / 2 / 0.7
b1v2-neg-006    0.736 / 1 / 0.6
b1v2-neg-007    0.601 / 3 / 0.6
b1v2-neg-009    0.509 / 2 / 0.6
b1v2-neg-011    0.681 / 0 / 0.7
b1v2-neg-012    0.664 / 1 / 0.6
```

نکته: قاضی روی همان منبعِ بازیابی‌شده قضاوت می‌کند؛ «support=3» یعنی متن
منبع ادعا را می‌گوید، نه اینکه منبع به سؤال بی‌پاسخ ربط داشته باشد. برای همین
این ۹ مورد باید با C1 (کفایت شواهد نسبت به سؤال) سنجیده شوند، نه با support.

## فایل‌ها

```
testing/reports/b2_b3_full_20261213/
  items.jsonl     ← ۱۰۴ آیتم کامل (پاسخ، منابع، تصمیم، قاضی، latency)
  summary.json    ← همین متریک‌ها
  c2_verification.json  ← بعد از اتمام اجرای C2 اضافه می‌شود
  c1_sufficiency.json   ← بعد از کالیبراسیون C1 اضافه می‌شود
```

## بازتولید

```powershell
# backend با .env و LM Studio
uvicorn main:app --port 8000

python testing\b1_real_eval.py `
  --gold testing\reports\b1_frozen_test_set_20261209\b1_production_kept.jsonl `
  --all --judge --out-dir testing\reports\b2_b3_full_20261213
```

## محدودیت‌ها

- `gemma-4-e4b` هم مولد و هم قاضی است؛ سوگیری خودارزیابی دارد.
- `shadow` یعنی ۹ false-answer در واقعیت هم به کاربر نمایش داده شده‌اند
  (پاسخ تغییر نکرده)؛ این عدد رفتار واقعی است، نه فرضی.
- B1-production هنوز ۸۸ سؤال جایگزین‌نشده و `table_based=۰` دارد
  (نگاه کن به `PRODUCTION_REBUILD.md`).
- این baseline با BERT-fa ثبت شده؛ اگر مدل engine عوض شود، اعداد قابل
  مقایسه نیستند.


## C2 — نتیجهٔ citation verifier (log-only)

اجرا روی ۸۹ پاسخ citationدار (۱۸۱ claim، ۱۹۹ جفت claim/source):

| وضعیت | تعداد |
|---|---:|
| supported | ۱۶۸ |
| unsupported | ۱۰ |
| unknown | ۲۱ (به‌خاطر قطع تونل LM Studio: HTTP 404) |

**citation precision = ۹۴.۴٪** روی جفت‌های تصمیم‌گرفته‌شده
(۱۶۸ / ۱۷۸) و compliance = ۱۰۰٪. هدف C2 (≥۷۰٪) برآورده می‌شود، ولی ۲۱ جفت
نامعلوم باید بعد از پایدار شدن تونل دوباره سنجیده شوند.

> علت unknownها معنایی نیست: `HTTPStatusError` از سمت LM Studio در انتهای اجرا
> (تونل ngrok قطع شد). verifier نیز عمداً fail-open است.

## C1 — سنجش مسدود شد

اجرای `testing/c1_sufficiency_eval.py` در همان بازهٔ قطعی تونل انجام شد و هر
۸۹ ارزیابی `unknown` برگشت؛ بنابراین فایل `c1_sufficiency.json` با
`status=BLOCKED` علامت‌گذاری شد و هیچ عدد false-answer/false-decline از آن
نباید نقل شود. بعد از برگشت LM Studio دوباره اجرا می‌شود:

```powershell
python testing\c1_sufficiency_eval.py --run testing\reports\b2_b3_full_20261213
```
