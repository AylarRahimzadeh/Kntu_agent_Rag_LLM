from __future__ import annotations

import json
from pathlib import Path

import pytest

from hw_profile import (
    FNV64_PRIME,
    Token,
    decode_utf8,
    fnv1a64_code_points,
    normalize_text,
    token_strings,
    tokens_from_bytes,
    tokens_from_text,
)

DATA = Path(__file__).resolve().parents[1] / "data"


# ---------------------------------------------------------------------------
# Normalisation rules
# ---------------------------------------------------------------------------

def test_arabic_yeh_and_kaf_are_unified() -> None:
    assert token_strings("مي كرد") == ["می", "کرد"]


def test_alef_hamza_variants_are_unified() -> None:
    assert token_strings("أ إ ٱ") == ["ا", "ا", "ا"]


def test_zwnj_is_a_token_character() -> None:
    # hazm keeps "می‌شود" as one token; so do we.
    assert token_strings("می\u200cشود") == ["می\u200cشود"]
    assert token_strings("می شود") == ["می", "شود"]


def test_diacritics_are_deleted_without_splitting() -> None:
    assert token_strings("کِتاب") == ["کتاب"]
    assert token_strings("کِتاب") == token_strings("کتاب")


def test_tatweel_is_deleted() -> None:
    assert token_strings("کـــتاب") == ["کتاب"]


def test_digits_are_mapped_to_ascii() -> None:
    assert token_strings("۱۲۳") == ["123"]
    assert token_strings("١٢٣") == ["123"]


def test_punctuation_is_a_separator() -> None:
    assert token_strings("(ماده ۱۲)") == ["ماده", "12"]
    assert token_strings("کتاب‌ها،") == ["کتاب‌ها"]
    assert token_strings("«سلام»") == ["سلام"]


def test_hyphen_is_kept_inside_a_word() -> None:
    assert token_strings("الف-ب") == ["الف-ب"]


def test_standalone_hyphen_and_zwnj_are_dropped() -> None:
    assert token_strings("- \u200c —") == []
    assert token_strings("- الف -") == ["الف"]


def test_decimal_point_splits_numbers_in_v1() -> None:
    # Documented v1 limitation: the dot is a separator.
    assert token_strings("۱۲.۵") == ["12", "5"]


def test_latin_and_email_like_text() -> None:
    assert token_strings("Email: test@example.com") == ["Email", "test", "example", "com"]


def test_empty_and_separator_only_input() -> None:
    assert list(tokens_from_text("")) == []
    assert list(tokens_from_text("  \n\t،؛؟! ")) == []


# ---------------------------------------------------------------------------
# Hashing
# ---------------------------------------------------------------------------

def test_hash_is_deterministic_and_64_bit() -> None:
    a = next(tokens_from_text("دانشگاه"))
    b = next(tokens_from_text("دانشگاه"))
    assert a.hash == b.hash
    assert 0 <= a.hash < (1 << 64)


def test_known_regression_hashes() -> None:
    # These values lock the profile.  If you intentionally change a rule,
    # update them and bump the profile version.
    expected = {
        "مي": 0x0FC9D607BB60DD04,
        "می": 0x0FC9D607BB60DD04,
        "شود": 0x85195321DF1BBFDA,
        "می\u200cشود": 0x8A40C34805BA6971,
        "ماده": 0x86EEA3212B62019B,
        "12": 0x7F89407B4BA0C0A,
        "سلام": 0x7433CBA3F4DA063E,
    }
    for text, value in expected.items():
        assert next(tokens_from_text(text)).hash == value, text


def test_hash_primitive() -> None:
    assert fnv1a64_code_points([]) == 0xCBF29CE484222325
    assert fnv1a64_code_points([0x30]) == ((0xCBF29CE484222325 ^ 0x30) * FNV64_PRIME) & ((1 << 64) - 1)


def test_token_length_and_number_flag() -> None:
    toks = list(tokens_from_text("ماده ۱۴۰۰ ۱۲a"))
    assert [t.length for t in toks] == [4, 4, 3]
    assert [t.is_number for t in toks] == [False, True, False]


# ---------------------------------------------------------------------------
# UTF-8 decoder
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "data, expected",
    [
        (b"abc", [0x61, 0x62, 0x63]),
        ("سلام".encode("utf-8"), [0x0633, 0x0644, 0x0627, 0x0645]),
        ("می\u200cشود".encode("utf-8"), [0x0645, 0x06CC, 0x200C, 0x0634, 0x0648, 0x062F]),
        (b"\xff", [0xFFFD]),
        (b"\xc3", [0xFFFD]),
        (b"\xe2\x80", [0xFFFD, 0xFFFD]),
        (b"\xf0\x9f\x98\x80", [0x1F600]),
    ],
)
def test_decode_utf8(data: bytes, expected: list[int]) -> None:
    assert list(decode_utf8(data)) == expected


def test_invalid_bytes_do_not_crash_the_tokenizer() -> None:
    assert token_strings("abc\xffdef") == ["abc", "def"]


# ---------------------------------------------------------------------------
# Normalised text (debug view)
# ---------------------------------------------------------------------------

def test_normalize_text_collapses_separators() -> None:
    assert normalize_text("  مي   شود،  کتاب\u200cها  ") == "می شود کتاب\u200cها"


# ---------------------------------------------------------------------------
# Corpus smoke test
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not (DATA / "corpus.jsonl").exists(), reason="corpus not extracted")
def test_full_corpus_tokenizes() -> None:
    total_chars = 0
    total_tokens = 0
    for line in (DATA / "corpus.jsonl").read_text(encoding="utf-8").splitlines():
        rec = json.loads(line)
        toks = list(tokens_from_text(rec["text"]))
        assert toks, rec["doc"]
        total_chars += len(rec["text"])
        total_tokens += len(toks)
    assert total_chars > 300_000
    assert total_tokens > 40_000
