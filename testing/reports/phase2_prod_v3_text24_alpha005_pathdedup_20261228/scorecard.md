# Node-aware retrieval scorecard

- run: `testing\reports\phase2_prod_v3_text24_alpha005_pathdedup_20261228`
- baseline: `D:\Thesis\kntu-rag-release\testing\reports\phase1_prod_v3_all167_20261228`

## Overall (147 positives)

| k | doc_hit | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| 1 | 105 (0.7143) | 53 (0.3605) | 69 (0.4694) | 82 (0.5578) |
| 4 | 131 (0.8912) | 80 (0.5442) | 106 (0.7211) | 121 (0.8231) |
| 5 | 135 (0.9184) | 84 (0.5714) | 108 (0.7347) | 123 (0.8367) |
| 10 | 139 (0.9456) | 88 (0.5986) | 113 (0.7687) | 127 (0.8639) |

## By table flag (k=10)

| group | n | doc_hit | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: | ---: |
| table_20 | 20 | 18 (0.9000) | 17 (0.8500) | 17 (0.8500) | 18 (0.9000) |
| non_table_147 | 127 | 121 (0.9528) | 71 (0.5591) | 96 (0.7559) | 109 (0.8583) |

## Diff vs baseline (k=10)

| metric | new | base | gained | lost | net |
| :--- | ---: | ---: | ---: | ---: | ---: |
| doc_hit | 139 | 131 | 8 | 0 | +8 |
| node_strict | 88 | 80 | 8 | 0 | +8 |
| node_canonical | 113 | 103 | 10 | 0 | +10 |
| node_alias | 127 | 117 | 10 | 0 | +10 |

### Lost node_strict

none

### Gained node_strict

`b1v2-table-003`, `b1v2-table-005`, `b1v2-time-003`, `b1v2-time-008`, `b1v2-time-015`, `q033`, `q098`, `q100`

## By category (k=10, node alias)

| category | n | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| conditional | 10 | 5 (0.5000) | 5 (0.5000) | 7 (0.7000) |
| factual | 29 | 12 (0.4138) | 21 (0.7241) | 22 (0.7586) |
| multi_hop | 20 | 12 (0.6000) | 18 (0.9000) | 18 (0.9000) |
| numeric | 88 | 59 (0.6705) | 69 (0.7841) | 80 (0.9091) |
