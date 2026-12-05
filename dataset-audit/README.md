# KNTU corpus — layout, provenance, and tools

This folder is the frozen knowledge base used by both the web application and the retrieval engine.
It is a snapshot of KNTU regulations, bylaws, curricula, forms, calendars, and course syllabi,
prepared for the thesis. It contains no student records and no secrets.

## Layout

```
dataset-audit/
├─ manifest.csv                 # 183 records; one row per source document
├─ manifest_stats.json          # counts by degree/type
├─ manifest_review.csv          # rows flagged for review
├─ metadata_vocab.json          # controlled vocabulary used by the manifest
├─ METADATA_SCHEMA.md           # field definitions and provenance rules
├─ report.md                    # corpus audit (duplicates, coverage, quality)
├─ conversion_report.md         # PDF -> Markdown conversion audit
├─ verification.md              # integrity verification results
├─ phase2_report.md             # article/outline extraction
├─ phase3_report.md             # chunk build
├─ phase3_data_report.md        # chunk statistics
├─ phase3_form_titles_report.md
├─ phase3_index_report.md
├─ phase4_report.md             # cross-reference graph
├─ phase7_eval_v1.md            # retrieval evaluation, v1 corpus
├─ phase7_eval_v2.md            # retrieval evaluation, structural v2 experiments
├─ phase7_page_eval*.md         # page-level evaluation variants
├─ knowledge/
│  ├─ articles.jsonl            # 123 articles / 197 notes, hierarchical
│  ├─ outline.jsonl             # outline for non-article documents
│  ├─ chunks.jsonl              # 1,861 frozen retrieval chunks (v1)
│  ├─ cross_refs.jsonl          # cross-reference graph
│  ├─ gold_questions.jsonl      # gold questions used by the audit
│  └─ stats.json                # corpus counts
├─ build_manifest.py            # rebuild manifest.csv from final_database*
├─ verify_dataset.py            # coverage + integrity checks (read-only)
├─ scan_duplicates.py           # duplicate/similarity audit
├─ phase3_build_index.py        # local Chroma/BM25 index from chunks.jsonl
├─ phase3_verify.py             # local index acceptance checks
├─ phase3_5_export.py           # professor-facing regulation export
└─ build_knowledge_base.py      # full self-contained knowledge-base export
```

The source documents live next to this folder:

- `../final_database/` — 183 PDFs arranged by degree and track;
- `../final_database_md/` — the Markdown conversions plus extracted images/assets;
- `../final_database_md/image_map.json` — image path mapping.

`manifest.csv` is the source of truth: every browser row, source download, and evaluation item is
resolved through it. `doc_id` is stable; `source_path` and `md_path` are relative to `final_database/`
and `final_database_md/` respectively.

## Runtime use

The web backend resolves these paths automatically from
`KNTU-Agentic-RAG-Chatbot-main/backend/config.py`:

```
DATASET_DIR         = <repo>/dataset-audit
FINAL_DATABASE_DIR  = <repo>/final_database
DATASET_MD_DIR      = <repo>/final_database_md
```

Override them with `KNTU_DATASET_DIR`, `KNTU_FINAL_DATABASE_DIR`, and `KNTU_DATASET_MD_DIR` if the
dataset is mounted elsewhere. Admin metadata edits are written to
`knowledge/metadata_overrides.json`, which is intentionally ignored; the frozen JSONL files are never
modified at runtime.

The engine reads `knowledge/chunks.jsonl` through `RAG_PHASE3_CHUNKS`; it does not re-chunk the PDFs.

## Verification

From the repository root, with the engine virtualenv active:

```powershell
python dataset-audit\verify_dataset.py
python dataset-audit\scan_duplicates.py
python dataset-audit\phase3_build_index.py --embedder chroma
python dataset-audit\phase3_verify.py
```

`verify_dataset.py` is read-only and prints coverage by folder, missing Markdown/source files,
empty titles, duplicate flags, and documents with zero chunks. `scan_duplicates.py` writes
`duplicates.csv`, `similarity.csv`, `stems.csv`, and `summary.json` (all ignored).

## Rebuilding

If the source PDFs or Markdown change:

```powershell
python dataset-audit\build_manifest.py       # regenerate manifest.csv + classification
python dataset-audit\scan_duplicates.py      # refresh duplicate/similarity audit
python dataset-audit\phase3_build_index.py --embedder chroma
python dataset-audit\phase3_5_export.py --preflight
python dataset-audit\phase3_5_export.py --write
python dataset-audit\build_knowledge_base.py --write
```

The scripts use paths relative to this folder and the repository root, so the release is portable.
Rebuilding the production engine index (BGE-M3 on a GPU) is a separate operation; see
`Agentic-RAG-Edu-main/serving/kaggle_runbook.md`.

## Corpus facts

| Metric | Value |
|---|---:|
| Manifest records | 183 |
| Unique documents | 182 |
| Markdown conversions | 183 |
| Articles | 123 |
| Notes | 197 |
| Retrieval chunks | 1,861 |
| Chunks with corrections | 134 |
| Chunks with page numbers | 1,047 |
| Chunks with cross-references | 100 |
| Source PDF size | ~111 MB |
| Markdown + assets size | ~1.5 MB |

The single duplicate document is marked in `manifest.csv` (`duplicate_of`) and excluded from the
deduplicated knowledge-base export; it is retained in the manifest for auditability.

## Regenerating the JSONL from Markdown

`build_knowledge_base.py` and `phase3_5_export.py` are the maintained export paths. The older
phase-0/2 fix scripts and one-off rename utilities were intentionally removed from the release;
their outputs are represented by the reports above and the frozen JSONL. This keeps the release
free of stale, machine-specific scripts while preserving the provenance and results.
