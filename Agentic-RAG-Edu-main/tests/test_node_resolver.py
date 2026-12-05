"""Tests for evaluation.node_resolver.NodeResolver.

Verifies the gold-node → node_id mapping across the three mismatch axes the
real data exhibits (H1 root, skipped sections, punctuation/spacing/digits),
plus the ambiguous / unresolved / cross-document / negative cases.

A normaliser is injected as the identity function so the tests are independent
of hazm and ``settings.yaml`` — the canonicalisation layer (_canonical) is what
the matching relies on, and it runs unconditionally.  The synthetic trees use
Persian digits and trailing dots exactly as the real headings do, while the
gold strings drop the H1 root, skip sections, and vary punctuation — mirroring
the real ``gold_qa.jsonl`` / chunk-path divergence.
"""
from __future__ import annotations

from core.constants import BREADCRUMB_SEP as SEP
from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from evaluation.node_resolver import (
    AMBIGUOUS,
    NodeResolver,
    RESOLVED,
    UNRESOLVED,
)


class _Factory:
    """Builds LegalNodes with auto ids and explicit breadcrumb paths."""

    def __init__(self, doc_id: str) -> None:
        self._doc_id = doc_id
        self._n = 0

    def node(self, title, parent_path="", children=None, content="x"):
        nid = f"{self._doc_id}-node-{self._n:04d}"
        self._n += 1
        crumb = f"{parent_path}{SEP}{title}" if parent_path else title
        return LegalNode(
            node_id=nid,
            node_type=NodeType.SECTION,
            title=title,
            content=content,
            children=children or [],
            depth=crumb.count(SEP),
            has_direct_content=bool(content.strip()),
            direct_token_count=len(content.split()),
            breadcrumb_path=crumb,
            breadcrumb_token_count=len(crumb.split()),
        )


def _doc_a():
    """Tree with two بخش-nested ماده sharing تبصره ۱, plus ماده ۱۷ and ماده ۲۵."""
    f = _Factory("docA")
    root_t = "آیین‌نامه الف"
    sec_p = f"{root_t}{SEP}بخش نخست"

    t8 = f.node("تبصره ۱.", parent_path=f"{sec_p}{SEP}ماده ۸.")
    m8 = f.node("ماده ۸.", parent_path=sec_p, children=[t8])
    t9 = f.node("تبصره ۱.", parent_path=f"{sec_p}{SEP}ماده ۹.")
    m9 = f.node("ماده ۹.", parent_path=sec_p, children=[t9])
    bakhsh = f.node("بخش نخست", parent_path=root_t, children=[m8, m9], content="")

    t17 = f.node("تبصره ۱.", parent_path=f"{root_t}{SEP}ماده ۱۷.")
    m17 = f.node("ماده ۱۷.", parent_path=root_t, children=[t17])

    sub = f.node("۱-۲۵", parent_path=f"{root_t}{SEP}ماده ۲۵ - دفاع از رساله")
    m25 = f.node("ماده ۲۵ - دفاع از رساله", parent_path=root_t, children=[sub])

    root = f.node(root_t, children=[bakhsh, m17, m25], content="")
    ids = {
        "m8": m8.node_id, "t8": t8.node_id, "m9": m9.node_id, "t9": t9.node_id,
        "m17": m17.node_id, "t17": t17.node_id, "m25": m25.node_id, "sub": sub.node_id,
    }
    return HierarchyTree(doc_id="docA", root=root), ids


def _doc_b():
    f = _Factory("docB")
    root_t = "آیین‌نامه ب"
    m1 = f.node("ماده ۱", parent_path=root_t)
    root = f.node(root_t, children=[m1], content="")
    return HierarchyTree(doc_id="docB", root=root), {"m1": m1.node_id}


def _doc_def():
    """Document with definition-style 'label: body' headings (colon truncation).

    Mirrors real data like
    ``#### الف) دانشجویان شاهد و ایثارگر: دانشجویان شاهد و ... می باشند:`` where
    the node title is the whole line but gold cites only the pre-colon label.
    """
    f = _Factory("docD")
    root_t = "آیین‌نامه تعاریف"
    sec_p = f"{root_t}{SEP}تعاریف"
    d_alef = f.node("الف) دانشجوی شاهد: به دانشجویانی گفته می‌شود که ...",
                    parent_path=sec_p)
    d_be = f.node("ب) ستاد: ستاد امور دانشجویان شاهد و ایثارگر است.",
                  parent_path=sec_p)
    defs = f.node("تعاریف", parent_path=root_t, children=[d_alef, d_be], content="")
    root = f.node(root_t, children=[defs], content="")
    ids = {"defs": defs.node_id, "alef": d_alef.node_id, "be": d_be.node_id}
    return HierarchyTree(doc_id="docD", root=root), ids


def _resolver():
    r = NodeResolver(normalizer=lambda s: s)  # identity; canonical does the work
    tree_a, ids_a = _doc_a()
    tree_b, ids_b = _doc_b()
    r.add_tree("docA.md", tree_a)
    r.add_tree("docB.md", tree_b)
    return r, ids_a, ids_b


# -- Axis A (H1 root dropped) + Axis C (trailing dot) ----------------------

def test_axis_a_and_c_unique_article():
    r, ids, _ = _resolver()
    res = r.resolve("docA.md", "ماده ۱۷")        # gold: no H1, no trailing dot
    assert res.status == RESOLVED
    assert res.node_id == ids["m17"]              # tree title is "ماده ۱۷."


# -- Axis B (skipped section) via ancestor subsequence ---------------------

def test_axis_b_skipped_section():
    r, ids, _ = _resolver()
    # gold omits "بخش نخست"; tree path is root > بخش نخست > ماده ۸. > تبصره ۱.
    res = r.resolve("docA.md", "ماده ۸ > تبصره ۱")
    assert res.status == RESOLVED
    assert res.node_id == ids["t8"]


def test_ancestor_disambiguates_shared_title():
    r, ids, _ = _resolver()
    # "تبصره ۱" exists under ماده ۸/۹/۱۷ — ancestor picks the right one.
    assert r.resolve("docA.md", "ماده ۹ > تبصره ۱").node_id == ids["t9"]
    assert r.resolve("docA.md", "ماده ۱۷ > تبصره ۱").node_id == ids["t17"]


# -- Axis C (hyphen spacing + digit form) ----------------------------------

def test_axis_c_hyphen_and_digits():
    r, ids, _ = _resolver()
    # gold hyphen spacing differs from tree ("۲۵- دفاع" vs "۲۵ - دفاع")
    assert r.resolve("docA.md", "ماده ۲۵- دفاع از رساله").node_id == ids["m25"]
    # numbered subsection "۱-۲۵"
    res = r.resolve("docA.md", "ماده ۲۵ - دفاع از رساله > ۱-۲۵")
    assert res.status == RESOLVED
    assert res.node_id == ids["sub"]


# -- Ambiguous / unresolved ------------------------------------------------

def test_ambiguous_without_ancestor():
    r, _, _ = _resolver()
    res = r.resolve("docA.md", "تبصره ۱")       # 3 candidates, no disambiguator
    assert res.status == AMBIGUOUS
    assert res.node_id is None
    assert len(res.candidates) == 3


def test_unresolved_missing_node():
    r, _, _ = _resolver()
    res = r.resolve("docA.md", "ماده ۹۹")
    assert res.status == UNRESOLVED
    assert res.node_id is None


def test_unresolved_unknown_doc():
    r, _, _ = _resolver()
    assert r.resolve("does_not_exist.md", "ماده ۱").status == UNRESOLVED


# -- Per-document scoping (cross-document safety) ---------------------------

def test_per_document_scoping():
    r, _, ids_b = _resolver()
    assert r.resolve("docB.md", "ماده ۱").node_id == ids_b["m1"]
    # docA has no "ماده ۱" — must NOT leak across documents.
    assert r.resolve("docA.md", "ماده ۱").status == UNRESOLVED


# -- Dataset-level report (incl. negative records) -------------------------

def test_resolve_dataset_counts_and_skips_negatives():
    r, ids, ids_b = _resolver()
    records = [
        {"id": "q1", "relevant": [{"doc": "docA.md", "node": "ماده ۱۷"}]},
        {"id": "q2", "relevant": [{"doc": "docA.md", "node": "ماده ۸ > تبصره ۱"},
                                   {"doc": "docB.md", "node": "ماده ۱"}]},  # cross-doc
        {"id": "q3", "relevant": []},                                       # negative
        {"id": "q4", "relevant": [{"doc": "docA.md", "node": "تبصره ۱"}]},  # ambiguous
        {"id": "q5", "relevant": [{"doc": "docA.md", "node": "ماده ۹۹"}]},  # unresolved
    ]
    report = r.resolve_dataset(records)
    assert report.total_pairs == 5            # negative contributes 0
    assert report.resolved == 3
    assert report.ambiguous == 1
    assert report.unresolved == 1
    assert len(report.problems) == 2


# -- Definition-heading label fallback ("label: body" headings) ------------

def _def_resolver():
    r = NodeResolver(normalizer=lambda s: s)
    tree, ids = _doc_def()
    r.add_tree("docD.md", tree)
    return r, ids


def test_label_fallback_resolves_definition_heading():
    r, ids = _def_resolver()
    # gold cites only the label; tree title is "الف) دانشجوی شاهد: ...body..."
    res = r.resolve("docD.md", "تعاریف > الف) دانشجوی شاهد")
    assert res.status == RESOLVED
    assert res.node_id == ids["alef"]
    assert res.via == "label"        # matched via the colon-label fallback


def test_exact_title_still_wins_over_label():
    r, ids = _def_resolver()
    # full heading (with body) must match by title, not trigger the fallback
    res = r.resolve("docD.md", "ب) ستاد: ستاد امور دانشجویان شاهد و ایثارگر است.")
    assert res.status == RESOLVED
    assert res.node_id == ids["be"]
    assert res.via == "title"


def test_label_fallback_does_not_misfire_on_plain_nodes():
    # docA has no colon headings → its label index is empty → resolution must
    # always go through the title path, never the fallback.
    r, ids, _ = _resolver()
    res = r.resolve("docA.md", "ماده ۸")   # tree title "ماده ۸." (trailing dot)
    assert res.status == RESOLVED
    assert res.node_id == ids["m8"]
    assert res.via == "title"


# -- export_resolved (enriched gold artifact) ------------------------------

def test_export_resolved_writes_enriched_jsonl():
    import json
    import os
    import tempfile

    r, ids, ids_b = _resolver()
    records = [
        {"id": "q1", "category": "factual",
         "relevant": [{"doc": "docA.md", "node": "ماده ۱۷"},
                      {"doc": "docB.md", "node": "ماده ۱"}]},
        {"id": "q2", "category": "negative", "relevant": []},
        {"id": "q3", "category": "factual",
         "relevant": [{"doc": "docA.md", "node": "ماده ۹۹"}]},   # unresolved
    ]
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "resolved_gold.jsonl")
        prob = os.path.join(d, "problems.txt")
        report = r.export_resolved(records, out, problems_path=prob)

        assert report.resolved == 2
        assert report.unresolved == 1
        assert os.path.exists(prob)

        with open(out, encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        assert len(rows) == 3
        by_id = {row["id"]: row for row in rows}

        # resolved pairs gain node_id + provenance, other fields untouched
        q1 = by_id["q1"]
        assert q1["category"] == "factual"
        assert q1["relevant"][0]["node_id"] == ids["m17"]
        assert q1["relevant"][0]["resolve_status"] == RESOLVED
        assert q1["relevant"][0]["resolve_via"] == "title"
        assert q1["relevant"][1]["node_id"] == ids_b["m1"]

        # negative record passes through with an empty relevant list
        assert by_id["q2"]["relevant"] == []
        assert by_id["q2"]["category"] == "negative"

        # unresolved pair is recorded honestly (node_id = null)
        q3pair = by_id["q3"]["relevant"][0]
        assert q3pair["node_id"] is None
        assert q3pair["resolve_status"] == UNRESOLVED


def test_export_resolved_does_not_mutate_input():
    import tempfile
    import os

    r, _, _ = _resolver()
    records = [{"id": "q1", "relevant": [{"doc": "docA.md", "node": "ماده ۱۷"}]}]
    with tempfile.TemporaryDirectory() as d:
        r.export_resolved(records, os.path.join(d, "out.jsonl"))
    # original record's pair must be untouched (no node_id leaked in)
    assert records[0]["relevant"][0] == {"doc": "docA.md", "node": "ماده ۱۷"}


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    passed = failed = 0
    for name in [n for n in dir() if n.startswith("test_")]:
        try:
            globals()[name]()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {name}: {e!r}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
