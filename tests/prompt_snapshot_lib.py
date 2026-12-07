# -*- coding: utf-8 -*-
"""Render and compare the PE-T00 prompt snapshots.

Three independent paths build a prompt for the same representative cases:

* ``stable``    — ``services.generation_service.build_prompt`` (live citation path)
* ``policy``    — ``agentic_v2.policy_prompt.build_policy_messages`` (live v2 path)
* ``benchmark`` — ``modules.generation.rag_prompt.CitationPromptBuilder``

The baseline files live under ``tests/fixtures/prompts/``.  This module is the
single renderer used by both the writer script and the tests, so a refactor can
be checked byte-for-byte (no retyped expected text).

Run from the repository root:

    python tests/snapshot_prompts.py --write   # create/update the baseline
    python tests/snapshot_prompts.py --check   # verify current code == baseline
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
ENGINE_DIR = ROOT / "Agentic-RAG-Edu-main"
FIXTURES_DIR = ROOT / "tests" / "fixtures" / "prompts"
CASES_PATH = FIXTURES_DIR / "cases.json"
MANIFEST_PATH = FIXTURES_DIR / "manifest.json"

ALL_PATHS: Tuple[str, ...] = ("stable", "policy", "benchmark")


def _add_sys_path(path: Path) -> None:
    value = str(path)
    if value not in sys.path:
        # Append (not insert) so the backend's top-level modules keep priority
        # when both trees are imported in the same test process.
        sys.path.append(value)


def load_cases() -> Dict[str, Any]:
    with CASES_PATH.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data.get("cases"), list) or not data["cases"]:
        raise ValueError("cases.json must contain a non-empty 'cases' list")
    return data


def _sources_for(case: Mapping[str, Any], data: Mapping[str, Any]) -> List[Dict[str, Any]]:
    sources = data.get("sources") or {}
    return [dict(sources[source_id]) for source_id in case.get("sources", [])]


def _facts_dict(case: Mapping[str, Any]) -> Optional[Dict[str, str]]:
    facts = case.get("facts")
    if not facts:
        return None
    return {str(key): str(value) for key, value in facts.items()}


def _facts_list(case: Mapping[str, Any]) -> Optional[List[Dict[str, str]]]:
    facts = _facts_dict(case)
    if not facts:
        return None
    return [
        {"key": key, "value": value, "source": "declared"}
        for key, value in facts.items()
    ]


def _load_backend():
    _add_sys_path(BACKEND_DIR)
    from services import generation_service  # noqa: WPS433 (deliberate lazy import)
    from agentic_v2 import policy_prompt  # noqa: WPS433

    return generation_service, policy_prompt


def _load_benchmark():
    _add_sys_path(ENGINE_DIR)
    from core.models.document import Chunk  # noqa: WPS433
    from modules.generation.rag_prompt import CitationPromptBuilder  # noqa: WPS433

    return Chunk, CitationPromptBuilder


def benchmark_available() -> bool:
    try:
        _load_benchmark()
    except Exception:  # noqa: BLE001 — the backend suite may not install numpy
        return False
    return True


def render_case(
    case: Mapping[str, Any],
    data: Mapping[str, Any],
    paths: Sequence[str] = ALL_PATHS,
) -> Dict[str, Dict[str, Any]]:
    """Render one case through the requested paths (no I/O)."""
    rendered: Dict[str, Dict[str, Any]] = {}
    sources = _sources_for(case, data)
    question = str(case["question"])

    if "stable" in paths:
        generation_service, _ = _load_backend()
        prompt, kept = generation_service.build_prompt(
            question,
            sources,
            student_facts=_facts_dict(case),
        )
        rendered["stable"] = {"text": prompt, "kept": kept}

    if "policy" in paths:
        _, policy_prompt = _load_backend()
        messages, kept = policy_prompt.build_policy_messages(
            question,
            sources,
            history=list(case.get("history") or []),
            summary=str(case.get("summary") or ""),
            student_facts=_facts_list(case),
        )
        rendered["policy"] = {
            "system": messages[0]["content"],
            "user": messages[1]["content"],
            "kept": kept,
        }

    if "benchmark" in paths:
        Chunk, CitationPromptBuilder = _load_benchmark()
        chunks = [
            Chunk(
                chunk_id="{}-{}".format(case["id"], index),
                doc_id=str(source.get("doc_name") or "source-{}".format(index)),
                text=str(source.get("excerpt") or ""),
                hierarchy_path=str(source.get("node_path") or ""),
                level=0,
                metadata=dict(source),
            )
            for index, source in enumerate(sources, start=1)
        ]
        builder = CitationPromptBuilder()
        prompt, kept_chunks = builder.build(question, chunks)
        rendered["benchmark"] = {"text": prompt, "kept": len(kept_chunks)}

    return rendered


def snapshot_files(paths: Sequence[str] = ALL_PATHS) -> Tuple[Dict[str, str], Dict[str, Any]]:
    """Return ``({relative_path: text}, manifest)`` for the current code."""
    data = load_cases()
    paths = tuple(paths)
    files: Dict[str, str] = {}
    case_meta: Dict[str, Any] = {}
    for case in data["cases"]:
        rendered = render_case(case, data, paths)
        case_id = str(case["id"])
        kept: Dict[str, int] = {}
        for path, payload in rendered.items():
            if path == "stable":
                files["stable/{}.txt".format(case_id)] = payload["text"]
                kept[path] = int(payload["kept"])
            elif path == "policy":
                files["policy/{}.system.txt".format(case_id)] = payload["system"]
                files["policy/{}.user.txt".format(case_id)] = payload["user"]
                kept[path] = int(payload["kept"])
            elif path == "benchmark":
                files["benchmark/{}.txt".format(case_id)] = payload["text"]
                kept[path] = int(payload["kept"])
        case_meta[case_id] = {
            "kind": case.get("kind"),
            "question": case["question"],
            "kept": kept,
        }

    manifest = {
        "description": data.get("description", ""),
        "case_count": len(data["cases"]),
        "paths": list(paths),
        "cases": case_meta,
        "files": {
            relative: {
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "chars": len(text),
            }
            for relative, text in sorted(files.items())
        },
    }
    return files, manifest


def _write_text_exact(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _read_text_exact(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _manifest_text(manifest: Mapping[str, Any]) -> str:
    return json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_snapshots(paths: Sequence[str] = ALL_PATHS) -> None:
    files, manifest = snapshot_files(paths)
    # Remove stale generated files in the selected paths so a renamed case
    # cannot silently keep its old snapshot.
    for path in paths:
        directory = FIXTURES_DIR / path
        if directory.exists():
            for stale in directory.glob("*.txt"):
                stale.unlink()
    for relative, text in files.items():
        _write_text_exact(FIXTURES_DIR / relative, text)
    _write_text_exact(MANIFEST_PATH, _manifest_text(manifest))


def _actual_files(paths: Iterable[str]) -> List[str]:
    found: List[str] = []
    for path in paths:
        directory = FIXTURES_DIR / path
        if not directory.exists():
            continue
        for item in sorted(directory.rglob("*.txt")):
            found.append(item.relative_to(FIXTURES_DIR).as_posix())
    return found


def _first_difference(expected: str, actual: str) -> int:
    for index, (left, right) in enumerate(zip(expected, actual)):
        if left != right:
            return index
    return min(len(expected), len(actual))


def check_snapshots(paths: Sequence[str] = ALL_PATHS) -> List[str]:
    """Return a list of differences; an empty list means the baseline matches."""
    files, manifest = snapshot_files(paths)
    expected_manifest = _manifest_text(manifest)
    problems: List[str] = []

    actual_names = set(_actual_files(paths))
    expected_names = set(files)
    for missing in sorted(expected_names - actual_names):
        problems.append("missing snapshot: {} (run --write)".format(missing))
    for extra in sorted(actual_names - expected_names):
        problems.append("stale snapshot: {} (run --write)".format(extra))

    for relative, expected in sorted(files.items()):
        target = FIXTURES_DIR / relative
        if not target.exists():
            continue
        actual = _read_text_exact(target)
        if actual != expected:
            position = _first_difference(expected, actual)
            problems.append(
                "content mismatch: {} (first difference at char {})".format(
                    relative, position
                )
            )

    # The manifest describes the complete three-path baseline.  A subset check
    # (e.g. live-only when numpy is unavailable) verifies its files but must not
    # demand a subset manifest.
    if tuple(paths) == ALL_PATHS:
        if not MANIFEST_PATH.exists():
            problems.append("missing manifest: tests/fixtures/prompts/manifest.json")
        else:
            actual_manifest = _read_text_exact(MANIFEST_PATH)
            if actual_manifest != expected_manifest:
                problems.append(
                    "manifest mismatch: tests/fixtures/prompts/manifest.json (run --write)"
                )
    return problems


# ---------------------------------------------------------------------------
# PE-T14/T33 — dedicated byte-level snapshots for policy-structured-v1
# ---------------------------------------------------------------------------
STRUCTURED_CASES_PATH = FIXTURES_DIR / "structured_cases.json"
STRUCTURED_DIR = FIXTURES_DIR / "structured"
STRUCTURED_MANIFEST_PATH = FIXTURES_DIR / "structured_manifest.json"


def load_structured_cases() -> Dict[str, Any]:
    with STRUCTURED_CASES_PATH.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data.get("cases"), list) or not data["cases"]:
        raise ValueError("structured_cases.json must contain a non-empty 'cases' list")
    return data


def render_structured_case(
    case: Mapping[str, Any], data: Mapping[str, Any]
) -> Dict[str, Any]:
    _, policy_prompt = _load_backend()
    source_map = data.get("sources") or {}
    sources = [dict(source_map[sid]) for sid in case.get("sources", [])]
    facts = case.get("facts") or {}
    facts_list = [
        {"key": str(key), "value": str(value), "source": "declared"}
        for key, value in facts.items()
    ] or None
    messages, kept = policy_prompt.build_structured_policy_messages(
        str(case["question"]),
        sources,
        history=list(case.get("history") or []),
        summary=str(case.get("summary") or ""),
        student_facts=facts_list,
    )
    return {
        "system": messages[0]["content"],
        "user": messages[1]["content"],
        "kept": kept,
    }


def structured_snapshot_files() -> Tuple[Dict[str, str], Dict[str, Any]]:
    data = load_structured_cases()
    _, policy_prompt = _load_backend()
    files: Dict[str, str] = {}
    case_meta: Dict[str, Any] = {}
    for case in data["cases"]:
        case_id = str(case["id"])
        rendered = render_structured_case(case, data)
        files["structured/{}.system.txt".format(case_id)] = rendered["system"]
        files["structured/{}.user.txt".format(case_id)] = rendered["user"]
        case_meta[case_id] = {
            "kind": case.get("kind"),
            "question": case["question"],
            "kept": int(rendered["kept"]),
        }
    manifest = {
        "description": data.get("description", ""),
        "case_count": len(data["cases"]),
        "prompt_id": policy_prompt.STRUCTURED_PROMPT_ID,
        "prompt_version": policy_prompt.STRUCTURED_PROMPT_VERSION,
        "cases": case_meta,
        "files": {
            relative: {
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "chars": len(text),
            }
            for relative, text in sorted(files.items())
        },
    }
    return files, manifest


def write_structured_snapshots() -> None:
    files, manifest = structured_snapshot_files()
    STRUCTURED_DIR.mkdir(parents=True, exist_ok=True)
    for stale in STRUCTURED_DIR.glob("*.txt"):
        stale.unlink()
    for relative, text in files.items():
        _write_text_exact(FIXTURES_DIR / relative, text)
    _write_text_exact(STRUCTURED_MANIFEST_PATH, _manifest_text(manifest))


def check_structured_snapshots() -> List[str]:
    files, manifest = structured_snapshot_files()
    expected_manifest = _manifest_text(manifest)
    problems: List[str] = []
    actual_names = set()
    if STRUCTURED_DIR.exists():
        actual_names = {
            "structured/" + item.name
            for item in sorted(STRUCTURED_DIR.glob("*.txt"))
        }
    expected_names = set(files)
    for missing in sorted(expected_names - actual_names):
        problems.append("missing structured snapshot: {} (run --write)".format(missing))
    for extra in sorted(actual_names - expected_names):
        problems.append("stale structured snapshot: {} (run --write)".format(extra))
    for relative, expected in sorted(files.items()):
        target = FIXTURES_DIR / relative
        if not target.exists():
            continue
        actual = _read_text_exact(target)
        if actual != expected:
            position = _first_difference(expected, actual)
            problems.append(
                "structured content mismatch: {} (first difference at char {})".format(
                    relative, position
                )
            )
    if not STRUCTURED_MANIFEST_PATH.exists():
        problems.append("missing structured manifest (run --write)")
    elif _read_text_exact(STRUCTURED_MANIFEST_PATH) != expected_manifest:
        problems.append("structured manifest mismatch (run --write)")
    return problems
