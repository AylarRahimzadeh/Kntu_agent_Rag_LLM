"""Tests for evaluation.inspect_mapping.Inspector.

The heavy lifting (matching) lives in NodeResolver and is covered by
test_node_resolver.  Here we only exercise the audit helper's own logic —
pair flattening/filtering, the consistency check, and that the review printout
runs — by constructing an Inspector directly from a tiny synthetic tree, so no
ingestion pipeline / hazm is required.
"""
from __future__ import annotations

from core.constants import BREADCRUMB_SEP as SEP
from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from evaluation.inspect_mapping import Inspector, _walk
from evaluation.node_resolver import NodeResolver


def _node(nid, title, crumb, children=None, content="متن نمونه"):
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


def _inspector(records):
    root_t = "سند"
    m1 = _node("d-0001", "ماده ۱.", f"{root_t}{SEP}ماده ۱.")
    m2 = _node("d-0002", "ماده ۲.", f"{root_t}{SEP}ماده ۲.")
    root = _node("d-0000", root_t, root_t, children=[m1, m2], content="")
    tree = HierarchyTree(doc_id="d", root=root)

    resolver = NodeResolver(normalizer=lambda s: s)  # identity; canonical handles dots
    resolver.add_tree("doc.md", tree)
    node_by_id = {n.node_id: n for n in _walk(root)}
    return Inspector(node_by_id=node_by_id, resolver=resolver, records=records)


def _records():
    return [
        {"id": "q1", "category": "factual", "question": "؟",
         "relevant": [{"doc": "doc.md", "node": "ماده ۱",
                       "node_id": "d-0001", "resolve_status": "resolved",
                       "resolve_via": "title"}]},
        {"id": "q2", "category": "negative", "question": "؟", "relevant": []},
        {"id": "q3", "category": "numeric", "question": "؟",
         "relevant": [{"doc": "doc.md", "node": "ماده ۲",
                       "node_id": "d-0002", "resolve_status": "resolved",
                       "resolve_via": "label"}]},
        {"id": "q4", "category": "multi_hop", "question": "؟",
         "ground_truth_answer": "پاسخِ مرجع",
         "relevant": [{"doc": "doc.md", "node": "ماده ۱",
                       "node_id": "d-0001", "resolve_status": "resolved",
                       "resolve_via": "title"},
                      {"doc": "doc.md", "node": "ماده ۲",
                       "node_id": "d-0002", "resolve_status": "resolved",
                       "resolve_via": "title"}]},
    ]


def test_pairs_skips_negatives():
    insp = _inspector(_records())
    pairs = insp.pairs()
    # q1(1) + q3(1) + q4(2) = 4; q2 (negative) contributes none
    assert len(pairs) == 4


def test_pairs_filter_by_category():
    insp = _inspector(_records())
    assert len(insp.pairs(category="factual")) == 1
    assert len(insp.pairs(category="multi_hop")) == 2
    assert len(insp.pairs(category="negative")) == 0


def test_pairs_filter_by_via():
    insp = _inspector(_records())
    assert len(insp.pairs(via="title")) == 3       # q1 + both q4 nodes
    assert len(insp.pairs(via="label")) == 1       # q3


def test_consistency_check_passes_for_correct_file():
    insp = _inspector(_records())
    assert insp.consistency_check() == []          # everything reproduces


def test_consistency_check_detects_wrong_node_id():
    records = _records()
    records[0]["relevant"][0]["node_id"] = "d-0002"   # q1 should be d-0001
    insp = _inspector(records)
    mismatches = insp.consistency_check()
    assert len(mismatches) == 1
    assert mismatches[0][0]["id"] == "q1"


def test_consistency_check_flags_unknown_node_id():
    records = _records()
    records[0]["relevant"][0]["node_id"] = "d-9999"   # not in tree at all
    insp = _inspector(records)
    mismatches = insp.consistency_check()             # also prints the ⚠ warning
    assert len(mismatches) == 1


def test_review_runs_without_error():
    insp = _inspector(_records())
    shown = insp.review(n=10)                       # samples all available pairs (4)
    assert len(shown) == 4


def test_review_filter_via_label():
    insp = _inspector(_records())
    shown = insp.review(via="label", show_all=True)
    assert len(shown) == 1
    assert shown[0][1]["node_id"] == "d-0002"


# -- record-grouped review (multi-hop) -------------------------------------

def test_records_with_relevant_skips_negatives():
    insp = _inspector(_records())
    recs = insp.records_with_relevant()
    ids = {r["id"] for r in recs}
    assert ids == {"q1", "q3", "q4"}               # q2 (negative) excluded


def test_records_multi_hop_only():
    insp = _inspector(_records())
    recs = insp.records_with_relevant(multi_hop_only=True)
    assert [r["id"] for r in recs] == ["q4"]       # only the >=2-node question


def test_review_records_groups_all_nodes_of_a_question():
    insp = _inspector(_records())
    shown = insp.review_records(multi_hop_only=True, show_all=True)
    assert len(shown) == 1                          # one question...
    assert len(shown[0]["relevant"]) == 2          # ...with both its nodes together


def test_review_records_category_filter():
    insp = _inspector(_records())
    shown = insp.review_records(category="factual", show_all=True)
    assert [r["id"] for r in shown] == ["q1"]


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
