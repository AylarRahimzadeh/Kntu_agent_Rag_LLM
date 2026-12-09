# A2c writes — canonical dates + doctorate-regulation-002 (2026-12-09)

## ۱. canonical dates (بدون تغییر معنایی)

| doc_id | قبل | بعد |
|---|---|---|
| `master-syllabus-091` | `1395/1/17` | `1395/01/17` |
| `master-instruction-001` | `1400/8/10` | `1400/08/10` |

Backup: `dataset-audit/backups/a2c_canonical_20261209_213838`
Commit: `52ec5a6`

## ۲. doctorate-regulation-002 (تغییر معنایی)

متن خط ۶۰: «در جلسه ۱۳۹۵/۱/۱۷ ... به تصویب رسیده و در جلسه ۱۸- ۹۶ مورخ ۱۳۹۶/۰۶/۱۴ مورد بازنگری قرار گرفت».

| field | قبل | بعد |
|---|---|---|
| `approval_date` | `1396/06/14` | `1395/01/17` |
| `amendment_date` | `-` | `1396/06/14` |

Backup: `dataset-audit/backups/a2c_docreg2_20261209_231038`
Commit: `540b0a4`

## Backupهای خودکار

- `dataset-audit/backups/metadata_20261209_180844*` و `...180845*` (canonical)
- `dataset-audit/backups/metadata_20261209_194049_920111` (doctorate-regulation-002)

همهٔ backupها با `SHA256SUMS.txt` تأیید شدند.

## Diff نهایی

| doc_id | field | before | after |
|---|---|---|---|
| `master-syllabus-091` | `approval_date` | `1395/1/17` | `1395/01/17` |
| `master-instruction-001` | `approval_date` | `1400/8/10` | `1400/08/10` |
| `doctorate-regulation-002` | `approval_date` | `1396/06/14` | `1395/01/17` |
| `doctorate-regulation-002` | `amendment_date` | `-` | `1396/06/14` |

هیچ سند دیگری تغییر نکرد. diff خطی manifest برای canonical فقط ۴ خط بود؛ برای doctorate-reg-002 فقط ۲ خط.

## Hashهای نهایی

| فایل | قبل از A2c | بعد از canonical | بعد از doctorate-reg-002 |
|---|---|---|---|
| `manifest.csv` | `8f2274134dbab108c7914ec71eb53538525d925809dfaf8c578daa52efafc8d0` | `79021019db3586702ee7db8f3cff2c78f378c619f78353ed65a5f78d3694d17d` | **`98d6dd91cc586baf0f45aee95f8dff2fa8a26196d348541a8868fae9ee646071`** |
| `chunks.jsonl` | `f4bf9107fee7f036dc4e9e3888d9ec02623457d50a5f2d524ed086686a39aca5` | `f597568cd29f4f329f03cc751c16cf5f202d721a9d9167d0d7b95df643550864` | **`75cb016c257e2f1f9d6b2a0dacd44cca3383a2edd32029d421ea1c6eed9dea4b`** |
| `articles.jsonl` | `745a7175b158ea8849376e533e50935679883f4c4ce41f566c2aa210bee037ad` | `c5534630d921c0326ff0ddf1b95ad947ef588f30967b55d405f0a33d7bef5a57` | **`50953b099efedd61b1008adf45b8ff3241ef70ab9f970c0a90ee0a3c0667ac86`** |
| `outline.jsonl` | `35065e1c95ff4c687a96de5d52f433ec18fe1df3f6f40173ceeb7656cf9d8694` | `7bb3e495cdeaf52c96a361d7c6a050d74b5f44bb5845a974d2c1ffb3445c09c3` | `7bb3e495cdeaf52c96a361d7c6a050d74b5f44bb5845a974d2c1ffb3445c09c3` (بدون تغییر) |

Hash محتوای chunkها (`chunk_id + text`) در هر دو write یکسان ماند.

## بررسی صحت

| مورد | canonical | doctorate-reg-002 |
|---|---|---|
| اسناد تغییرکرده | ۲ | ۱ |
| اسناد ناخواسته | ۰ | ۰ |
| تاریخ نامعتبر | ۰ | ۰ |
| chunkهای تغییریافته | ۱۷ | ۶ |
| متن chunkها | unchanged | unchanged |
| chunk metadata mismatch | ۰ | ۰ |
| articles | ۲ | ۱ |
| outline | ۲ | ۰ |
| audit log | ۲ entry (کل ۱۱) | ۱ entry (کل ۱۲) |
| `reindex_pending` | true | true |
| قالب manifest | BOM + CRLF | BOM + CRLF |

## تست‌ها

```
Full backend بعد از canonical: 493 passed, 1 warning in 3.18s
Full backend بعد از doctorate-reg-002: 493 passed, 1 warning in 4.28s
```

## Commitها

```text
52ec5a6 data(metadata): canonicalize two non-P1 Jalali dates
540b0a4 data(metadata): split doctorate-regulation-002 approval and revision dates
```

## باقی‌ماندهٔ A2c

- ستون `calendar` در manifest (نیاز به backfill ۱۸۶۱ chunk / ۱۸۲ article / ۱۷۴ outline).
- merge کامل در `build_manifest.py` (guard اضافه شده، ولی merge نه).
- `parent_doc_id` دو الحاقیه — والدها در corpus نیستند.
- engine A5 هنوز BLOCKED؛ `reindex_pending=true`.
