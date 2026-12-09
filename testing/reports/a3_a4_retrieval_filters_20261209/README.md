# A3 + A4 — Retrieval filters (2026-12-09)

## دامنه

- A5 اول تلاش شد و **BLOCKED** ثبت شد (بدون engine call).
- A3: فیلتر همیشگی `status=current` در `rag_service._search_real`.
- A4: استخراج degree از query با اولویت query > `student_facts`.
- هیچ write جدید روی manifest/chunks/final_database انجام نشد.
- هیچ LLM generation call و هیچ push انجام نشد.

## A5 — BLOCKED

گزارش کامل: `testing/reports/a5_engine_redeploy_20261209/README.md`

- `RAG_REMOTE_URL` خالی، `RAG_REMOTE_API_KEY` خالی، `backend/.env` وجود ندارد.
- `config.remote_enabled() == False`.
- no deploy access in this workspace.
- `/health`، `/chunks/status`، `/index` یا `/search` فراخوانی نشد؛ هیچ عدد جعلی ثبت نشد.
- `reindex_pending=true` و chunks hash `f4bf9107...` بدون تغییر باقی ماند.

## A3 — `status=current` همیشه اعمال می‌شود

فایل: `KNTU-Agentic-RAG-Chatbot-main/backend/services/rag_service.py`

قبل:

```python
degree = _degree_from_facts(student_facts)
filters = _degree_filter(degree) if degree else None
...
if filters and not sources:  # fallback
```

بعد:

```python
degree = _resolve_degree(question, student_facts)
filters = _degree_filter(degree) if degree else {"status": "current"}
...
if degree and not sources:  # fallback only for a degree filter
```

رفتار:

| حالت | فیلتر ارسالی |
|---|---|
| بدون degree | `{"status": "current"}` |
| با degree | `_degree_filter(degree)` = `{"$and":[{"status":"current"}, ...degree...]}` |
| fallback صفر نتیجه | `{"status": "current"}` (degree حذف، status می‌ماند) |
| بدون degree و صفر نتیجه | fallback تکرار نمی‌شود؛ status-only می‌ماند |

تست‌ها در `backend/tests/test_degree_filter.py`:

- `test_search_without_degree_always_sends_status_filter`
- `test_search_with_degree_sends_status_and_degree`
- `test_search_without_degree_zero_results_does_not_fallback`
- `test_search_requests_only_current_sources`
- تست قدیمی fallback: فقط status در call دوم

## A4 — استخراج degree از query

فایل: `KNTU-Agentic-RAG-Chatbot-main/backend/services/rag_service.py`

توابع جدید/تغییرکرده:

- `_normalise_degree_text`: lowercase، ZWNJ → space، `ي/ك` عربی → `ی/ک`، حذف نقطه (`Ph.D.` → `phd`)، collapse فاصله‌ها.
- `_match_degree`: **longest label first**؛ بنابراین `کارشناسی ارشد` قبل از `کارشناسی` بررسی می‌شود.
- `_degree_from_query`: استخراج از خود سؤال.
- `_resolve_degree`: `query or student_facts`؛ اولویت query صریح.
- `_degree_from_facts` حالا از همان `_match_degree` استفاده می‌کند.

اگر هیچ degree نبود:

```python
degree = None
filters = {"status": "current"}   # فقط status
```

### ۲۰ سؤال تست‌شده

| # | سؤال | expected |
|---:|---|---|
| 1 | شرایط فارغ‌التحصیلی کارشناسی چیست؟ | `bachelor` |
| 2 | حداقل واحد کارشناسی ارشد چقدر است؟ | `master` |
| 3 | آیین‌نامه دکتری چه می‌گوید؟ | `doctorate` |
| 4 | دکترا چند سال است؟ | `doctorate` |
| 5 | برای ارشد چند واحد لازم است؟ | `master` |
| 6 | bachelor requirements | `bachelor` |
| 7 | Master thesis submission | `master` |
| 8 | PhD admission rules | `doctorate` |
| 9 | شرایط کارشناسی‌ارشد (ZWNJ) | `master` |
| 10 | كارشناسي ارشد (Arabic yeh/kaf) | `master` |
| 11 | کارشناسی ناپیوسته | `bachelor` |
| 12 | کارشناسی ارشد و دکتری | `master` (longest label) |
| 13 | شرایط انتقالی چیست؟ | `None` |
| 14 | مرخصی تحصیلی | `None` |
| 15 | حداقل واحد | `None` |
| 16 | Ph.D. requirements | `doctorate` |
| 17 | Master's degree | `master` |
| 18 | BACHELOR | `bachelor` |
| 19 | دکتری تخصصی | `doctorate` |
| 20 | مقطع کارشناسی پیوسته | `bachelor` |

تست‌های اولویت:

- `test_query_degree_beats_profile_degree` — query=master، profile=bachelor → master
- `test_profile_degree_used_when_query_has_none` — query عمومی، profile=doctorate → doctorate
- `test_no_query_or_profile_degree_is_none` — هیچ‌کدام → `None`
- `test_search_real_uses_query_degree_over_profile` — فیلتر واقعی `_search_real` هم master است
- `test_search_real_uses_query_degree_without_profile` — سؤال دکتری بدون profile → doctorate

## تست‌ها

```
Targeted: 34 passed  (tests/test_degree_filter.py)
Full backend: 493 passed, 1 warning in 3.63s
```

خروجی کامل: `pytest.txt`

## محدودیت‌های رعایت‌شده

- هیچ LLM generation call انجام نشد.
- هیچ engine call انجام نشد (A5 BLOCKED).
- هیچ write روی manifest/chunks/final_database انجام نشد.
- هیچ push انجام نشد.
- هیچ clarification جدیدی اضافه نشد؛ فقط retrieval.

## ریسک‌ها

1. **engine live هنوز deploy نشده**؛ این فیلترها فقط وقتی اثر live دارند که A5 انجام شود.
2. در `agentic_v2` مسیر dual-retrieval، بازوی condensed جداگانه `_search_real(condensed, ...)` صدا می‌زند. اگر condensed عبارت degree را حذف کند، آن بازو ممکن است status-only شود. primary arm (سؤال اصلی) درست فیلتر می‌شود؛ برای رفع کامل می‌توان در A2c یک `degree_hint` از سؤال اصلی به هر دو بازو داد.
3. استخراج substring ممکن است در جملات حاوی چند مقطع، طولانی‌ترین برچسب را انتخاب کند (مثلاً «کارشناسی ارشد و دکتری» → master). این deterministic و مطابق longest-match است.
4. real eval برای سنجش degree leakage انجام نشده (نیازمند B1/B2).
5. `_degree_from_query` روی متن فارسی/انگلیسی heuristic است؛ «ارشد» تنها = master، «دکترا» = doctorate.

## گام بعدی

```text
A5 BLOCKED (نیازمند URL/کلید و deploy access)
 ↓
A2c: parent docs، calendar، تاریخ‌های غیرcanonical، merge در build_manifest
  یا
B1: frozen test set ≥ ۱۰۰ سؤال (بدون LLM برای ساخت)
```
