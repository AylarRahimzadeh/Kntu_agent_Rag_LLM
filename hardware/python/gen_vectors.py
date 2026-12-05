"""Generate RTL test vectors from the canonical Persian corpus.

The golden model in :mod:`hw_profile` is the single source of truth.  This
script turns every document of ``backend/uploaded_docs/corpus`` into a compact
set of files that a SystemVerilog testbench can read without any Python
dependency at simulation time.

Vector format (``format_version 1``)
------------------------------------
Every vector has a base name such as ``corpus/1_text`` and these files:

``<base>.bytes.hex``
    One UTF-8 input byte per line, two lowercase hex digits (``00``..``ff``),
    in stream order.  A testbench can load it with ``$readmemh`` into a
    ``logic [7:0]`` array.

``<base>.codepoints.hex``
    One decoded code point per line, eight hex digits (``00000633``).  This
    is the reference stream for the standalone UTF-8 decoder testbench,
    including ``0000fffd`` for every invalid or truncated sequence.

``<base>.sizes``
    A single line with three decimal integers: ``<bytes> <codepoints> <tokens>``.
    This is the simulator-friendly alternative to parsing the text metadata
    from SystemVerilog.

``<base>.tokens.hex``
    One expected token per line::

        <hash:16 hex> <length:4 hex> <is_number:0|1>

    ``hash`` is the 64-bit PHT-64 value, ``length`` is the mapped code-point
    count saturated at ``0xffff``, and ``is_number`` is 1 when every mapped
    code point is an ASCII digit.  Tokens are emitted in stream order; the
    last line corresponds to the final flush at end of input.

``<base>.meta``
    Plain ``key value`` lines.  A testbench needs ``bytes`` and ``tokens`` to
    size its loops; the remaining keys are provenance and integrity checks::

        profile HW-PersianNorm-v1
        format_version 1
        kind corpus|edge
        source 1_text.md
        bytes 2136
        codepoints 1148
        tokens 384
        sha256_bytes ...
        sha256_codepoints ...
        sha256_tokens ...

Optional ``<base>.debug.txt`` (``--debug-text``) adds the mapped token text as
a fourth, tab-separated column for human debugging.  It is never read by the
testbench.

Corpus handling
---------------
The provenance front-matter written by ``batch_convert_gemini.py`` is removed
before tokenisation; the RTL must see the document body exactly as the product
layer does.  Six older documents have no front-matter and are used unchanged.

Usage
-----
::

    cd hardware
    .venv\\Scripts\\python.exe python/gen_vectors.py --expect 22
    .venv\\Scripts\\python.exe python/gen_vectors.py --verify

The generated ``data/vectors`` tree is git-ignored and can be recreated from
the corpus at any time.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from hw_profile import Token, decode_utf8, tokens_from_bytes  # noqa: E402

PROFILE = "HW-PersianNorm-v1"
FORMAT_VERSION = 1

CORPUS_DEFAULT = (
    ROOT.parent
    / "KNTU-Agentic-RAG-Chatbot-main"
    / "backend"
    / "uploaded_docs"
    / "corpus"
)
OUT_DEFAULT = ROOT / "data" / "vectors"

FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*\r?\n", re.DOTALL)
FRONTMATTER_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*:[ \t]*", re.MULTILINE)


# ---------------------------------------------------------------------------
# Corpus helpers
# ---------------------------------------------------------------------------

def strip_frontmatter(text: str) -> str:
    """Remove the provenance block written by ``batch_convert_gemini.py``.

    A document that merely starts with a Markdown horizontal rule is left
    untouched: the block is removed only when it looks like provenance.
    """
    match = FRONTMATTER.match(text)
    if not match:
        return text
    header = match.group(1)
    # The corpus has two metadata dialects: Gemini provenance (source_pdf,
    # converter, ...) and the app's regulation metadata (regulation_title,
    # is_current, ...).  Both are YAML-like ``key: value`` blocks.  A document
    # that merely starts with a Markdown horizontal rule has prose here and is
    # left untouched.
    if not FRONTMATTER_KEY.search(header):
        return text
    return text[match.end():]


def read_corpus_body(path: Path) -> str:
    """Read one corpus document and strip its provenance front-matter."""
    return strip_frontmatter(path.read_text(encoding="utf-8"))


def _display_path(path: Path) -> str:
    """Workspace-relative POSIX path when possible, otherwise just the name."""
    try:
        return path.resolve().relative_to(ROOT.parent.resolve()).as_posix()
    except ValueError:
        return path.name


# ---------------------------------------------------------------------------
# Vector writing
# ---------------------------------------------------------------------------

def vector_paths(out_dir: Path, base: str) -> tuple[Path, Path, Path]:
    """Return ``(bytes_path, tokens_path, meta_path)`` for a vector base name."""
    stem = out_dir / base
    parent, name = stem.parent, stem.name
    return (
        parent / f"{name}.bytes.hex",
        parent / f"{name}.tokens.hex",
        parent / f"{name}.meta",
    )


def codepoints_path(out_dir: Path, base: str) -> Path:
    """Return the decoder-vector path for a vector base name."""
    stem = out_dir / base
    return stem.parent / f"{stem.name}.codepoints.hex"


def sizes_path(out_dir: Path, base: str) -> Path:
    """Return the simulator-friendly ``<nbytes> <ncodepoints>`` file."""
    stem = out_dir / base
    return stem.parent / f"{stem.name}.sizes"


def _token_line(tok: Token) -> str:
    return f"{tok.hash:016x} {tok.length:04x} {1 if tok.is_number else 0}"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_vector(
    out_dir: Path,
    base: str,
    data: bytes,
    *,
    kind: str,
    source: str,
    debug_text: bool = False,
) -> dict[str, object]:
    """Write one vector (bytes, code points, tokens, meta) and return its entry."""
    codepoints = list(decode_utf8(data))
    tokens = list(tokens_from_bytes(data))
    bytes_path, tokens_path, meta_path = vector_paths(out_dir, base)
    cps_path = codepoints_path(out_dir, base)
    sizes = sizes_path(out_dir, base)
    bytes_path.parent.mkdir(parents=True, exist_ok=True)

    bytes_text = "".join(f"{byte:02x}\n" for byte in data)
    cps_text = "".join(f"{cp:08x}\n" for cp in codepoints)
    tokens_text = "".join(_token_line(tok) + "\n" for tok in tokens)
    bytes_path.write_text(bytes_text, encoding="ascii", newline="\n")
    cps_path.write_text(cps_text, encoding="ascii", newline="\n")
    tokens_path.write_text(tokens_text, encoding="ascii", newline="\n")
    sizes.write_text(
        f"{len(data)} {len(codepoints)} {len(tokens)}\n",
        encoding="ascii",
        newline="\n",
    )

    sha_bytes = _sha256(bytes_text.encode("ascii"))
    sha_cps = _sha256(cps_text.encode("ascii"))
    sha_tokens = _sha256(tokens_text.encode("ascii"))

    meta_path.write_text(
        f"profile {PROFILE}\n"
        f"format_version {FORMAT_VERSION}\n"
        f"kind {kind}\n"
        f"source {source.replace(' ', '_')}\n"
        f"bytes {len(data)}\n"
        f"codepoints {len(codepoints)}\n"
        f"tokens {len(tokens)}\n"
        f"sha256_bytes {sha_bytes}\n"
        f"sha256_codepoints {sha_cps}\n"
        f"sha256_tokens {sha_tokens}\n",
        encoding="ascii",
        newline="\n",
    )

    if debug_text:
        debug_path = meta_path.with_suffix(".debug.txt")
        debug_path.write_text(
            "".join(
                f"{tok.hash:016x}\t{tok.length}\t{int(tok.is_number)}\t{tok.text}\n"
                for tok in tokens
            ),
            encoding="utf-8",
            newline="\n",
        )

    texts = {tok.text for tok in tokens}
    hashes = {tok.hash for tok in tokens}
    return {
        "base": (out_dir / base).relative_to(out_dir).as_posix(),
        "kind": kind,
        "source": source,
        "bytes": len(data),
        "codepoints": len(codepoints),
        "tokens": len(tokens),
        "unique_tokens": len(texts),
        "hash_collisions": len(texts) - len(hashes),
        "max_token_len": max((tok.length for tok in tokens), default=0),
        "sha256_bytes": sha_bytes,
        "sha256_codepoints": sha_cps,
        "sha256_tokens": sha_tokens,
    }


# ---------------------------------------------------------------------------
# Edge-case vectors
# ---------------------------------------------------------------------------

def random_edge_vectors() -> list[tuple[str, str, bytes]]:
    """Deterministic fuzz vectors for the decoder state machine."""
    rng = random.Random(0xC0FFEE)
    random_bytes = bytes(rng.randrange(256) for _ in range(50_000))

    mixed = bytearray()
    for _ in range(4_000):
        kind = rng.randrange(6)
        if kind == 0:
            mixed += chr(rng.randrange(0x20, 0x7F)).encode("utf-8")
        elif kind == 1:
            mixed += chr(rng.randrange(0x0600, 0x0700)).encode("utf-8")
        elif kind == 2:
            mixed += chr(rng.randrange(0x80, 0x800)).encode("utf-8")
        elif kind == 3:
            mixed += chr(rng.randrange(0x800, 0xD800)).encode("utf-8")
        elif kind == 4:
            mixed += chr(rng.randrange(0x10000, 0x110000)).encode("utf-8")
        else:
            mixed += bytes(
                rng.randrange(0x80, 0x100) for _ in range(rng.randrange(1, 4))
            )

    return [
        ("edge/random_bytes", "50000 deterministic random bytes", random_bytes),
        (
            "edge/random_mixed",
            "4000 deterministic valid/invalid UTF-8 fragments",
            bytes(mixed),
        ),
    ]


def edge_vectors() -> list[tuple[str, str, bytes]]:
    """Small hand-written vectors for rules that a corpus may under-sample."""
    invalid = (
        b"\xff"          # invalid lead byte
        b"abc"
        b"\xc3"          # truncated two-byte sequence
        b"def"
        b"\xe2\x80"      # truncated three-byte sequence
        b"ghi"
        b"\xc0\xaf"      # overlong encoding
        b"\xed\xa0\x80"  # UTF-16 surrogate
        b"\xf4\x90\x80\x80"  # above U+10FFFF
    )
    return [
        ("edge/empty", "empty input", b""),
        (
            "edge/separators",
            "separators and standalone token characters only",
            " \n\t،؛؟!()-—«»\u200c".encode("utf-8"),
        ),
        ("edge/ascii", "ASCII text, digits and punctuation", b"Email: test@example.com 123"),
        (
            "edge/persian",
            "plain Persian sentence with ZWNJ",
            "می\u200cشود ماده ۱۲ کتاب\u200cها".encode("utf-8"),
        ),
        (
            "edge/mapping",
            "Arabic yeh/kaf, hamza forms, teh marbuta, alef maksura",
            "مي كرد أ إ ٱ ة ى".encode("utf-8"),
        ),
        (
            "edge/diacritics",
            "diacritics and tatweel are deleted without splitting",
            "کِتاب کـــتاب".encode("utf-8"),
        ),
        (
            "edge/digits",
            "Persian and Arabic-Indic digits map to ASCII",
            "۱۲۳ ١٢٣ 12".encode("utf-8"),
        ),
        (
            "edge/hyphen_decimal",
            "hyphen inside a word, standalone hyphen, decimal point",
            "الف-ب - ۱۲.۵".encode("utf-8"),
        ),
        (
            "edge/zwnj_reset",
            "standalone ZWNJ/hyphen resets the buffer; ZWNJ makes digits non-numeric",
            "\u200c abc - def ۱۲\u200c۳".encode("utf-8"),
        ),
        ("edge/invalid_utf8", "invalid and truncated UTF-8 sequences", invalid),
        ("edge/eof_lead2", "truncated two-byte sequence at end of input", b"abc\xc3"),
        ("edge/eof_lead3", "truncated three-byte sequence at end of input", b"abc\xe2\x80"),
        ("edge/eof_lead4", "truncated four-byte sequence at end of input", b"abc\xf0\x9f\x98"),
        ("edge/emoji", "four-byte UTF-8 code points", "😀🚀".encode("utf-8")),
        (
            "edge/saturation",
            "single 70000-character token saturates length at 0xffff",
            b"a" * 70_000,
        ),
    ] + random_edge_vectors()


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def parse_meta(path: Path) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in path.read_text(encoding="ascii").splitlines():
        if not line.strip():
            continue
        key, _, value = line.partition(" ")
        meta[key] = value
    return meta


def parse_hex_bytes(path: Path) -> bytes:
    data = bytearray()
    for number, line in enumerate(path.read_text(encoding="ascii").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if len(line) != 2:
            raise ValueError(f"{path}:{number}: expected two hex digits, got {line!r}")
        data.append(int(line, 16))
    return bytes(data)


def verify(out_dir: Path) -> int:
    """Recompute every vector from the golden model and compare the files."""
    manifest_path = out_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"missing manifest: {manifest_path}", file=sys.stderr)
        return 2

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("profile") != PROFILE:
        print(
            f"profile mismatch: manifest={manifest.get('profile')!r} expected={PROFILE!r}",
            file=sys.stderr,
        )
        return 2
    if manifest.get("format_version") != FORMAT_VERSION:
        print(
            f"format mismatch: manifest={manifest.get('format_version')!r} "
            f"expected={FORMAT_VERSION!r}",
            file=sys.stderr,
        )
        return 2

    failures = 0
    for entry in manifest["vectors"]:
        base = str(entry["base"])
        bytes_path, tokens_path, meta_path = vector_paths(out_dir, base)
        cps_path = codepoints_path(out_dir, base)
        sizes = sizes_path(out_dir, base)
        problems: list[str] = []

        for path in (bytes_path, cps_path, tokens_path, meta_path, sizes):
            if not path.exists():
                problems.append(f"missing file {path.name}")

        if not problems:
            meta = parse_meta(meta_path)
            raw_bytes = bytes_path.read_text(encoding="ascii")
            raw_cps = cps_path.read_text(encoding="ascii")
            raw_tokens = tokens_path.read_text(encoding="ascii")
            data = parse_hex_bytes(bytes_path)

            size_parts = sizes.read_text(encoding="ascii").split()
            if len(size_parts) != 3:
                problems.append("sizes file must contain three integers")
            elif (
                (int(size_parts[0]) != len(data))
                or (int(size_parts[1]) != int(entry["codepoints"]))
                or (int(size_parts[2]) != int(entry["tokens"]))
            ):
                problems.append("sizes file disagrees with bytes/code points/tokens")

            if _sha256(raw_bytes.encode("ascii")) != entry["sha256_bytes"]:
                problems.append("bytes file hash differs from manifest")
            if _sha256(raw_cps.encode("ascii")) != entry["sha256_codepoints"]:
                problems.append("codepoints file hash differs from manifest")
            if _sha256(raw_tokens.encode("ascii")) != entry["sha256_tokens"]:
                problems.append("tokens file hash differs from manifest")
            if int(meta.get("bytes", "-1")) != len(data):
                problems.append("meta bytes count differs from byte file")
            if meta.get("profile") != PROFILE:
                problems.append("meta profile differs")
            if meta.get("format_version") != str(FORMAT_VERSION):
                problems.append("meta format version differs")

            recomputed_cps = [f"{cp:08x}" for cp in decode_utf8(data)]
            recorded_cps = [line.strip() for line in raw_cps.splitlines() if line.strip()]
            if int(meta.get("codepoints", "-1")) != len(recomputed_cps):
                problems.append("meta code-point count differs from golden model")
            if len(recorded_cps) != len(recomputed_cps):
                problems.append(
                    f"code-point count differs: file={len(recorded_cps)} "
                    f"golden={len(recomputed_cps)}"
                )
            else:
                for index, (recorded_cp, golden_cp) in enumerate(
                    zip(recorded_cps, recomputed_cps), 1
                ):
                    if recorded_cp.lower() != golden_cp:
                        problems.append(
                            f"code point {index} differs: file={recorded_cp} golden={golden_cp}"
                        )
                        break

            recomputed = [_token_line(tok) for tok in tokens_from_bytes(data)]
            recorded = [line.strip() for line in raw_tokens.splitlines() if line.strip()]
            if int(meta.get("tokens", "-1")) != len(recomputed):
                problems.append("meta token count differs from golden model")
            if len(recorded) != len(recomputed):
                problems.append(
                    f"token count differs: file={len(recorded)} golden={len(recomputed)}"
                )
            else:
                for index, (recorded_line, golden_line) in enumerate(
                    zip(recorded, recomputed), 1
                ):
                    if recorded_line.lower() != golden_line:
                        problems.append(
                            f"token {index} differs: file={recorded_line} golden={golden_line}"
                        )
                        break

        if problems:
            failures += 1
            print(f"FAIL {base}")
            for problem in problems:
                print(f"     {problem}")
        else:
            print(
                f"OK   {base}  bytes={entry['bytes']} "
                f"codepoints={entry['codepoints']} tokens={entry['tokens']}"
            )

    print()
    if failures:
        print(f"verification failed for {failures} vector(s)", file=sys.stderr)
        return 1
    print(f"verified {len(manifest['vectors'])} vector(s)")
    return 0


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------

def _load_existing(out_dir: Path) -> dict[str, dict[str, object]]:
    manifest_path = out_dir / "manifest.json"
    if not manifest_path.exists():
        return {}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    return {str(entry["base"]): entry for entry in manifest.get("vectors", [])}


def generate(
    corpus_dir: Path,
    out_dir: Path,
    *,
    only: Sequence[str] | None = None,
    include_edge: bool = True,
    debug_text: bool = False,
    expect: int = 0,
) -> int:
    if not corpus_dir.is_dir():
        print(f"corpus directory not found: {corpus_dir}", file=sys.stderr)
        return 2

    docs = sorted(corpus_dir.glob("*.md"))
    if only:
        wanted = set(only)
        docs = [path for path in docs if path.stem in wanted]
        missing = wanted - {path.stem for path in docs}
        if missing:
            print(f"documents not found: {', '.join(sorted(missing))}", file=sys.stderr)
            return 2
    elif expect and len(docs) != expect:
        print(
            f"expected {expect} documents, found {len(docs)} in {corpus_dir}",
            file=sys.stderr,
        )
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    entries: dict[str, dict[str, object]] = {} if not only else _load_existing(out_dir)

    for path in docs:
        body = read_corpus_body(path)
        entry = write_vector(
            out_dir,
            f"corpus/{path.stem}",
            body.encode("utf-8"),
            kind="corpus",
            source=path.name,
            debug_text=debug_text,
        )
        entries[str(entry["base"])] = entry
        print(
            f"corpus/{path.stem:<16} bytes={entry['bytes']:>7} "
            f"cps={entry['codepoints']:>7} tokens={entry['tokens']:>6} "
            f"maxlen={entry['max_token_len']:>5}"
        )

    if include_edge:
        for base, description, data in edge_vectors():
            entry = write_vector(
                out_dir,
                base,
                data,
                kind="edge",
                source=description,
                debug_text=debug_text,
            )
            entries[str(entry["base"])] = entry
            print(
                f"{base:<22} bytes={entry['bytes']:>7} "
                f"cps={entry['codepoints']:>7} tokens={entry['tokens']:>6} "
                f"maxlen={entry['max_token_len']:>5}"
            )

    vectors = sorted(entries.values(), key=lambda entry: str(entry["base"]))
    corpus_entries = [entry for entry in vectors if entry["kind"] == "corpus"]
    edge_entries = [entry for entry in vectors if entry["kind"] == "edge"]

    manifest = {
        "profile": PROFILE,
        "format_version": FORMAT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "corpus_dir": _display_path(corpus_dir),
        "vectors": vectors,
        "totals": {
            "vectors": len(vectors),
            "corpus_documents": len(corpus_entries),
            "corpus_bytes": sum(int(entry["bytes"]) for entry in corpus_entries),
            "corpus_codepoints": sum(int(entry["codepoints"]) for entry in corpus_entries),
            "corpus_tokens": sum(int(entry["tokens"]) for entry in corpus_entries),
            "edge_vectors": len(edge_entries),
            "edge_bytes": sum(int(entry["bytes"]) for entry in edge_entries),
            "edge_codepoints": sum(int(entry["codepoints"]) for entry in edge_entries),
            "edge_tokens": sum(int(entry["tokens"]) for entry in edge_entries),
            "hash_collisions": sum(int(entry["hash_collisions"]) for entry in vectors),
        },
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    totals = manifest["totals"]
    print()
    print(
        f"wrote {totals['vectors']} vectors: "
        f"{totals['corpus_documents']} corpus documents "
        f"({totals['corpus_bytes']} bytes, {totals['corpus_codepoints']} code points, "
        f"{totals['corpus_tokens']} tokens) + "
        f"{totals['edge_vectors']} edge vectors "
        f"({totals['edge_bytes']} bytes, {totals['edge_codepoints']} code points, "
        f"{totals['edge_tokens']} tokens)"
    )
    print(f"manifest: {manifest_path}")
    if totals["hash_collisions"]:
        print(
            f"WARNING: {totals['hash_collisions']} hash collision(s) detected",
            file=sys.stderr,
        )
        return 1
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--corpus",
        type=Path,
        default=CORPUS_DEFAULT,
        help=f"directory with canonical Markdown (default: {CORPUS_DEFAULT})",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=OUT_DEFAULT,
        help=f"output directory (default: {OUT_DEFAULT})",
    )
    parser.add_argument(
        "--only",
        nargs="+",
        metavar="STEM",
        help="regenerate only these corpus stems and merge into the manifest",
    )
    parser.add_argument(
        "--no-edge",
        action="store_true",
        help="do not generate the hand-written edge-case vectors",
    )
    parser.add_argument(
        "--expect",
        type=int,
        default=0,
        metavar="N",
        help="fail unless the corpus contains exactly N documents",
    )
    parser.add_argument(
        "--debug-text",
        action="store_true",
        help="also write <base>.debug.txt with mapped token text",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="recompute existing vectors instead of generating new ones",
    )
    args = parser.parse_args(argv)

    if args.verify:
        return verify(args.out)

    return generate(
        args.corpus,
        args.out,
        only=args.only,
        include_edge=not args.no_edge,
        debug_text=args.debug_text,
        expect=args.expect,
    )


if __name__ == "__main__":
    raise SystemExit(main())
