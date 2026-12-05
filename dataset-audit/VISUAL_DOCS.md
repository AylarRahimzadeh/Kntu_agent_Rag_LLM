# اسناد تصویری (Image-mode documents)

بعضی اسناد، محتوایشان متن نیست: اینفوگرافیک، روندنمای تصویری، راهنمای اسکرین‌شات.
برای این‌ها مارک‌داون متنی بی‌فایده است. قرارداد ما:

## ساختار فایل

```yaml
---
source_path: "aLL/راهنمای پرداخت شهریه با کارت بانکی.pdf"
source_sha256: "3961a8c1..."
source_pages: 1
converter: "rendered-image"
content_mode: "image"          # ← کلید رفتار
answer_mode: "return_image"    # ← پاسخ باید تصویر باشد، نه متن
reconstructed: true            # اگر تصویر از متن بازسازی شده باشد
source_quality: "broken_font"  # اگر فایل منبع معیوب باشد
doc_id: "all-guide-payment"
title: "..."
images:
  - "assets/aLL/payment-guide/page-1.png"
---
# عنوان

یک پاراگراف کوتاه توصیفی (برای بازیابی و تطبیق سؤال)

![عنوان](../assets/aLL/payment-guide/page-1.png)
```

- تصاویر زیر `final_database_md/assets/<مقطع>/<slug>/` ذخیره می‌شوند (نام ASCII برای URL).
- `image_map.json` در ریشهٔ `final_database_md` نقشهٔ `doc_id → images` را نگه می‌دارد.
- هنگام ایندکس، **یک چانک** ساخته می‌شود: `title + توصیف`، با متادیتای
  `content_mode=image` و `image_url`.

## آنچه برای «ارسال تصویر» در چت لازم است

| لایه | تغییر | وضعیت |
|---|---|---|
| داده | مارک‌داون + asset + `image_map.json` | ✅ انجام شد |
| ایندکس | `image_url` در متادیتای چانک | فاز ۳ |
| بک‌اند | `sources[]` شامل `image_url` + mount مسیر `/static/assets` | فاز ۳ |
| فرانت‌اند | نمایش `<img>` در کارت منبع وقتی `image_url` هست | فاز ۳ |

## فایل فعلی

`aLL/راهنمای پرداخت شهریه با کارت بانکی.md`

**مشکل منبع:** فونت `ZarNormal` در PDF جاسازی نشده است؛ در نتیجه متن فهرست و بدنه در
هر نمایشگری ناپدید می‌شود (نه فقط در استخراج ما). تصویر ذخیره‌شده یک **بازسازی خوانا**
از متن قابل بازیابی است و در پایین خودش هم این را ذکر می‌کند.

**پیشنهاد:** اگر ادارهٔ آموزش نسخهٔ سالم (Print to PDF از Word یا docx) بدهد، همان را
جایگزین می‌کنیم و `reconstructed` را حذف می‌کنیم.

## اعمال روی سند دیگر

`dataset-audit/rewrite_visual_doc.py` الگوی کار است: رندر صفحه → asset → بازنویسی
مارک‌داون. برای هر سند تصویری دیگر، `DOC_ID`/`TITLE`/`ASSETS` را عوض کنید.
