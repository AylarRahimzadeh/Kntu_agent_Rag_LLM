"""HW-PersianNorm v1 - reference (golden) model for the hardware text front-end.

This module defines the *exact* behaviour that the RTL must reproduce.  It is
deliberately small and table-driven: every rule here maps to a comparator,
a small ROM, or a state-machine branch in SystemVerilog.

Pipeline
--------
    UTF-8 bytes
      -> strict UTF-8 decoder            (1..4 byte FSM)
      -> code-point mapper              (Arabic->Persian, digits, diacritics)
      -> streaming word tokenizer       (separator / delete / token-char)
      -> incremental 64-bit token hash  (FNV-1a over 32-bit code points)

Design decisions (v1)
---------------------
* ZWNJ (U+200C) is a **token character**, not a separator.  This matches
  hazm's ``WordTokenizer(join_verb_parts=False)``, which keeps "می‌شود" as
  one token.  It is hashed like any other code point.
* Hyphen-minus (U+002D) is a token character (hazm keeps "الف-ب" together).
* Diacritics and tatweel are **deleted** and do not break a token.
* Everything that is not a Persian/Arabic letter, Latin letter, ASCII digit,
  ZWNJ or hyphen is a separator.  Pure-punctuation tokens are therefore
  never emitted (unlike hazm, which emits "(" and "،" as tokens).  When
  comparing with hazm, filter its punctuation tokens.
* Arabic-Indic and Persian digits are mapped to ASCII '0'..'9'.
* Invalid UTF-8 emits U+FFFD and advances one byte (best-effort policy).
* The token hash is FNV-1a over the *mapped code points*, not over UTF-8
  bytes.  This avoids a UTF-8 re-encoder in hardware.  It is called PHT-64
  (Persian Hardware Token hash) in the thesis and is not byte-compatible
  with standard FNV-1a.

The module has no third-party dependencies, so it can be used to generate
test vectors on any machine.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FNV64_OFFSET = 0xCBF29CE484222325
FNV64_PRIME = 0x100000001B3
MASK64 = (1 << 64) - 1
REPLACEMENT = 0xFFFD

# Arabic -> Persian / unified forms.  Keep this table short and reviewable;
# every entry is one comparator in RTL.
CP_MAP: dict[int, int] = {
    0x064A: 0x06CC,  # ي ARABIC YEH            -> ی FARSI YEH
    0x0649: 0x06CC,  # ى ALEF MAKSURA          -> ی FARSI YEH
    0x0643: 0x06A9,  # ك ARABIC KAF            -> ک KEHEH
    0x0629: 0x0647,  # ة TEH MARBUTA           -> ه HEH
    0x0623: 0x0627,  # أ ALEF WITH HAMZA ABOVE -> ا ALEF
    0x0625: 0x0627,  # إ ALEF WITH HAMZA BELOW -> ا ALEF
    0x0671: 0x0627,  # ٱ ALEF WASLA            -> ا ALEF
}

# Deleted code points: combining marks and tatweel.  They do not split a word.
DELETE_RANGES: tuple[tuple[int, int], ...] = (
    (0x0610, 0x061A),  # Arabic extended combining marks
    (0x064B, 0x065F),  # fathah .. sukun
    (0x0670, 0x0670),  # superscript alef
    (0x06D6, 0x06ED),  # Quranic marks
    (0x0640, 0x0640),  # tatweel
)

# Token characters: Persian/Arabic letters, Latin letters, ASCII digits, ZWNJ,
# hyphen.  Everything else is a separator.
def is_token_char(cp: int) -> bool:
    if 0x0620 <= cp <= 0x064A and cp != 0x0640:
        return True
    if 0x066E <= cp <= 0x06D3:
        return True
    if 0x06FA <= cp <= 0x06FF:
        return True
    if 0x0750 <= cp <= 0x077F:
        return True
    if 0x08A0 <= cp <= 0x08FF:
        return True
    if 0x0041 <= cp <= 0x005A or 0x0061 <= cp <= 0x007A:
        return True
    if 0x0030 <= cp <= 0x0039:
        return True
    if cp in (0x200C, 0x002D):
        return True
    return False


def is_diacritic(cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in DELETE_RANGES)


def map_code_point(cp: int) -> tuple[str, int | None]:
    """Return (kind, value).

    kind: "emit" -> value is the code point to feed the tokenizer
          "del"  -> drop, do not split the token
          "sep"  -> separator, flush the current token
    """
    if cp == REPLACEMENT:
        return ("sep", None)
    if is_diacritic(cp):
        return ("del", None)
    if cp in CP_MAP:
        return ("emit", CP_MAP[cp])
    if 0x0660 <= cp <= 0x0669:
        return ("emit", cp - 0x0660 + 0x30)
    if 0x06F0 <= cp <= 0x06F9:
        return ("emit", cp - 0x06F0 + 0x30)
    if is_token_char(cp):
        return ("emit", cp)
    return ("sep", None)


# ---------------------------------------------------------------------------
# UTF-8 decoder
# ---------------------------------------------------------------------------

def decode_utf8(data: bytes) -> Iterator[int]:
    """Strict-ish RFC 3629 decoder.

    Invalid sequences yield U+FFFD and advance one byte.  The RTL implements
    the same policy; valid input is the common case and is tested exhaustively.
    """
    i = 0
    n = len(data)
    while i < n:
        b0 = data[i]
        if b0 < 0x80:
            yield b0
            i += 1
        elif 0xC2 <= b0 <= 0xDF:
            if i + 1 < n and 0x80 <= data[i + 1] <= 0xBF:
                yield ((b0 & 0x1F) << 6) | (data[i + 1] & 0x3F)
                i += 2
            else:
                yield REPLACEMENT
                i += 1
        elif 0xE0 <= b0 <= 0xEF:
            if (
                i + 2 < n
                and 0x80 <= data[i + 1] <= 0xBF
                and 0x80 <= data[i + 2] <= 0xBF
            ):
                cp = ((b0 & 0x0F) << 12) | ((data[i + 1] & 0x3F) << 6) | (data[i + 2] & 0x3F)
                if cp < 0x800 or 0xD800 <= cp <= 0xDFFF:
                    yield REPLACEMENT
                    i += 1
                else:
                    yield cp
                    i += 3
            else:
                yield REPLACEMENT
                i += 1
        elif 0xF0 <= b0 <= 0xF4:
            if (
                i + 3 < n
                and 0x80 <= data[i + 1] <= 0xBF
                and 0x80 <= data[i + 2] <= 0xBF
                and 0x80 <= data[i + 3] <= 0xBF
            ):
                cp = (
                    ((b0 & 0x07) << 18)
                    | ((data[i + 1] & 0x3F) << 12)
                    | ((data[i + 2] & 0x3F) << 6)
                    | (data[i + 3] & 0x3F)
                )
                if cp < 0x10000 or cp > 0x10FFFF:
                    yield REPLACEMENT
                    i += 1
                else:
                    yield cp
                    i += 4
            else:
                yield REPLACEMENT
                i += 1
        else:
            yield REPLACEMENT
            i += 1


# ---------------------------------------------------------------------------
# Tokenizer + hasher
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Token:
    text: str          # mapped token text (debug only; not present in HW)
    hash: int          # PHT-64
    length: int        # number of mapped code points, saturating at 65535
    is_number: bool    # all mapped code points are ASCII digits


def fnv1a64_code_points(cps: Iterable[int]) -> int:
    h = FNV64_OFFSET
    for cp in cps:
        h ^= cp
        h = (h * FNV64_PRIME) & MASK64
    return h


def tokens_from_bytes(data: bytes, *, with_text: bool = True) -> Iterator[Token]:
    """Stream tokens from UTF-8 bytes.

    The hardware only needs the hash, length and number flag; ``text`` is
    included by default to make debugging and test-vector generation easy.
    """
    chars: list[int] = []
    length = 0
    is_number = True
    has_alnum = False

    def flush() -> Iterator[Token]:
        nonlocal chars, length, is_number, has_alnum
        # A token must contain at least one letter or digit.  A standalone
        # hyphen or ZWNJ is a separator artefact, not a word.
        if length and has_alnum:
            h = fnv1a64_code_points(chars)
            text = "".join(chr(c) for c in chars) if with_text else ""
            yield Token(text=text, hash=h, length=min(length, 0xFFFF), is_number=is_number)
        chars = []
        length = 0
        is_number = True
        has_alnum = False

    for cp in decode_utf8(data):
        kind, value = map_code_point(cp)
        if kind == "del":
            continue
        if kind == "sep":
            yield from flush()
            continue
        assert value is not None
        chars.append(value)
        length += 1
        if not (0x30 <= value <= 0x39):
            is_number = False
        if value not in (0x200C, 0x002D):
            has_alnum = True
    yield from flush()


def tokens_from_text(text: str) -> Iterator[Token]:
    return tokens_from_bytes(text.encode("utf-8"))


def normalize_text(text: str) -> str:
    """Human-readable normalisation for debugging and hazm comparison.

    Deleted characters disappear, separators collapse to one space, and
    mapped characters are emitted.  This is not the hardware output.
    """
    out: list[str] = []
    pending_space = False
    for cp in decode_utf8(text.encode("utf-8")):
        kind, value = map_code_point(cp)
        if kind == "del":
            continue
        if kind == "sep":
            pending_space = bool(out)
            continue
        assert value is not None
        if pending_space and out and out[-1] != " ":
            out.append(" ")
        pending_space = False
        out.append(chr(value))
    return "".join(out).strip()


def token_strings(text: str) -> list[str]:
    return [t.text for t in tokens_from_text(text)]


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _read_input(args: argparse.Namespace) -> bytes:
    if args.text is not None:
        return args.text.encode("utf-8")
    if args.file is not None:
        return Path(args.file).read_bytes()
    return sys.stdin.buffer.read()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HW-PersianNorm v1 golden model")
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--text", help="UTF-8 text to tokenize")
    src.add_argument("--file", help="UTF-8 file to tokenize")
    parser.add_argument("--corpus", help="JSONL corpus produced by extract_corpus.py")
    parser.add_argument("--json", action="store_true", help="one JSON object per token")
    args = parser.parse_args(argv)

    if args.corpus:
        records = []
        for line in Path(args.corpus).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            toks = list(tokens_from_text(rec["text"]))
            records.append(
                {
                    "doc": rec["doc"],
                    "chars": len(rec["text"]),
                    "tokens": len(toks),
                    "unique_hashes": len({t.hash for t in toks}),
                }
            )
        print(json.dumps(records, ensure_ascii=False, indent=2))
        return 0

    data = _read_input(args)
    for tok in tokens_from_bytes(data):
        if args.json:
            print(json.dumps(
                {"hash": f"0x{tok.hash:016x}", "len": tok.length, "num": tok.is_number},
                ensure_ascii=False,
            ))
        else:
            print(f"0x{tok.hash:016x}\t{tok.length:3d}\t{int(tok.is_number)}\t{tok.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
