"""Round-trip tests for ChromaDBStore list-valued metadata (JSON bridge).

ChromaDB rejects non-scalar metadata, so the store JSON-encodes list fields
(``covered_node_ids`` / ``covered_node_paths``) on write and decodes them on
read.  These tests verify that bridge is lossless for the data the evaluation
harness depends on, and degrades gracefully for older / malformed records.

``chromadb`` is not installed in the dev environment, but the two helpers under
test (:meth:`_encode_list_fields` / :meth:`_decode_list_fields`) never touch it.
We stub the module in ``sys.modules`` purely so the import succeeds.
"""
from __future__ import annotations

import json
import sys
import types

# --- stub chromadb so the module imports without the real dependency ---------
if "chromadb" not in sys.modules:
    _stub = types.ModuleType("chromadb")
    _stub.PersistentClient = object  # never instantiated here
    sys.modules["chromadb"] = _stub

from modules.vector_store.chroma_store import ChromaDBStore  # noqa: E402

_enc = ChromaDBStore._encode_list_fields
_dec = ChromaDBStore._decode_list_fields
_FIELDS = ChromaDBStore._LIST_FIELDS


def test_roundtrip_preserves_lists_and_order():
    """A real adaptive chunk's manifest survives encode→decode unchanged."""
    md = {
        "node_type": "SECTION",
        "covered_node_ids": ["doc-node-0008", "doc-node-0007",
                             "doc-node-0010", "doc-node-0009"],
        "covered_node_paths": ["سند > بخش ب > ماده ۵",
                               "سند > بخش ب > ماده ۵ > تبصره ۱",
                               "سند > بخش ب > ماده ۶",
                               "سند > بخش ب > ماده ۶ > تبصره ۱"],
    }
    decoded = _dec(_enc(md))
    assert decoded["covered_node_ids"] == md["covered_node_ids"]
    assert decoded["covered_node_paths"] == md["covered_node_paths"]


def test_encoded_values_are_strings():
    """ChromaDB only accepts scalars — every encoded field must be a str."""
    encoded = _enc({"covered_node_ids": ["a", "b"]})
    for field in _FIELDS:
        assert isinstance(encoded[field], str), f"{field} not a str"
    # And the str must be valid JSON.
    assert json.loads(encoded["covered_node_ids"]) == ["a", "b"]


def test_persian_not_escaped():
    """ensure_ascii=False keeps Persian readable in the stored JSON string."""
    encoded = _enc({"covered_node_paths": ["ماده ۱۷"]})
    assert "ماده ۱۷" in encoded["covered_node_paths"]
    assert "\\u" not in encoded["covered_node_paths"]


def test_missing_fields_encode_to_empty_arrays():
    """A chunk without the fields still produces symmetric '[]' entries."""
    encoded = _enc({"node_type": "SECTION"})  # no covered_* keys
    for field in _FIELDS:
        assert encoded[field] == "[]"
    decoded = _dec(encoded)
    for field in _FIELDS:
        assert decoded[field] == []


def test_decode_tolerates_legacy_records():
    """Records written before these fields existed decode to empty lists."""
    decoded = _dec({"doc_id": "x", "node_type": "SECTION"})  # no covered_* keys
    for field in _FIELDS:
        assert decoded[field] == []


def test_decode_tolerates_malformed_json():
    """A corrupt value must not raise — it degrades to an empty list."""
    decoded = _dec({"covered_node_ids": "not-json{", "covered_node_paths": "{"})
    for field in _FIELDS:
        assert decoded[field] == []


def test_decode_tolerates_non_list_json():
    """Valid JSON that isn't a list (e.g. a bare number) → empty list."""
    decoded = _dec({"covered_node_ids": "42"})
    assert decoded["covered_node_ids"] == []


def test_encode_wraps_stray_scalar():
    """Defensive: a scalar mistakenly stored under a list field is wrapped."""
    encoded = _enc({"covered_node_ids": "doc-node-0001"})
    assert json.loads(encoded["covered_node_ids"]) == ["doc-node-0001"]


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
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
