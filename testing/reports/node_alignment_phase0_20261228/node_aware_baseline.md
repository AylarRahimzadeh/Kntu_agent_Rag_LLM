# سنجه‌های node-aware — خط پایهٔ فاز ۰

- مجموعهٔ طلایی: `D:\Thesis\kntu-rag-release\testing\reports\b1_frozen_test_set_20261209\b1_production_167_reviewed.jsonl`
- اجرای بازیابی مستقل: `D:\Thesis\kntu-rag-release\testing\reports\b1_retrieval_table_engine_20261221` (top_k ذخیره‌شده: 10)
- اجرای سرتاسری: `D:\Thesis\kntu-rag-release\testing\reports\b2_b3_20261221_valid`

## ۱) بازیابی مستقل مثبت‌ها

مسیرها از `top` پنج مورد ذخیره‌شده بازمحاسبه شده‌اند؛ ستون top-k ذخیره‌شده همان `doc_hit`/`node_hit` ذخیره‌شده در `items.jsonl` است (محاسبه‌شده روی همهٔ منابع برگشتی).

| گروه | n | doc@1 / doc@5 / doc@top-k | node@1 / node@5 / node@top-k |
| :--- | ---: | :--- | :--- |
| همهٔ مثبت‌ها | 147 | 0.6190 / 0.7483 / 0.7823 | 0.1701 / 0.2109 / 0.2177 |
| table_20 | 20 | 0.0500 / 0.1500 / 0.2500 | 0.0000 / 0.0000 / 0.0000 |
| non_table_147 | 127 | 0.7087 / 0.8425 / 0.8661 | 0.1969 / 0.2441 / 0.2520 |
| دسته: conditional | 10 | 0.8000 / 0.8000 / 0.8000 | 0.2000 / 0.2000 / 0.3000 |
| دسته: factual | 29 | 0.8276 / 0.8966 / 0.8966 | 0.3103 / 0.3103 / 0.3103 |
| دسته: multi_hop | 20 | 0.8500 / 1.0000 / 1.0000 | 0.2000 / 0.3500 / 0.3500 |
| دسته: numeric | 88 | 0.4773 / 0.6364 / 0.6932 | 0.1136 / 0.1477 / 0.1477 |

## ۲) اجرای سرتاسری — ساختار خطاهای گره

- مثبت‌ها: 147 | پاسخ‌داده‌شده: 125
- برخورد سند منابع نهایی: 99 از 147 = 0.6735
- برخورد گره منابع نهایی: 27 از 147 = 0.1837
- برخورد گره در مثبت‌های پاسخ‌داده‌شده: 27 از 125 = 0.2160
- سؤال‌های منفی: 20 | رد درست: 0 = 0.0000
- ماتریس تصمیم: `{"answer": {"clarify": 22, "answer": 125}, "decline": {"clarify": 11, "answer": 9}}`

| تاکسونومی | تعداد | نرخ از مثبت‌ها |
| :--- | ---: | ---: |
| refused_no_citation | 22 | 0.1497 |
| node_hit | 27 | 0.1837 |
| doc_hit_node_miss | 72 | 0.4898 |
| wrong_doc_answered | 26 | 0.1769 |

### تفکیک table_20 / non_table_147

| گروه | n | پاسخ‌داده‌شده | doc_hit | node_hit | node_hit (پاسخ‌داده‌شده) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| table_20 | 20 | 13 | 2 (0.1000) | 0 (0.0000) | 0.0000 |
| non_table_147 | 127 | 112 | 97 (0.7638) | 27 (0.2126) | 0.2411 |

### تفکیک دسته‌ها

| دسته | n | پاسخ‌داده‌شده | doc_hit | node_hit | تاکسونومی |
| :--- | ---: | ---: | ---: | ---: | :--- |
| conditional | 10 | 9 | 8 | 2 | `{"doc_hit_node_miss": 6, "node_hit": 2, "refused_no_citation": 1, "wrong_doc_answered": 1}` |
| factual | 29 | 24 | 23 | 8 | `{"refused_no_citation": 5, "doc_hit_node_miss": 15, "node_hit": 8, "wrong_doc_answered": 1}` |
| multi_hop | 20 | 18 | 18 | 5 | `{"doc_hit_node_miss": 13, "refused_no_citation": 2, "node_hit": 5}` |
| numeric | 88 | 74 | 50 | 12 | `{"node_hit": 12, "doc_hit_node_miss": 38, "refused_no_citation": 14, "wrong_doc_answered": 24}` |
