# Node-aware retrieval scorecard

- run: `testing\reports\phase1_prod_v3_all167_20261228`

## Overall (147 positives)

| k | doc_hit | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| 1 | 107 (0.7279) | 58 (0.3946) | 72 (0.4898) | 86 (0.5850) |
| 4 | 129 (0.8776) | 78 (0.5306) | 101 (0.6871) | 113 (0.7687) |
| 5 | 129 (0.8776) | 78 (0.5306) | 101 (0.6871) | 113 (0.7687) |
| 10 | 131 (0.8912) | 80 (0.5442) | 103 (0.7007) | 117 (0.7959) |

## By table flag (k=10)

| group | n | doc_hit | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: | ---: |
| table_20 | 20 | 14 (0.7000) | 15 (0.7500) | 15 (0.7500) | 16 (0.8000) |
| non_table_147 | 127 | 117 (0.9213) | 65 (0.5118) | 88 (0.6929) | 101 (0.7953) |

## By category (k=10, node alias)

| category | n | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| conditional | 10 | 5 (0.5000) | 5 (0.5000) | 7 (0.7000) |
| factual | 29 | 12 (0.4138) | 20 (0.6897) | 21 (0.7241) |
| multi_hop | 20 | 11 (0.5500) | 15 (0.7500) | 15 (0.7500) |
| numeric | 88 | 52 (0.5909) | 63 (0.7159) | 74 (0.8409) |
