# -*- coding: utf-8 -*-
"""Phase 0.4: convert committed legacy result files to Appendix A per-question JSONL.

Sources (all committed, no GPU needed):
  engine  evaluation/results/<label>.json            (BenchmarkRunner output)
  webapp  backend/agentic_v2/noregression_report.json
          backend/agentic_v2/multiturn_report.json
          backend/agentic_v2/report.json              (70 behavioral scenarios)

Targets (Appendix A schema):
  experiments/<phase>/<run_id>/per_question.jsonl + manifest.json

Each output line carries: run_id, system_id, qid, split, retrieved (ranked
chunk/node ids with scores where available), metrics, latency_ms, generation
(answer/citations/judge where available), mock=false, errors=[].

The engine runner stored ranked CHUNKS (lists of node ids per rank slot);
metrics here are node-level, so ``retrieved`` lists rank slots with their
covered node ids. Backend reports store per-question recall@k (not ranks),
so ``metrics`` carries recall@k/hit/mrr and ``retrieved`` is empty —
comparisons still work because stats only needs the metric values.

Usage (from engine repo root):
  python -m evaluation.stats.migrate --all
  python -m evaluation.stats.migrate --engine-only
  python -m evaluation.stats.migrate --webapp-only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ENGINE_ROOT = Path(__file__).resolve().parents[2]


def _locate_webapp(engine_root: Path) -> Path:
    """Find the webapp repo beside the engine repo.

    Current layout: <match>/Agentic-RAG-Edu-main/ (engine) beside
    <match>/KNTU-Agentic-RAG-Chatbot-main/ (webapp).
    Legacy (pre-flatten) layout had an extra ``<repo>/<repo>/`` level; kept as
    a fallback so the script still works on old copies.
    """
    candidates = [
        engine_root.parent / "KNTU-Agentic-RAG-Chatbot-main",
        engine_root.parent.parent / "KNTU-Agentic-RAG-Chatbot-main" /
        "KNTU-Agentic-RAG-Chatbot-main",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


WEBAPP_ROOT = _locate_webapp(ENGINE_ROOT)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _manifest(run_id: str, sources: List[Path], extra: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "run_id": run_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "migration": "evaluation/stats/migrate.py (Phase 0.4, no re-run)",
        "source_files": [
            {"path": str(p), "sha256": _sha256(p) if p.exists() else None}
            for p in sources
        ],
        **extra,
    }


def _write(run_dir: Path, run_id: str, rows: List[Dict[str, Any]],
           manifest: Dict[str, Any]) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    out = run_dir / "per_question.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(run_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return out


# ---------------------------------------------------------------------------
# Engine: BenchmarkRunner JSON -> JSONL
# ---------------------------------------------------------------------------

def migrate_engine(results_dir: Path, out_root: Path) -> List[Path]:
    written = []
    for src in sorted(results_dir.glob("*.json")):
        if src.name.startswith("manifest"):
            continue
        d = json.loads(src.read_text(encoding="utf-8"))
        variant = d.get("variant", {})
        run_id = variant.get("label", src.stem)
        system_id = "+".join(str(variant.get(k, "?")) for k in
                             ("chunker", "embedder", "retriever", "reranker"))
        ks = variant.get("ks", [1, 3, 5, 10])
        rows = []
        for q in d.get("per_query", []):
            gold = q.get("gold_node_ids", [])
            slots = q.get("retrieved_node_ids", [])
            retrieved = [
                {"rank": i + 1, "covered_node_ids": list(slot), "score": None}
                for i, slot in enumerate(slots)
            ]
            metrics = _node_metrics_from_slots(slots, gold, ks,
                                               q.get("first_hit_rank"))
            rows.append({
                "run_id": run_id,
                "system_id": system_id,
                "qid": q.get("id"),
                "split": "dev",
                "retrieved": retrieved,
                "metrics": metrics,
                "latency_ms": {},
                "generation": {},
                "mock": False,
                "errors": [],
            })
        manifest = _manifest(run_id, [src], {
            "system_id": system_id,
            "split": "dev",
            "generated_at_original": d.get("generated_at"),
            "dataset_original": d.get("dataset"),
            "n_records": d.get("n_records"),
            "n_scored": d.get("n_scored"),
        })
        written.append(_write(out_root / run_id, run_id, rows, manifest))
    return written


def _node_metrics_from_slots(slots: List[List[str]], gold: List[str],
                             ks: List[int],
                             first_hit: Any) -> Dict[str, float]:
    """Recompute node-level recall@k / hit@k / ndcg@k / mrr from rank slots."""
    import math
    gold_set = set(gold)
    out: Dict[str, float] = {}
    if not gold_set:
        return out
    for k in ks:
        covered: set = set()
        for slot in slots[:k]:
            covered |= set(slot)
        hits = covered & gold_set
        out[f"recall@{k}"] = len(hits) / len(gold_set)
        out[f"hit@{k}"] = 1.0 if hits else 0.0
        # ndcg@k: rank slots are chunk groups; gain 1 if slot covers any
        # not-yet-seen gold node, discounted by log2(rank+1).
        seen: set = set()
        dcg = 0.0
        for i, slot in enumerate(slots[:k]):
            new = (set(slot) & gold_set) - seen
            if new:
                dcg += 1.0 / math.log2(i + 2)
                seen |= new
        ideal = sum(1.0 / math.log2(i + 2)
                    for i in range(min(len(gold_set), k)))
        out[f"ndcg@{k}"] = (dcg / ideal) if ideal else 0.0
    # mrr from first_hit_rank map {node: rank}
    ranks = []
    if isinstance(first_hit, dict):
        ranks = [r for r in first_hit.values() if isinstance(r, (int, float))]
    out["mrr"] = (1.0 / min(ranks)) if ranks else 0.0
    return out


# ---------------------------------------------------------------------------
# Webapp: noregression / multiturn / behavioral reports -> JSONL
# ---------------------------------------------------------------------------

def _recall_metrics(recall: Any, rr: Any,
                    first_hit: Any) -> Dict[str, float]:
    # Unscored rows (negatives: no gold evidence) keep an EMPTY metrics dict —
    # compare() pairs only on qids scored in both files. Writing 0.0 here
    # would silently drag every mean down and punish abstention targets.
    if not recall:
        return {}
    m = {f"recall@{k}": float(v) for k, v in recall.items()}
    ks = [str(k) for k in sorted(int(k) for k in recall)]
    top = ks[-1]
    m[f"hit@{top}"] = 1.0 if float(recall[top]) > 0 else 0.0
    m["mrr"] = float(rr or 0.0)
    if first_hit is not None:
        m["first_hit_rank"] = float(first_hit)
    return m


def migrate_webapp(webapp_dir: Path, out_root: Path) -> List[Path]:
    written = []
    specs = [
        ("noregression_report.json", "agentic-single-dev",
         "agentic_v2+collect_evidence", "dev", False),
        ("multiturn_report.json", "agentic-multi-dev",
         "agentic_v2+collect_evidence+history", "dev", True),
    ]
    for fname, run_id, system_id, split, multiturn in specs:
        src = webapp_dir / fname
        if not src.exists():
            print(f"skip {fname}: not found", file=sys.stderr)
            continue
        d = json.loads(src.read_text(encoding="utf-8"))
        rows = []
        for r in d.get("rows", []):
            gen: Dict[str, Any] = {
                "answer": r.get("answer"),
                "citations": [],
                "judge": {},
                "n_cited": r.get("n_cited"),
                "behavior_ok": r.get("behavior_ok"),
                "exact_abstention": r.get("exact_abstention"),
            }
            if multiturn:
                gen["fusion"] = r.get("fusion")
                gen["condensed"] = r.get("condensed")
                gen["condense_overlap"] = r.get("condense_overlap")
            row: Dict[str, Any] = {
                "run_id": run_id,
                "system_id": system_id,
                "qid": r.get("id"),
                "split": split,
                "retrieved": [],
                "metrics": _recall_metrics(r.get("recall"), r.get("rr"),
                                           r.get("first_hit_rank")),
                "latency_ms": {"total": (r.get("elapsed_s") or 0) * 1000},
                "generation": gen,
                "mock": False,
                "errors": [],
            }
            if multiturn:
                row["dialogue_id"] = r.get("id")
            rows.append(row)
        manifest = _manifest(run_id, [src], {
            "system_id": system_id, "split": split,
            "summary_original": d.get("summary"),
        })
        written.append(_write(out_root / run_id, run_id, rows, manifest))

    # behavioral scenarios: binary pass/fail per scenario
    src = webapp_dir / "report.json"
    if src.exists():
        rep = json.loads(src.read_text(encoding="utf-8"))
        rows = [{
            "run_id": "agentic-behavioral-dev",
            "system_id": "agentic_v2+collect_evidence+llm_chat",
            "qid": r.get("id"),
            "split": "dev",
            "retrieved": [],
            "metrics": {"pass": 1.0 if r.get("status") == "PASS" else 0.0},
            "latency_ms": {"total": (r.get("elapsed_s") or 0) * 1000},
            "generation": {
                "answer": r.get("answer"),
                "citations": r.get("cited", []),
                "judge": r.get("judge") or {},
                "behavior": r.get("behavior"),
                "fusion": r.get("fusion"),
                "deterministic_failures": r.get("deterministic_failures", []),
            },
            "mock": False,
            "errors": [r["retrieval_error"]] if r.get("retrieval_error") else [],
        } for r in rep]
        manifest = _manifest("agentic-behavioral-dev", [src], {
            "system_id": "agentic_v2+collect_evidence+llm_chat",
            "split": "dev",
            "n_pass": sum(1 for r in rep if r.get("status") == "PASS"),
            "n_total": len(rep),
        })
        written.append(_write(out_root / "agentic-behavioral-dev",
                              "agentic-behavioral-dev", rows, manifest))
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--engine-only", action="store_true")
    ap.add_argument("--webapp-only", action="store_true")
    ap.add_argument("--out", default=str(ENGINE_ROOT / "experiments" / "phase0"),
                    help="output root for per_question.jsonl runs")
    args = ap.parse_args(argv)
    do_engine = args.all or args.engine_only or not args.webapp_only
    do_webapp = args.all or args.webapp_only or not args.engine_only
    out_root = Path(args.out)
    for p in (migrate_engine(ENGINE_ROOT / "evaluation" / "results", out_root)
              if do_engine else []):
        print("wrote", p)
    webapp_dir = WEBAPP_ROOT / "backend" / "agentic_v2"
    for p in (migrate_webapp(webapp_dir, out_root) if do_webapp else []):
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
