# -*- coding: utf-8 -*-
"""
Agentic v2 — Step-1 no-regression evaluation (one command, zero UI).

Runs the 62-question human-verified gold set (resolved_gold.jsonl, node-level
relevance) through the LIVE v2 pipeline end-to-end and reports:

  * Retrieval (node level, the thesis headline convention):
      Recall@k over the evidence set, Hit@k, MRR — gold node_id matched
      against each source's ``covered_node_ids``.
  * Behavior (generation, judge-free):
      positives → answered-with-citations rate (false-abstention watch),
      negatives → zero-citation honesty rate (hallucination watch),
      exact dry-abstention occurrences (v2 should phrase honesty naturally).

Usage (from the backend dir; Kaggle tunnels up, VPN off; docs seed-indexed):
    .\\.venv\\Scripts\\python.exe agentic_v2\\eval_noregression.py
    ... --no-gen        # retrieval-only (fast, ~3 min)
    ... --limit 5       # smoke subset
    ... --gold <path>   # override gold path (default: engine repo's resolved_gold.jsonl)

Prerequisite: engine deployed at/after commit adding `covered_node_ids` to
/search sources (the script verifies this and aborts with instructions if not).
Writes ``agentic_v2/noregression_report.json``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from services import settings_service  # noqa: E402
from agentic_v2 import pipeline  # noqa: E402
from agentic_v2 import policy_prompt as pp  # noqa: E402
from agentic_v2.guard import assert_real_stack  # noqa: E402  (R8 fallback guard)

HERE = Path(__file__).resolve().parent


def _default_gold(filename: str) -> Path:
    """Locate the engine gold file next to this repo; fall back to legacy paths."""
    repo_root = _BACKEND.parents[1]
    candidates = [
        # current layout: <match>/KNTU-Agentic-RAG-Chatbot-main beside <match>/Agentic-RAG-Edu-main
        repo_root / "Agentic-RAG-Edu-main" / "evaluation" / "dataset" / filename,
        # legacy nested layout: <match>/KNTU-Agentic-RAG-Chatbot-main/KNTU-Agentic-RAG-Chatbot-main
        repo_root.parent / "Agentic-RAG-Edu-main" / "Agentic-RAG-Edu-main"
        / "evaluation" / "dataset" / filename,
        repo_root / "Project" / "evaluation" / "dataset" / filename,
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


# Engine repo sits beside the webapp project on this machine.
DEFAULT_GOLD = _default_gold("resolved_gold.jsonl")

# Historical single-turn reference (engine-side sweep, 2026-06-22, same corpus &
# locked architecture) — printed as CONTEXT ONLY (different day/index build):
_REFERENCE_NOTE = (
    "مرجع تاریخی (sweep موتور، 2026-06-22، همین پیکره/معماری): "
    "Recall@5=0.994  nDCG@5=0.930 — مقایسه‌ی مستقیم نیست (روز/ایندکس متفاوت)؛ "
    "ملاک پس‌رفت: Recall@k همین اجرا در همان مرتبه بماند."
)


# ---------------------------------------------------------------------------
# Gold loading
# ---------------------------------------------------------------------------
def load_gold(path: Path) -> List[Dict[str, Any]]:
    records = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def gold_node_ids(record: Dict[str, Any]) -> Set[str]:
    return {
        p["node_id"]
        for p in (record.get("relevant") or [])
        if isinstance(p, dict) and p.get("node_id")
    }


# ---------------------------------------------------------------------------
# Node-level retrieval metrics (mirrors evaluation/metrics conventions:
# Recall denominator = |gold| — stable across chunking strategies)
# ---------------------------------------------------------------------------
def recall_at(nodesets: List[Set[str]], gold: Set[str], k: int) -> float:
    covered: Set[str] = set()
    for s in nodesets[:k]:
        covered |= s
    return len(covered & gold) / len(gold)


def first_hit_rank(nodesets: List[Set[str]], gold: Set[str]) -> Optional[int]:
    for i, s in enumerate(nodesets, start=1):
        if s & gold:
            return i
    return None


# ---------------------------------------------------------------------------
# Evaluation core (testable: remotes injected via the imported modules)
# ---------------------------------------------------------------------------
async def evaluate_records(
    records: List[Dict[str, Any]], *, run_generation: bool = True,
    verbose: bool = True,
) -> Dict[str, Any]:
    settings = settings_service.load_settings()
    k_max = max(1, int(settings.get("rerank_top_k", 4)))
    ks = list(range(1, k_max + 1))

    rows: List[Dict[str, Any]] = []
    for n, rec in enumerate(records, start=1):
        q = rec["question"]
        category = rec.get("category", "")
        gold = gold_node_ids(rec)
        is_negative = category == "negative" or not gold
        t0 = time.time()

        evidence = await pipeline.collect_evidence(q, [])   # single-turn → single arm
        sources = evidence["sources"]
        nodesets = [set(s.get("covered_node_ids") or []) for s in sources]

        row: Dict[str, Any] = {
            "id": rec.get("id"), "category": category, "question": q,
            "n_sources": len(sources), "gold_nodes": len(gold),
        }
        if not is_negative:
            row["recall"] = {k: round(recall_at(nodesets, gold, k), 4) for k in ks}
            rank = first_hit_rank(nodesets, gold)
            row["first_hit_rank"] = rank
            row["rr"] = round(1.0 / rank, 4) if rank else 0.0

        if run_generation:
            messages, kept = pp.build_policy_messages(q, sources)
            answer = await pipeline._chat(
                messages,
                temperature=float(settings.get("temperature", 0.0)),
                max_tokens=int(settings.get("max_tokens", 1024)),
            )
            cited = pp.cited_indices(answer, kept)
            row.update({
                "answer": answer, "n_cited": len(cited),
                "exact_abstention": pp.EXACT_ABSTENTION in answer,
            })
            if is_negative:
                row["behavior_ok"] = len(cited) == 0        # honest, uncited
            else:
                row["behavior_ok"] = len(cited) >= 1        # answered from docs

        row["elapsed_s"] = round(time.time() - t0, 1)
        rows.append(row)
        if verbose:
            tag = "NEG" if is_negative else "POS"
            extra = ""
            if not is_negative and "recall" in row:
                extra = " R@{}={}".format(k_max, row["recall"][k_max])
            if run_generation:
                extra += " cited={} ok={}".format(row.get("n_cited"), row.get("behavior_ok"))
            print("[{:02d}/{}] {} {}{} ({}s)".format(
                n, len(records), row["id"], tag, extra, row["elapsed_s"]))

    # ---- aggregate ----
    positives = [r for r in rows if "recall" in r]
    negatives = [r for r in rows if r.get("category") == "negative" or not r.get("gold_nodes")]
    summary: Dict[str, Any] = {
        "n_total": len(rows), "n_scored": len(positives), "ks": ks,
        "recall": {k: round(sum(r["recall"][k] for r in positives) / max(1, len(positives)), 4)
                   for k in ks},
        "hit_at_k": round(sum(1 for r in positives if r.get("first_hit_rank")) / max(1, len(positives)), 4),
        "mrr": round(sum(r.get("rr", 0.0) for r in positives) / max(1, len(positives)), 4),
        "by_category": {},
    }
    for cat in sorted({r["category"] for r in positives}):
        subset = [r for r in positives if r["category"] == cat]
        summary["by_category"][cat] = {
            "n": len(subset),
            "recall": {k: round(sum(r["recall"][k] for r in subset) / len(subset), 4) for k in ks},
        }
    if run_generation:
        pos_gen = [r for r in rows if r.get("behavior_ok") is not None and "recall" in r]
        neg_gen = [r for r in rows if r.get("behavior_ok") is not None and "recall" not in r]
        summary["generation"] = {
            "positives_answered_rate": round(
                sum(1 for r in pos_gen if r["behavior_ok"]) / max(1, len(pos_gen)), 4),
            "negatives_uncited_rate": round(
                sum(1 for r in neg_gen if r["behavior_ok"]) / max(1, len(neg_gen)), 4),
            "exact_dry_abstentions": sum(1 for r in rows if r.get("exact_abstention")),
        }
    return {"summary": summary, "rows": rows}


# ---------------------------------------------------------------------------
# Preflight + CLI (R8: shared fallback guard — aborts on mock/stale/wrong-model)
# ---------------------------------------------------------------------------
async def preflight(run_generation: bool) -> Dict[str, Any]:
    """Thin wrapper kept for backward compat; the checks live in guard.py."""
    return await assert_real_stack(run_generation=run_generation)


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=str(DEFAULT_GOLD))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--no-gen", action="store_true", help="retrieval metrics only (fast)")
    args = ap.parse_args()

    gold_path = Path(args.gold)
    if not gold_path.exists():
        raise SystemExit("resolved_gold.jsonl not found at: {}".format(gold_path))
    records = load_gold(gold_path)
    if args.limit:
        records = records[: args.limit]
    print("Loaded {} gold records from {}".format(len(records), gold_path.name))

    guard_facts = await preflight(run_generation=not args.no_gen)

    t0 = time.time()
    result = await evaluate_records(records, run_generation=not args.no_gen)
    result["guard"] = {"module": "agentic_v2.guard.assert_real_stack",
                       "run_generation": not args.no_gen, **guard_facts}
    out = HERE / "noregression_report.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    s = result["summary"]
    print("\n===== NO-REGRESSION SUMMARY (v2 pipeline, single-turn gold) =====")
    print("scored positives:", s["n_scored"], "| total:", s["n_total"],
          "| wall: {:.1f} min".format((time.time() - t0) / 60))
    print("Recall(node)@k:", s["recall"], "| Hit@{}:".format(s["ks"][-1]), s["hit_at_k"],
          "| MRR:", s["mrr"])
    for cat, m in s["by_category"].items():
        print("  {:<12} n={:<3} R@{}={}".format(cat, m["n"], s["ks"][-1], m["recall"][s["ks"][-1]]))
    if "generation" in s:
        g = s["generation"]
        print("Generation behavior: positives answered-with-citations = {} | "
              "negatives uncited(honest) = {} | dry abstention phrases = {}".format(
                  g["positives_answered_rate"], g["negatives_uncited_rate"],
                  g["exact_dry_abstentions"]))
    print("\n" + _REFERENCE_NOTE)
    print("Report →", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
