"""Table nodes in the extracted hierarchy.

A Markdown table block is a first-class ``NodeType.TABLE`` leaf:
its own node, its own breadcrumb, and its own (row-wise) chunks — instead of
being appended to the enclosing article's text.

Run standalone:

    python tests/test_table_nodes.py

Environment note: ``core.models.document`` imports numpy at module level.  The
engine venv on this machine has a broken numpy build, so the test installs a
minimal stub when the real import fails — nothing in these code paths uses
numpy arrays.
"""
from __future__ import annotations

import os
import sys
import types

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO_ROOT)

try:  # pragma: no cover - depends on the local venv
    import numpy  # noqa: F401
except Exception:  # pragma: no cover
    _np = types.ModuleType("numpy")
    _np.ndarray = object
    sys.modules["numpy"] = _np

from core.models.document import Document  # noqa: E402
from core.models.hierarchy import NodeType  # noqa: E402
from modules.ingestion.hierarchy_extractor import MarkdownHierarchyExtractor  # noqa: E402

HEADER = "| نیمسال | نام درس | واحد |"
SEPARATOR = "| :--- | :--- | :--- |"
ROWS = [f"| نیمسال {i} | درس {i} | {i} |" for i in range(1, 6)]

MD = (
    "# آیین‌نامه آموزشی\n\n"
    "## ماده ۱. جدول دروس\n\n"
    "متن ماده یک.\n\n"
    + "\n".join([HEADER, SEPARATOR] + ROWS)
    + "\n\nمتن پس از جدول.\n"
)


def _extract(md: str = MD):
    doc = Document(doc_id="doc", source_path="doc.md", raw_text=md)
    return MarkdownHierarchyExtractor().extract(doc)


def _table_of(tree):
    article = tree.root.children[0]
    tables = [c for c in article.children if c.node_type is NodeType.TABLE]
    assert len(tables) == 1, [c.node_type for c in article.children]
    return article, tables[0]


def test_table_becomes_a_table_node():
    tree = _extract()
    article, table = _table_of(tree)
    assert table.depth == article.depth + 1
    assert table.title.startswith("جدول:")
    assert table.children == []
    assert table.has_direct_content


def test_table_content_is_complete_and_not_duplicated_in_article():
    tree = _extract()
    article, table = _table_of(tree)

    assert all(row in table.content for row in ROWS)
    assert SEPARATOR in table.content
    assert "|" not in article.content, article.content
    assert "متن ماده یک." in article.content


def test_prose_after_the_table_belongs_to_the_article():
    tree = _extract()
    article, table = _table_of(tree)

    assert "متن پس از جدول." in article.content
    assert "متن پس از جدول." not in table.content


def test_table_breadcrumb_includes_the_article():
    tree = _extract()
    _, table = _table_of(tree)
    assert table.breadcrumb_path.split(" > ")[-1] == table.title
    assert "ماده ۱" in table.breadcrumb_path


def test_two_tables_produce_two_sibling_table_nodes():
    md = (
        "## ماده ۲\n\n"
        + "\n".join([HEADER, SEPARATOR, ROWS[0]])
        + "\n\nمتن وسط.\n\n"
        + "\n".join([HEADER, SEPARATOR, ROWS[1]])
        + "\n"
    )
    tree = _extract(md)
    article = tree.root.children[0]
    tables = [c for c in article.children if c.node_type is NodeType.TABLE]
    assert len(tables) == 2
    assert tables[0].depth == tables[1].depth == article.depth + 1
    assert tables[0].node_id != tables[1].node_id


def test_pipe_rows_without_separator_are_not_a_table_node():
    """بدون سطر جداکننده، جدول تشخیص داده نمی‌شود و متن معمولی می‌ماند."""
    md = "## ماده ۳\n\n| a | b |\n| c | d |\n"
    tree = _extract(md)
    article = tree.root.children[0]
    assert not any(c.node_type is NodeType.TABLE for c in article.children)
    assert "| a | b |" in article.content


def main() -> int:
    import traceback

    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in tests:
        try:
            fn()
            passed += 1
        except Exception:
            failed += 1
            print(f"FAIL {fn.__name__}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {len(tests)} total")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
