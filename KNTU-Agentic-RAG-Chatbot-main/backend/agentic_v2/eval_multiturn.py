# -*- coding: utf-8 -*-
"""
Agentic v2 — Step-2 multi-turn evaluation (dual retrieval under REAL history).

``eval_noregression.py`` (step 1) always calls ``collect_evidence(q, [])`` —
a single-turn probe. It never exercises condensation, the second search arm,
or anchored cross-reranking. This script closes that gap: it drives the SAME
production entry points (``pipeline.collect_evidence``,
``policy_prompt.build_policy_messages``) with REAL multi-turn history, so the
metrics below are the first ones that actually measure the "dual retrieval"
half of the v2 architecture rather than assuming it works.

Dataset: ``evaluation/dataset/resolved_multiturn_gold.jsonl`` (36 hand-built
conversations: coreference/ellipsis follow-ups, topic pivots across degree
levels, cumulative drill-downs, comparative questions, rewrite-drift traps
copied from the v1 failure mode, and honest "info not in the docs" follow-ups
— see ``multiturn_gold.jsonl``'s categories).

Reports, per record:
  * Retrieval (node level, same convention as step 1): Recall@k / Hit@k / MRR,
    computed ONLY for records with non-empty ``relevant`` — i.e. the follow-up
    itself is answerable from the corpus.
  * Condensation sanity (NOT scored, diagnostic only): word-overlap between
    the pipeline's actual rewritten query (``evidence["condensed"]``) and the
    hand-authored ``gold_rewrite``, flagged when low so a human can spot-check
    whether the condenser drifted. This is a cheap proxy, not a judge — see
    the thesis write-up for why an LLM-judge was not used here.
  * Fusion mode reached (single / anchored / rrf) — anchored is expected for
    every record here since history is always non-empty.
  * Behavior (generation, judge-free, same convention as step 1): answerable
    follow-ups → answered-with-citation rate; unanswerable follow-ups
    (negative_followup / rewrite_drift_negative / comparative_negative) →
    zero-citation honesty rate.

Usage (from the backend dir; Kaggle tunnels up, VPN off; docs seed-indexed):
    .\\.venv\\Scripts\\python.exe agentic_v2\\eval_multiturn.py
    ... --no-gen        # retrieval + condensation only (fast)
    ... --limit 5        # smoke subset
    ... --gold <path>    # override gold path (default: engine repo's resolved_multiturn_gold.jsonl)

Prerequisite: same as eval_noregression.py (covered_node_ids-capable engine).
Writes ``agentic_v2/multiturn_report.json``.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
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
from agentic_v2.eval_noregression import (  # noqa: E402  (reuse, don't fork)
    gold_node_ids, recall_at, first_hit_rank, preflight, _default_gold,
)

HERE = Path(__file__).resolve().parent
DEFAULT_GOLD = _default_gold("resolved_multiturn_gold.jsonl")

_WORD_RE = re.compile(r"[\w؀-ۿ]+")


def _tokens(text: str) -> Set[str]:
    return set(_WORD_RE.findall((text or "").lower()))


def _overlap(a: str, b: str) -> float:
    """Jaccard word overlap — a cheap drift smell-test, NOT a quality score."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def load_gold(path: Path) -> List[Dict[str, Any]]:
    records = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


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
        history = rec.get("history") or []
        category = rec.get("category", "")
        gold = gold_node_ids(rec)
        is_negative = not gold
        t0 = time.time()

        evidence = await pipeline.collect_evidence(q, history)  # REAL history
        sources = evidence["sources"]
        nodesets = [set(s.get("covered_node_ids") or []) for s in sources]

        row: Dict[str, Any] = {
            "id": rec.get("id"), "category": category, "question": q,
            "n_sources": len(sources), "gold_nodes": len(gold),
            "fusion": evidence.get("fusion"),
            "condensed": evidence.get("condensed"),
        }
        gold_rewrite = rec.get("gold_rewrite") or ""
        if evidence.get("condensed") and gold_rewrite:
            row["condense_overlap"] = round(_overlap(evidence["condensed"], gold_rewrite), 3)

        if not is_negative:
            row["recall"] = {k: round(recall_at(nodesets, gold, k), 4) for k in ks}
            rank = first_hit_rank(nodesets, gold)
            row["first_hit_rank"] = rank
            row["rr"] = round(1.0 / rank, 4) if rank else 0.0

        if run_generation:
            messages, kept = pp.build_policy_messages(q, sources, history=history)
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
            extra = " fusion={}".format(row["fusion"])
            if not is_negative and "recall" in row:
                extra += " R@{}={}".format(k_max, row["recall"][k_max])
            if "condense_overlap" in row:
                extra += " overlap={}".format(row["condense_overlap"])
            if run_generation:
                extra += " cited={} ok={}".format(row.get("n_cited"), row.get("behavior_ok"))
            print("[{:02d}/{}] {} {} {}{} ({}s)".format(
                n, len(records), row["id"], category, tag, extra, row["elapsed_s"]))

    # ---- aggregate ----
    positives = [r for r in rows if "recall" in r]
    negatives = [r for r in rows if "recall" not in r]
    summary: Dict[str, Any] = {
        "n_total": len(rows), "n_scored": len(positives), "n_negative": len(negatives),
        "ks": ks,
        "recall": {k: round(sum(r["recall"][k] for r in positives) / max(1, len(positives)), 4)
                   for k in ks},
        "hit_at_k": round(sum(1 for r in positives if r.get("first_hit_rank")) / max(1, len(positives)), 4),
        "mrr": round(sum(r.get("rr", 0.0) for r in positives) / max(1, len(positives)), 4),
        "fusion_modes": {},
        "by_category": {},
    }
    for r in rows:
        summary["fusion_modes"][r["fusion"]] = summary["fusion_modes"].get(r["fusion"], 0) + 1
    overlaps = [r["condense_overlap"] for r in rows if "condense_overlap" in r]
    if overlaps:
        summary["condense_overlap_mean"] = round(sum(overlaps) / len(overlaps), 3)
        summary["condense_overlap_low_ids"] = [
            r["id"] for r in rows if r.get("condense_overlap", 1.0) < 0.2
        ]
    for cat in sorted({r["category"] for r in rows}):
        subset_pos = [r for r in positives if r["category"] == cat]
        subset_all = [r for r in rows if r["category"] == cat]
        entry: Dict[str, Any] = {"n": len(subset_all)}
        if subset_pos:
            entry["recall"] = {k: round(sum(r["recall"][k] for r in subset_pos) / len(subset_pos), 4)
                                for k in ks}
        summary["by_category"][cat] = entry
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


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", default=str(DEFAULT_GOLD))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--no-gen", action="store_true", help="retrieval + condensation only (fast)")
    args = ap.parse_args()

    gold_path = Path(args.gold)
    if not gold_path.exists():
        raise SystemExit("resolved_multiturn_gold.jsonl not found at: {}".format(gold_path))
    records = load_gold(gold_path)
    if args.limit:
        records = records[: args.limit]
    print("Loaded {} multi-turn gold records from {}".format(len(records), gold_path.name))

    guard_facts = await preflight(run_generation=not args.no_gen)

    t0 = time.time()
    result = await evaluate_records(records, run_generation=not args.no_gen)
    result["guard"] = {"module": "agentic_v2.guard.assert_real_stack",
                       "run_generation": not args.no_gen, **guard_facts}
    out = HERE / "multiturn_report.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    s = result["summary"]
    print("\n===== MULTI-TURN SUMMARY (v2 pipeline, real history) =====")
    print("scored positives:", s["n_scored"], "| negatives:", s["n_negative"],
          "| total:", s["n_total"], "| wall: {:.1f} min".format((time.time() - t0) / 60))
    print("Recall(node)@k:", s["recall"], "| Hit@{}:".format(s["ks"][-1]), s["hit_at_k"],
          "| MRR:", s["mrr"])
    print("Fusion modes reached:", s["fusion_modes"],
          "(anchored/rrf expected for all — 'single' means history was ignored, investigate)")
    if "condense_overlap_mean" in s:
        print("Condensation word-overlap vs gold_rewrite: mean={} | low(<0.2)={}".format(
            s["condense_overlap_mean"], s["condense_overlap_low_ids"]))
    for cat, m in s["by_category"].items():
        r = m.get("recall", {}).get(s["ks"][-1], "n/a")
        print("  {:<22} n={:<3} R@{}={}".format(cat, m["n"], s["ks"][-1], r))
    if "generation" in s:
        g = s["generation"]
        print("Generation behavior: positives answered-with-citations = {} | "
              "negatives uncited(honest) = {} | dry abstention phrases = {}".format(
                  g["positives_answered_rate"], g["negatives_uncited_rate"],
                  g["exact_dry_abstentions"]))
    print("\nNOTE: condense_overlap is a drift SMELL-TEST, not a quality score — low-overlap "
          "rows deserve a human read of the actual `condensed` string, not an automatic fail.")
    print("Report ->", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
