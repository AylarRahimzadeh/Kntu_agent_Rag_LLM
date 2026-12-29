# گزارش تولیدشدهٔ خودکار — اجرای ۱۶۷ سؤالی

> این فایل از روی `items.jsonl`، `c1_sufficiency.json`، `c1_calibration.json` و گزارش‌های رفتاری تولید شده است؛ اعداد به‌صورت دستی وارد نشده‌اند.

## ماتریس تصمیم (برچسب logged)

| انتظار | پاسخ | شفاف‌سازی | مجموع |
| :--- | ---: | ---: | ---: |
| مثبت (پاسخ) | 125 | 22 | 147 |
| منفی (خودداری) | 9 | 11 | 20 |

- تعداد کل: 167؛ پاسخ استناددار: 134
- دقت تصمیم exact (logged): 0.7485
- دقت دودویی answer/non-answer: 0.8144
- غیرپاسخ روی مثبت‌ها: 22 از 147 = 0.1497
- پاسخ نادرست به منفی‌ها: 9 از 20 = 0.45
- برخورد سند (منابع نهایی استنادشده): 99 از 167 = 0.5928
- برخورد گره (منابع نهایی، مخرج 147 مثبت): 27 از 147 = 0.1837
- برخورد گره بین مثبت‌های پاسخ‌داده‌شده: 0.216

## بازامتیازدهی معنایی (فایل جداگانهٔ summary_rescored.json)

- دقت دقیق پنج‌کلاسه: 0.8024
- دقت دودویی answer/non-answer: 0.8144
- ماتریس: `{"answer": {"decline": 20, "answer": 125, "clarify": 2}, "decline": {"decline": 9, "redirect": 2, "answer": 9}}`

## C1 — کفایت شواهد

| سنجه | مقدار |
| :--- | ---: |
| آیتم‌ها (مثبت/منفی) | 134 (125/9) |
| توزیع سطوح | `{"partial": 50, "sufficient": 77, "none": 7}` |
| `partial` روی مثبت‌ها | 45/125 = 0.36 |
| `partial` روی منفی‌ها | 5 |
| `none` روی مثبت‌ها | 3/125 = 0.024 |
| `none` روی منفی‌ها | 4 |
| نرخ پاسخ نادرست | 0 از 9 = 0.0 |
| نرخ خودداری نادرست | 3 از 125 = 0.024 |
| ECE / Brier | 0.25 / 0.1971 |

### جاروب آستانه

| آستانه | نرخ پاسخ نادرست | نرخ خودداری نادرست | شفاف‌سازی روی مثبت‌ها |
| ---: | ---: | ---: | ---: |
| 0.5 | 0.0 | 0.024 | 0.36 |
| 0.6 | 0.0 | 0.024 | 0.288 |
| 0.7 | 0.0 | 0.024 | 0.272 |
| 0.8 | 0.3333 | 0.024 | 0.184 |
| 0.9 | 0.5556 | 0.024 | 0.008 |
| 1.0 | 0.5556 | 0.016 | 0.0 |

## تحلیل خطای سطح گره

- تاکسونومی: `{"refused_no_citation": 22, "node_hit": 27, "doc_hit_node_miss": 72, "wrong_doc_answered": 26}`
- برخورد گره در کل مثبت‌ها: 0.1837
- برخورد گره در مثبت‌های پاسخ‌داده‌شده: 0.216
- بازیابی مستقل top-10: سند 115، گره 32

## جدول رفتاری

| رفتار | تعداد | قبولی مبنا | قبولی بازآزمون |
| :--- | ---: | ---: | ---: |
| پاسخ مستند | 30 | 28 | 30 |
| خودداری صادقانه | 16 | 14 | 14 |
| شفاف‌سازی | 11 | 8 | 10 |
| تعامل اجتماعی | 8 | 8 | 8 |
| هدایت پیام | 5 | 5 | 5 |
| مجموع | 70 | 63 | 67 |

## Provenance

```json
{
  "provenance": "post-hoc reconstructed from README.md, rag_settings.json, summary.json; missing fields are null",
  "stage": "b2_b3_c1_c2_valid_20261221",
  "dataset": "D:\\Thesis\\kntu-rag-release\\testing\\reports\\b1_frozen_test_set_20261209\\b1_production_167_reviewed.jsonl",
  "dataset_sha256": "a7de7882cad0b89f4b7b6c01bdba9cf289c4e55497ca9259ec5bd5223d6185a5",
  "engine": {
    "build_id": "phase3-v2-table",
    "indexed_chunks": 3491,
    "embedding_model": "HooshvareLab/bert-fa-base-uncased",
    "reranker_model": "safora/reranker-xlm-roberta-large"
  },
  "backend_rag_settings": {
    "chunking_strategy": "adaptive",
    "chunking_mode": "auto",
    "max_chunk_tokens": 512,
    "min_chunk_tokens": 384,
    "overlap_tokens": 64,
    "retrieval_top_k": 8,
    "rerank_enabled": true,
    "rerank_top_k": 4,
    "dense_weight": 0.5,
    "sparse_weight": 0.5,
    "reranker_model": "safora/reranker-xlm-roberta-large",
    "embedding_model": "HooshvareLab/bert-fa-base-uncased",
    "agent_mode_default": "rag",
    "temperature": 0.0,
    "max_tokens": 1024,
    "agentic_v2_enabled": true,
    "evidence_sufficiency_enabled": false
  },
  "policy_mode": "shadow",
  "deterministic_router_mode": null,
  "evidence_sufficiency_enabled": false,
  "generation_model": "gemma-4-e4b",
  "judge_model": "gemma-4-e4b",
  "c2_verifier": "llm-lmstudio",
  "notes": [
    "weights/reranker/embedding inferred from README.md + rag_settings.json",
    "deterministic_router_mode was not recorded at runtime; left null",
    "git_commit not recorded at runtime; left null"
  ]
}
```
