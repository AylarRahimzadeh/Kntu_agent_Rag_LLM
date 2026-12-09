# A2c — calendar=jalali backfill (2026-12-09)

## دامنه

- افزودن ستون `calendar` به manifest برای همهٔ ۱۸۳ ردیف.
- پر کردن `calendar=jalali` در رکوردهای `knowledge` که `doc_id` دارند:
  - ۱۵۰۵ chunk
  - ۱۷۱ article
  - ۱۶۸ outline
- `cross_refs.jsonl` و `gold_questions.jsonl` دست‌نخورده ماندند (فیلد `doc_id` ندارند).
- هیچ متن/مقدار معنایی دیگری تغییر نکرد.

## Dry-run

`dry_run.json`:

| فایل | رکورد نیازمند calendar |
|---|---:|
| manifest | ۱۸۳ ردیف (افزودن ستون) |
| chunks | ۱۵۰۵ |
| articles | ۱۷۱ |
| outline | ۱۶۸ |
| cross_refs | ۰ |
| gold_questions | ۰ |

## Backup

```
D:\Thesis\kntu-rag-release\dataset-audit\backups\calendar_20261209_194621_841144
```

شامل manifest + همهٔ `knowledge/*.jsonl` + `SHA256SUMS.txt`. صحت hashها: **OK**.

## Hashها

| فایل | قبل | بعد |
|---|---|---|
| `manifest.csv` | `98d6dd91cc586baf0f45aee95f8dff2fa8a26196d348541a8868fae9ee646071` | `51b54f578b24da8b4528f20cce7977e475e93de16bf4998edf1a476b96cea113` |
| `chunks.jsonl` | `75cb016c257e2f1f9d6b2a0dacd44cca3383a2edd32029d421ea1c6eed9dea4b` | `e648ffdc744a47640c097b48d798f555f286b5154363203bcae39a5a4d178fa1` |
| `articles.jsonl` | `50953b099efedd61b1008adf45b8ff3241ef70ab9f970c0a90ee0a3c0667ac86` | `2264e1c01ec2ac562a0c9c097ff08486c12ee35049afbb7c493729b1b8945c69` |
| `outline.jsonl` | `7bb3e495cdeaf52c96a361d7c6a050d74b5f44bb5845a974d2c1ffb3445c09c3` | `3b81ea8cce47a1fba65869aacabfd50224e70fd91a5e0676a0f6f1b9ab0b34ae` |
| `cross_refs.jsonl` | `d9d04fe4127a7a6ea4a682e2822017f144c04561b7a8c95ab743adccfced5cf1` | بدون تغییر |
| `gold_questions.jsonl` | `034ddb182b503178e3883481180b51fdfe27ed9dd52cd633fe61b348f3c7d11f` | بدون تغییر |

## بررسی صحت

| مورد | نتیجه |
|---|---|
| manifest calendar | همهٔ ۱۸۳ ردیف `jalali` |
| chunks calendar | ۱۸۶۱/۱۸۶۱ `jalali` |
| articles calendar | ۱۸۲/۱۸۲ `jalali` |
| outline calendar | ۱۷۴/۱۷۴ `jalali` |
| محتوا بدون calendar | کاملاً یکسان با backup |
| قالب manifest | UTF-8 BOM + CRLF حفظ شد |
| audit | یک entry در `dataset-audit/audit/calendar_backfill.jsonl` |
| idempotency | dry-run دوم: `changed=false`، `changed_rows=0` |
| `reindex_pending` | `true` |

diff خطی بزرگ است چون ستون جدید به همهٔ ردیف‌های manifest و فیلد جدید به ۱۵۰۵+۱۷۱+۱۶۸ رکورد اضافه شده؛ هیچ مقدار دیگری تغییر نکرد.

## تست‌ها

```
Backfill tool: 4 passed
Full backend: 493 passed, 1 warning in 3.49s
```

## Commitها

```text
73532ce feat(dataset): add calendar=jalali backfill tool
8960ee6 data(metadata): backfill calendar=jalali into manifest and knowledge
```

## وضعیت A2c

- ✅ canonical dates
- ✅ doctorate-regulation-002
- ✅ build_manifest merge (`--merge-approved-metadata`)
- ✅ calendar column + knowledge backfill
- ⛔ `parent_doc_id` دو الحاقیه: والدها در corpus نیستند؛ قابل رفع بدون افزودن سند نیست.

A2c از نظر داده‌ای بسته است؛ فقط engine A5 (redeploy/reindex) منتظر سرور است و `reindex_pending=true` باقی است.
