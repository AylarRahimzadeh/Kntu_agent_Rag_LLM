# -*- coding: utf-8 -*-
"""Canonical corpus includes the آیین‌نامه دوره کهاد document."""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_kahad_manifest_and_articles_exist():
    rows = list(
        csv.DictReader(
            (ROOT / "dataset-audit" / "manifest.csv").open(encoding="utf-8-sig")
        )
    )
    row = next((r for r in rows if r["doc_id"] == "bachelor-regulation-004"), None)
    assert row is not None
    assert "کهاد" in row["title"]
    assert row["degree"] == "bachelor"
    assert row["doc_type"] == "regulation"
    assert (ROOT / "final_database" / row["source_path"]).exists()
    assert (ROOT / "final_database_md" / row["md_path"]).exists()
    articles = [
        json.loads(line)
        for line in (ROOT / "dataset-audit" / "knowledge" / "articles.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    record = next(a for a in articles if a["doc_id"] == "bachelor-regulation-004")
    assert len(record["articles"]) == 16
    art4 = next(a for a in record["articles"] if a["article_no"] == 4)
    assert "۱۴" in art4["text"]


def test_kahad_chunks_present_in_v3_and_table_corpus():
    for rel in (
        "dataset-audit/knowledge_v3/chunks.jsonl",
        "dataset-audit/knowledge_table_v2/chunks_table.jsonl",
    ):
        rows = [
            json.loads(line)
            for line in (ROOT / rel).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        kahad = [r for r in rows if r.get("doc_id") == "bachelor-regulation-004"]
        assert len(kahad) == 18
        art4 = next(r for r in kahad if r["chunk_id"] == "bachelor-regulation-004:a4")
        assert "۱۴" in art4["text"]
        assert art4["hierarchy_path"].endswith("ماده ۴")
        assert all(r.get("hierarchy_path") for r in kahad)
        assert any("کهاد" in str(r.get("text")) for r in kahad)
