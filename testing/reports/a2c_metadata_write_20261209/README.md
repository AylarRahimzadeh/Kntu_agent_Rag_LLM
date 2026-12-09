# A2c write — canonical dates (2026-12-09)

## دامنهٔ write

فقط **دو تاریخ canonical**؛ تغییر معنایی انجام نشد.

| doc_id | قبل | بعد |
|---|---|---|
| `master-syllabus-091` | `1395/1/17` | `1395/01/17` |
| `master-instruction-001` | `1400/8/10` | `1400/08/10` |

مقدار تاریخی تغییر نکرد؛ فقط zero-padding. dry-run قبلی `changed=True` و بدون warning بود.

**عمداً انجام نشد:** `doctorate-regulation-002` (تغییر `approval_date` از `1396/06/14` به `1395/01/17` و افزودن `amendment_date`). این تغییر معنایی تا تأیید صریح جداگانه نگه داشته شد.

## Backup

```
D:\Thesis\kntu-rag-release\dataset-audit\backups\a2c_canonical_20261209_213838
```

شامل manifest + manifest_review + manifest_stats + همهٔ `knowledge/*.jsonl` + `SHA256SUMS.txt` (۸ فایل). صحت hashها بعد از write: **OK**.
backupهای خودکار هر write: `dataset-audit/backups/metadata_20261209_180844*` و `...180845*`.

## Diff نهایی

| doc_id | field | before | after |
|---|---|---|---|
| `master-syllabus-091` | `approval_date` | `1395/1/17` | `1395/01/17` |
| `master-instruction-001` | `approval_date` | `1400/8/10` | `1400/08/10` |

هیچ سند دیگری تغییر نکرد. diff خطی manifest فقط ۴ خط است (۲ قدیمی + ۲ جدید)؛ چون ستون جدیدی اضافه نشد.

## Hashها

| فایل | قبل | بعد |
|---|---|---|
| `manifest.csv` | `8f2274134dbab108c7914ec71eb53538525d925809dfaf8c578daa52efafc8d0` | `79021019db3586702ee7db8f3cff2c78f378c619f78353ed65a5f78d3694d17d` |
| `chunks.jsonl` | `f4bf9107fee7f036dc4e9e3888d9ec02623457d50a5f2d524ed086686a39aca5` | `f597568cd29f4f329f03cc751c16cf5f202d721a9d9167d0d7b95df643550864` |
| `articles.jsonl` | `745a7175b158ea8849376e533e50935679883f4c4ce41f566c2aa210bee037ad` | `c5534630d921c0326ff0ddf1b95ad947ef588f30967b55d405f0a33d7bef5a57` |
| `outline.jsonl` | `35065e1c95ff4c687a96de5d52f433ec18fe1df3f6f40173ceeb7656cf9d8694` | `7bb3e495cdeaf52c96a361d7c6a050d74b5f44bb5845a974d2c1ffb3445c09c3` |

Hash محتوای chunkها (`chunk_id + text`) قبل/بعد یکسان است.

## بررسی صحت

| مورد | نتیجه |
|---|---|
| اسناد تغییرکرده | ۲ (همان‌های تأییدشده) |
| اسناد ناخواسته | ۰ |
| تاریخ نامعتبر | ۰ |
| chunkها | ۱۸۶۱ قبل / ۱۸۶۱ بعد؛ ۱۷ رکورد metadata تغییر کرد |
| متن chunkها | unchanged |
| chunk metadata mismatch | ۰ |
| articles | ۱ + ۱ رکورد |
| outline | ۱ + ۱ رکورد |
| audit log | ۱۱ entry کل، ۲ entry برای این دو سند |
| `reindex_pending` | `true` |
| قالب manifest | UTF-8 BOM + CRLF حفظ شد |

## تست‌ها

```
Full backend: 493 passed, 1 warning in 3.18s
```

## Commit

```text
52ec5a6 data(metadata): canonicalize two non-P1 Jalali dates
```

## ریسک / گام بعدی

- engine هنوز reindex نشده؛ این تغییر تا A5 در source cardهای live دیده نمی‌شود.
- `doctorate-regulation-002` همچنان منتظر تأیید صریح است.
- `calendar` column و merge کامل `build_manifest.py` جدا باقی مانده‌اند.
