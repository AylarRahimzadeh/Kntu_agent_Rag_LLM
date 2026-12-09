# A2b — P1 metadata write report (2026-12-09)

## خلاصه

- **APPROVE** دریافت شد و فقط ۹ سند تأییدشده write شدند.
- **۳۳۳ chunk**، **۸ article** و **۴ outline** رکورد metadata همگام شدند؛ متن chunkها **تغییر نکرد**.
- `bachelor-regulation_amendment-001` با `status=archived` ثبت شد (duplicate؛ از قبل هم ۰ chunk داشت).
- دو تاریخ نامعتبر `1394/06/63` و `1388/03/63` اصلاح شدند.
- `reindex_pending=true` است؛ Chroma محلی rebuild نشد (chromadb نصب نیست) و engine redeploy انجام نشد.
- pytest کامل بک‌اند: **464 passed**.

## فایل‌های این گزارش

| فایل | توضیح |
|---|---|
| `approved_patches.json` | دامنهٔ دقیق تأییدشده |
| `dry_run.json` / `dry_run_summary.md` / `dry_run_diff.txt` | dry-run قبل از write |
| `write_results.json` | خروجی ۹ فراخوانی `metadata_edit.py --write --yes` |
| `verification.json` | بررسی کامل manifest/chunks/articles/audit/reindex |
| `hashes.json` | SHA256 قبل/بعد |
| `final_diff.md` / `final_diff.csv` | diff معنایی نهایی |
| `backup_path.txt` | مسیر backup دستی |
| `verify_dataset.txt` / `build_knowledge_base_readonly.txt` | verify دیتاست |
| `pytest.txt` | خروجی کامل pytest |
| `redeploy_checklist.md` | checklist A5 |

## ۱. Backup و diff نهایی

### Backup دستی (timestamp‌دار)

```
D:\Thesis\kntu-rag-release\dataset-audit\backups\p1_apply_20261209_193346
```

شامل `manifest.csv`، `manifest_review.csv`، `manifest_stats.json`، همهٔ `knowledge/*.jsonl` و `SHA256SUMS.txt` (۸ فایل). صحت همهٔ hashها بعد از write دوباره بررسی شد: **OK**.

علاوه بر آن، هر ۹ write یک backup خودکار هم ساخت:
`dataset-audit/backups/metadata_20261209_1603*` (مسیرها در `write_results.json`).

### Diff معنایی (۱۴ تغییر در ۹ سند)

```text
all-regulation-001                    approval_date      1402/04/25 -> 1402/07/01
all-regulation_amendment-001          approval_date      1393/9/4   -> 1393/09/04
all-regulation_amendment-001          amendment_date     (new)      -> 1393/09/04
bachelor-master-regulation-001        approval_date      1393/05/05 -> 1393/04/25
bachelor-regulation-003               effective_date     -          -> 1402/06/01
bachelor-regulation_amendment-001     status             current    -> archived
bachelor-regulation_amendment-001     approval_date      1393/9/4   -> 1393/09/04
bachelor-regulation_amendment-001     amendment_date     (new)      -> 1393/09/04
doctorate-form-003                    approval_date      1394/06/63 -> 1394/06/11
doctorate-form-004                    approval_date      1388/03/63 -> 1388/03/09
doctorate-regulation-001              approval_date      1397/03/01 -> 1398/03/21
doctorate-regulation_amendment-001    approval_date      1393/11/21 -> 1394/02/01
doctorate-regulation_amendment-001    amendment_date     (new)      -> 1394/02/01
doctorate-regulation_amendment-001    effective_date     -          -> 1394/02/01
```

دو ستون جدید به manifest اضافه شد: `amendment_date`, `parent_doc_id`.
۱۷۴ سند دیگر فقط در این دو ستون مقدار `-` گرفتند؛ هیچ مقدار دیگری تغییر نکرد.
به همین دلیل diff خطی CSV برای همهٔ ۱۸۴ خط تغییر نشان می‌دهد؛ diff معنایی در `final_diff.csv` است.

`manifest_review.csv` فقط در یک سلول به‌روز شد:
`bachelor-regulation_amendment-001.status: current -> archived`.

## ۲. Hashهای قبل/بعد

| فایل | قبل | بعد |
|---|---|---|
| `manifest.csv` | `7988465a76fb5ac3a76ad4e187586def19ab0b07841637d1ba7fbb5baddf9128` | `8f2274134dbab108c7914ec71eb53538525d925809dfaf8c578daa52efafc8d0` |
| `chunks.jsonl` | `480a565d497632e82b3b8aa94ae891f39b2757bb44b592f5b46b456d37b16c17` | `f4bf9107fee7f036dc4e9e3888d9ec02623457d50a5f2d524ed086686a39aca5` |
| `articles.jsonl` | `0b1e94883184fc78d233643d58d45e513462b4f8ebf1d4c1531ed72dc3e74064` | `745a7175b158ea8849376e533e50935679883f4c4ce41f566c2aa210bee037ad` |
| `outline.jsonl` | `42db3e7ec454e91bf8222d78701b3554186c3cdc5825ab9f54f296e440e83d1e` | `35065e1c95ff4c687a96de5d52f433ec18fe1df3f6f40173ceeb7656cf9d8694` |
| `manifest_review.csv` | `4a376de84a49dc79db5582754c054e0cc88768aa81d14e17322a0e6b8502134b` | `ebf0bbb56c937ee1bc060d4c25f640d489ff91450ac12e3253fda35eedbe80b8` |

Hash محتوای chunkها (`chunk_id + text`) قبل و بعد یکسان است:
`8e7c5de9658bfb55431a9160bf77146b777df7bc2911a3dcb69d3576fc56f78f`

## ۳. بررسی صحت write

| بررسی | نتیجه |
|---|---|
| اسناد تغییرکرده | ۹ (دقیقاً همان‌های تأییدشده) |
| اسناد ناخواسته | ۰ |
| سند تأییدشدهٔ جامانده | ۰ |
| mismatch در فیلدهای نوشته‌شده | ۰ |
| تاریخ نامعتبر در ۹ سند | ۰ |
| chunkها | ۱۸۶۱ قبل / ۱۸۶۱ بعد؛ ۳۳۳ رکورد metadata تغییر کرد |
| متن chunkها | unchanged |
| chunk metadata mismatch | ۰ |
| article metadata mismatch | ۰ |
| outline metadata mismatch | ۰ |
| audit log | ۹ entry، بدون مشکل |
| `reindex_pending` | `true` (`backend/index_state.json`) |
| قالب manifest | UTF-8 BOM + CRLF حفظ شد (۱۸۴ CRLF) |

`bachelor-regulation_amendment-001` در manifest `archived` است و هیچ chunk/article ندارد؛ پس از index حذف‌شده باقی می‌ماند.

## ۴. Rebuild / Verify

| کار | وضعیت |
|---|---|
| `python dataset-audit/verify_dataset.py` | **PASS** — ۱۸۳ ردیف، ۱۸۶۱ chunk، ۰ فایل گمشده، ۰ orphan، ۱ سند بدون chunk (همان duplicate) |
| `python dataset-audit/build_knowledge_base.py` (read-only) | **PASS** — ۱۸۲ سند یکتا، ۱۸۶۱ chunk، ۱۰۴۷ صفحه، ۱۲ regulation / ۳۸۸ chunk |
| metadata mapping برای engine | فیلدهای `approval_date`، `amendment_date`، `status`، `effective_date`، `valid_until`، `parent_doc_id`، `superseded_by` در `phase3_indexer.py` map می‌شوند |
| Chroma محلی | **BLOCKED** — `chromadb` در محیط نصب نیست؛ index اصلی روی engine ریموت است |
| engine call | انجام نشد (طبق محدودیت جلسه) |

`reindex_pending` عمداً `true` ماند تا بعد از redeploy/reindex موفق engine پاک شود.

## ۵. تست‌ها

| تست | نتیجه |
|---|---|
| `test_metadata_edit_service.py` + `test_metadata_edit_api.py` + `test_metadata_tools.py` | **40 passed** |
| pytest کامل بک‌اند | **464 passed**, 1 warning (Starlette/httpx deprecation) در ۸.۳۶ ثانیه |
| LLM/engine call | ۰ |

## ۶. Commitها

```text
d927efc fix(metadata): canonicalize patched dates and preserve manifest format
a630a3d docs(metadata): record approved P1 patch plan and dry-run diff
6786882 data(metadata): apply approved P1 Jalali metadata to nine documents
```

commit نهایی گزارش در ادامه همین جلسه اضافه می‌شود. هیچ pushای انجام نشده است.

## ۷. Checklist redeploy engine (A5)

جزئیات در `redeploy_checklist.md`. خلاصه:

1. کد engine را با نسخهٔ حاوی فیلدهای metadata جدید deploy کن.
2. `chunks.jsonl` جدید را در دسترس engine بگذار و `RAG_PHASE3_CHUNKS` را به آن تنظیم کن.
3. `POST /index` یا `POST /chunks` با `replace_all=true` و `finalize=true`.
4. `GET /chunks/status` و `/health` را چک کن: ۱۸۶۱ chunk و BM25 همگام.
5. smoke واقعی: `approval_date=1402/07/01` برای `all-regulation-001` و `amendment_date=1394/02/01` برای `doctorate-regulation_amendment-001` در source card دیده شود.
6. مطمئن شو `bachelor-regulation_amendment-001` هرگز برنمی‌گردد.
7. بعد از موفقیت، `reindex_pending=false` را ثبت کن.

## ۸. ریسک‌ها و گام بعدی

### ریسک‌های فعلی

1. **engine فعلاً metadata قدیمی برمی‌گرداند** تا A5 انجام شود؛ UI/DB جدید است ولی source cardهای live تا reindex قدیمی‌اند.
2. `build_manifest.py` اگر دوباره اجرا شود، ستون‌های `amendment_date`/`parent_doc_id` را حذف می‌کند. تا ادغام مکانیزم merge، اجرا نکن.
3. `parent_doc_id` دو الحاقیه `-` است چون اسناد والد در ۱۸۳ سند نیستند.
4. `doctorate-regulation_amendment-001.effective_date` استنباطی است (متن صریح «از تاریخ تصویب» ندارد). اگر بازبینی حقوقی مخالف باشد، `-` شود.
5. `doctorate-regulation-002` هنوز تاریخ بازنگری (`1396/06/14`) را به‌عنوان approval دارد؛ تصویب اولیه `1395/01/17` است.
6. `manifest_review.csv` از نظر `approving_body` از قبل نسبت به manifest کهنه بود؛ در این write فقط `status` همگام شد.
7. ستون `calendar` در manifest وجود ندارد (فقط chunks مقدار `jalali` دارند).
8. دو تاریخ غیر zero-padded خارج از P1 باقی مانده: `master-syllabus-091` (`1395/1/17`) و `master-instruction-001` (`1400/8/10`).
9. `reindex_pending=true` تا زمان reindex باقی است.

### گام بعدی

```text
A5  redeploy engine + reindex + smoke  →  پاک کردن reindex_pending
 ↓
A3  فیلتر پیش‌فرض status=current
 ↓
A4  استخراج degree از query/profile
 ↓
A2c پاک‌سازی باقی‌مانده: parent docs، calendar، تاریخ‌های غیرcanonical،
    doctorate-regulation-002، merge در build_manifest
```
