# Node-aware retrieval scorecard

- run: `testing\reports\phase2_prod_v3_path32_alpha005_20261228`
- baseline: `D:\Thesis\kntu-rag-release\testing\reports\phase1_prod_v3_all167_20261228`

## Overall (147 positives)

| k | doc_hit | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| 1 | 117 (0.7959) | 67 (0.4558) | 86 (0.5850) | 96 (0.6531) |
| 4 | 136 (0.9252) | 85 (0.5782) | 110 (0.7483) | 123 (0.8367) |
| 5 | 139 (0.9456) | 85 (0.5782) | 110 (0.7483) | 124 (0.8435) |
| 10 | 140 (0.9524) | 90 (0.6122) | 114 (0.7755) | 129 (0.8776) |

## By table flag (k=10)

| group | n | doc_hit | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: | ---: |
| table_20 | 20 | 19 (0.9500) | 17 (0.8500) | 17 (0.8500) | 18 (0.9000) |
| non_table_147 | 127 | 121 (0.9528) | 73 (0.5748) | 97 (0.7638) | 111 (0.8740) |

## Diff vs baseline (k=10)

| metric | new | base | gained | lost | net |
| :--- | ---: | ---: | ---: | ---: | ---: |
| doc_hit | 140 | 131 | 9 | 0 | +9 |
| node_strict | 90 | 80 | 10 | 0 | +10 |
| node_canonical | 114 | 103 | 12 | 1 | +11 |
| node_alias | 129 | 117 | 13 | 1 | +12 |

### Lost node_strict

none

### Gained node_strict

`b1v2-multi-007`, `b1v2-table-003`, `b1v2-table-005`, `b1v2-time-003`, `b1v2-time-008`, `b1v2-time-015`, `q025`, `q033`, `q098`, `q100`

## By category (k=10, node alias)

| category | n | node strict | node canonical | node alias |
| :--- | ---: | ---: | ---: | ---: |
| conditional | 10 | 5 (0.5000) | 5 (0.5000) | 8 (0.8000) |
| factual | 29 | 13 (0.4483) | 22 (0.7586) | 23 (0.7931) |
| multi_hop | 20 | 13 (0.6500) | 18 (0.9000) | 18 (0.9000) |
| numeric | 88 | 59 (0.6705) | 69 (0.7841) | 80 (0.9091) |
