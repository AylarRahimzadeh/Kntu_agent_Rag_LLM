# Adaptive rerank budget + ONNX/int8 A/B (offline on frozen B1 pools)

Evaluation uses the frozen 167-question B1 set (147 positives; 20
of the positives are the table-20 subset), cached Phase-2 top-40
hybrid pools, and the exact production node-aware selection rule
(alpha=0.05, path dedup, top-k). `fixed` = current pool 12;
`adaptive` = simple/normal/complex budgets (8/12/20, torch scores);
`adaptive_onnx` = same budgets with ONNX/int8 cross-encoder scores.

## Overall (147 positives)

| mode | mean pool | doc@4 | strict@4 | canon@4 | alias@4 | doc@10 | strict@10 | canon@10 | alias@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 12.0 | 0.8912 | 0.5374 | 0.7007 | 0.7755 | 0.898 | 0.5442 | 0.7143 | 0.7891 |
| adaptive | 18.5 | 0.9184 | 0.5442 | 0.7279 | 0.8231 | 0.932 | 0.5714 | 0.7483 | 0.8435 |
| adaptive_onnx | 18.5 | 0.9184 | 0.551 | 0.7211 | 0.8163 | 0.932 | 0.5714 | 0.7483 | 0.8435 |

## Table-20 subset

| mode | doc@4 | strict@4 | alias@4 | doc@10 | strict@10 | alias@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 0.75 | 0.75 | 0.75 | 0.75 | 0.75 | 0.75 |
| adaptive | 0.85 | 0.8 | 0.85 | 0.9 | 0.85 | 0.9 |
| adaptive_onnx | 0.85 | 0.8 | 0.85 | 0.9 | 0.85 | 0.9 |

## Complexity distribution (147 positives)

| mode | simple | normal | complex |
| :--- | ---: | ---: | ---: |
| fixed | 3 | 23 | 121 |
| adaptive | 3 | 23 | 121 |
| adaptive_onnx | 3 | 23 | 121 |

## Delta vs fixed (overall)

| mode | Δdoc@4 | Δstrict@4 | Δalias@4 | Δdoc@10 | Δstrict@10 | Δalias@10 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| adaptive | +2.72 pp | +0.68 pp | +4.76 pp | +3.4 pp | +2.72 pp | +5.44 pp |
| adaptive_onnx | +2.72 pp | +1.36 pp | +4.08 pp | +3.4 pp | +2.72 pp | +5.44 pp |
