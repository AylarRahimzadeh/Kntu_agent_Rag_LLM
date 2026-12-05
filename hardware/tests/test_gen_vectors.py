from __future__ import annotations

import json
from pathlib import Path

from gen_vectors import (
    FORMAT_VERSION,
    PROFILE,
    codepoints_path,
    edge_vectors,
    parse_hex_bytes,
    parse_meta,
    sizes_path,
    strip_frontmatter,
    vector_paths,
    verify,
    write_vector,
)
from hw_profile import decode_utf8, tokens_from_bytes


def test_strip_gemini_frontmatter() -> None:
    text = (
        "---\n"
        'source_pdf: "1_text.pdf"\n'
        'converter: "gemini"\n'
        "---\n"
        "\n"
        "# متن سند\n"
    )
    assert strip_frontmatter(text) == "\n# متن سند\n"


def test_strip_regulation_frontmatter() -> None:
    text = (
        "---\n"
        "regulation_title: آیین‌نامه\n"
        "is_current: true\n"
        "source_filename: 6_text.pdf\n"
        "---\n"
        "\n"
        "بند اول\n"
    )
    assert strip_frontmatter(text) == "\nبند اول\n"


def test_keep_markdown_horizontal_rule() -> None:
    # No YAML-like key/value lines: this is document content, not metadata.
    text = "---\n\nمتن سند\n\n---\n"
    assert strip_frontmatter(text) == text


def test_plain_document_is_unchanged() -> None:
    text = "# عنوان\n\nمتن ساده\n"
    assert strip_frontmatter(text) == text


def test_write_vector_round_trip(tmp_path: Path) -> None:
    data = "می\u200cشود ماده ۱۲".encode("utf-8") + b"\xffabc"

    entry = write_vector(
        tmp_path,
        "corpus/sample",
        data,
        kind="corpus",
        source="sample.md",
        debug_text=True,
    )
    bytes_path, tokens_path, meta_path = vector_paths(tmp_path, "corpus/sample")
    cps_path = codepoints_path(tmp_path, "corpus/sample")
    sizes = sizes_path(tmp_path, "corpus/sample")

    assert bytes_path.exists()
    assert cps_path.exists()
    assert tokens_path.exists()
    assert meta_path.exists()
    assert sizes.exists()
    assert meta_path.with_suffix(".debug.txt").exists()
    assert parse_hex_bytes(bytes_path) == data

    meta = parse_meta(meta_path)
    assert meta["profile"] == PROFILE
    assert meta["format_version"] == str(FORMAT_VERSION)
    assert meta["kind"] == "corpus"
    assert meta["source"] == "sample.md"
    assert int(meta["bytes"]) == len(data)

    cps = [line for line in cps_path.read_text(encoding="ascii").splitlines() if line]
    golden_cps = [f"{cp:08x}" for cp in decode_utf8(data)]
    assert cps == golden_cps
    assert int(meta["codepoints"]) == len(golden_cps)
    assert entry["codepoints"] == len(golden_cps)

    expected = [line for line in tokens_path.read_text(encoding="ascii").splitlines() if line]
    golden = [
        f"{tok.hash:016x} {tok.length:04x} {1 if tok.is_number else 0}"
        for tok in tokens_from_bytes(data)
    ]
    assert expected == golden
    assert int(meta["tokens"]) == len(golden)
    assert entry["tokens"] == len(golden)
    assert entry["hash_collisions"] == 0
    assert sizes.read_text(encoding="ascii").split() == [
        str(len(data)),
        str(len(golden_cps)),
        str(len(golden)),
    ]


def test_verify_accepts_generated_vector(tmp_path: Path) -> None:
    data = "دانشگاه ۱۴۰۰".encode("utf-8")
    entry = write_vector(
        tmp_path,
        "edge/sample",
        data,
        kind="edge",
        source="unit test",
    )
    manifest = {
        "profile": PROFILE,
        "format_version": FORMAT_VERSION,
        "vectors": [entry],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    assert verify(tmp_path) == 0


def test_verify_detects_tampered_token(tmp_path: Path) -> None:
    data = b"abc 123"
    entry = write_vector(
        tmp_path,
        "edge/sample",
        data,
        kind="edge",
        source="unit test",
    )
    manifest = {
        "profile": PROFILE,
        "format_version": FORMAT_VERSION,
        "vectors": [entry],
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    _, tokens_path, _ = vector_paths(tmp_path, "edge/sample")
    tokens_path.write_text(f"{'0' * 16} 0001 0\n", encoding="ascii")

    assert verify(tmp_path) == 1


def test_edge_vectors_cover_important_cases() -> None:
    vectors = {name: (description, data) for name, description, data in edge_vectors()}

    assert "edge/invalid_utf8" in vectors
    assert "edge/saturation" in vectors
    assert "edge/random_bytes" in vectors
    assert "edge/random_mixed" in vectors
    assert "edge/empty" in vectors
    assert vectors["edge/empty"][1] == b""

    saturation = vectors["edge/saturation"][1]
    assert len(saturation) == 70_000
    tokens = list(tokens_from_bytes(saturation))
    assert len(tokens) == 1
    assert tokens[0].length == 0xFFFF
    assert tokens[0].is_number is False

    invalid_tokens = list(tokens_from_bytes(vectors["edge/invalid_utf8"][1]))
    assert len(invalid_tokens) == 3
