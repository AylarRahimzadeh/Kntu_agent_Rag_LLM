"""Patch a Kaggle engine notebook for the A5 deploy.

Usage:
    python deploy/a5_engine_20261210/patch_kaggle_notebook.py <src.ipynb> <dst.ipynb>

Adds three things to the stock ``run-backend-v2.ipynb``:

1. an overlay cell right after the git-clone cell that applies the A5 engine
   (zip or extracted Kaggle dataset) unconditionally — the stock notebook only
   overlays when ``serving/phase3_indexer.py`` is missing, which it never is;
2. a corpus-hash / build guard plus ``FRESH_INDEX = True`` in the settings cell,
   so the one-time rebuild cannot silently use an old corpus;
3. the same metadata acceptance checks as ``testing/a5_smoke.py`` in the
   tunnel cell.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OVERLAY_FILE = HERE / "kaggle_patch_cell.py"


def to_source(text: str):
    return text.splitlines(keepends=True)


def find_cell(nb: dict, needle: str) -> int:
    for i, cell in enumerate(nb["cells"]):
        if cell.get("cell_type") == "code" and needle in "".join(cell.get("source", [])):
            return i
    raise SystemExit(f"cell containing {needle!r} not found — wrong notebook?")


def patch(nb: dict) -> dict:
    # 1) Overlay cell right after the clone cell.
    if nb["cells"][1].get("cell_type") != "code":
        raise SystemExit("cell 1 is not the clone cell — wrong notebook?")
    nb["cells"].insert(2, {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": to_source(OVERLAY_FILE.read_text(encoding="utf-8")),
    })

    # 2) Settings cell: one-time FRESH_INDEX + corpus/build guard.
    idx = find_cell(nb, "FRESH_INDEX = False")
    text = "".join(nb["cells"][idx]["source"])
    text = text.replace(
        "FRESH_INDEX = False  # True → delete the cached Chroma/BM25 index (restart the kernel first)",
        "FRESH_INDEX = True  # A5: one-time rebuild from chunks.jsonl; set back to False after the smoke passes",
    )
    old_guard = 'if use_phase3 and not (PROJECT_DIR / "serving/phase3_indexer.py").exists():'
    new_guard = '''# A5 guard: silently rebuilding from an old corpus would revert the dates.
EXPECTED_CORPUS_HASH = "e648ffdc744a"  # dataset-audit/knowledge/chunks.jsonl
if use_phase3 and CORPUS_HASH != EXPECTED_CORPUS_HASH:
    raise RuntimeError(
        f"corpus hash is {CORPUS_HASH!r} for {CHUNKS_PATH}, expected "
        f"{EXPECTED_CORPUS_HASH!r} (dataset-audit/knowledge/chunks.jsonl). "
        "Update that Kaggle dataset with the new chunks.jsonl, or upload it to "
        "/kaggle/working/ and set CHUNKS_FILE='/kaggle/working/chunks.jsonl'."
    )
if EXPECTED_CORPUS_HASH == "":
    print("WARNING: corpus hash guard disabled.")
if use_phase3:
    _p3_src = PROJECT_DIR / "serving/phase3_indexer.py"
    if _p3_src.is_file() and "amendment_date" not in _p3_src.read_text(encoding="utf-8", errors="ignore"):
        raise RuntimeError(
            "serving/phase3_indexer.py is the OLD build (no amendment_date). "
            "Run the A5 overlay cell after the clone cell."
        )

''' + old_guard
    if old_guard not in text:
        raise SystemExit("existing missing-file guard not found")
    nb["cells"][idx]["source"] = to_source(text.replace(old_guard, new_guard, 1))

    # 3) Tunnel cell: acceptance checks identical to testing/a5_smoke.py.
    idx = find_cell(nb, '"/chunks/status?build_id=phase3-v1"')
    text = "".join(nb["cells"][idx]["source"])
    old_status = '''try:
    status = _get("/chunks/status?build_id=phase3-v1")
    print("chunks/status:", json.dumps(status, ensure_ascii=False, indent=2))
except Exception as exc:
    print("chunks/status unavailable (older engine build?):", exc)'''
    new_status = '''try:
    status = _get("/chunks/status?build_id=phase3-v1")
    print("chunks/status:", json.dumps(status, ensure_ascii=False, indent=2))
    if int(status.get("phase3_count") or 0) == 0:
        raise RuntimeError(
            "phase3_count=0: the running index has no build_id metadata. "
            "Set FRESH_INDEX=True, restart the kernel, and re-run from the top."
        )
except Exception as exc:
    raise RuntimeError(f"chunks/status failed: {exc}") from exc'''
    if old_status not in text:
        raise SystemExit("existing /chunks/status block not found")
    text = text.replace(old_status, new_status, 1)

    old_ok = '''    print("\\nOK: the remote engine is serving real sources.")'''
    new_ok = '''    # A5 metadata acceptance — same cases as testing/a5_smoke.py.
    CASES = (
        {
            "doc_id": "all-regulation-001",
            "question": "شرایط فارغ‌التحصیلی در شیوه‌نامه اجرایی آموزش چیست؟",
            "fields": {
                "approval_date": "1402/07/01",
                "status": "current",
                "calendar": "jalali",
            },
        },
        {
            "doc_id": "doctorate-regulation_amendment-001",
            "question": "الحاقیه دستورالعمل دکتری پژوهش محور چه تاریخ تصویب و اجرایی دارد؟",
            "fields": {
                "amendment_date": "1394/02/01",
                "effective_date": "1394/02/01",
            },
        },
    )
    failures = []
    for case in CASES:
        resp = requests.post(
            f"{BASE}/search",
            json={"question": case["question"], "top_k": 12, "agent_mode": "rag"},
            headers=HEADERS,
            timeout=180,
        )
        resp.raise_for_status()
        sources = resp.json().get("sources") or []
        match = next((s for s in sources if s.get("doc_id") == case["doc_id"]), None)
        if match is None:
            failures.append(f"{case['doc_id']}: not retrieved in top {len(sources)}")
            continue
        for field, expected in case["fields"].items():
            value = match.get(field)
            print(f"  {case['doc_id']}.{field} = {value!r}")
            if str(value) != str(expected):
                failures.append(f"{case['doc_id']}.{field} = {value!r}, expected {expected!r}")
    if failures:
        raise RuntimeError("A5 metadata check failed:\\n  " + "\\n  ".join(failures))
    print("\\nOK: the remote engine serves the A5 metadata (calendar + corrected dates).")'''
    if old_ok not in text:
        raise SystemExit("existing search OK block not found")
    nb["cells"][idx]["source"] = to_source(text.replace(old_ok, new_ok, 1))

    # 4) Warn about the legacy base64 overlay cell.
    for cell in nb["cells"]:
        text = "".join(cell.get("source", []))
        if "OVERLAY_B64" in text and "Phase-3 engine overlay fallback" in text:
            cell["source"] = to_source(text.replace(
                "# It is skipped when the cloned repo already contains the Phase-3 files.",
                "# It is skipped when the cloned repo already contains the Phase-3 files.\n"
                "# NOTE (A5): this embedded blob is the OLD 2026-12-03 build. It never runs\n"
                "# after a clone (serving/phase3_indexer.py exists), so it cannot upgrade\n"
                "# the metadata mapping — the A5 overlay cell above does that.",
                1,
            ))
    return nb


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    src, dst = Path(argv[1]), Path(argv[2])
    nb = json.loads(src.read_text(encoding="utf-8"))
    nb = patch(nb)
    # Fail fast on a broken patch instead of shipping an unrunnable notebook.
    for i, cell in enumerate(nb["cells"]):
        if cell.get("cell_type") != "code":
            continue
        source = "".join(cell.get("source", []))
        if "OVERLAY_B64" in source:
            continue
        compile(source, f"cell{i}", "exec")
    dst.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {dst} | cells: {len(nb['cells'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
