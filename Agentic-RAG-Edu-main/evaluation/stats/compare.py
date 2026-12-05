# -*- coding: utf-8 -*-
"""Paired comparison of two per-question result files.

Input: two JSONL files, one JSON object per line, each carrying at least
``qid`` and one metric under ``metrics`` (roadmap Appendix A schema::

    {"qid": "T-0001", "metrics": {"ndcg@5": 0.93, ...}, ...}

For multi-turn files each line may carry ``dialogue_id``; the cluster
bootstrap then resamples dialogues, not turns.

Public entry points:

* :func:`compare` — full comparison dict (also the ``__main__`` CLI).
* :func:`describe` — single-file ``mean [95% CI]`` summary per metric.
* Building blocks: :func:`bootstrap_mean_ci`,
  :func:`cluster_bootstrap_mean_ci`, :func:`wilcoxon_signed_rank`,
  :func:`exact_mcnemar`, :func:`wilson`, :func:`cohen_dz`,
  :func:`win_tie_loss`, :func:`holm`.

Conventions (roadmap Phase 2 / Appendix B):

* Graded metric, single-turn → paired bootstrap CI of the mean difference
  (10,000 resamples, fixed seed, 95% percentile CI) + Wilcoxon as secondary.
* Same, multi-turn → cluster bootstrap over dialogues.
* Binary per-question outcome → exact McNemar + Wilson CI per proportion.
* "No difference" claims need a pre-registered equivalence margin δ
  (see ``docs/analysis_plan.md``); this module reports the CI, the caller
  checks it against δ.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

N_BOOT = 10_000
SEED = 20261011
Z_95 = 1.959963984540054  # two-sided 95% normal quantile


# ---------------------------------------------------------------------------
# IO
# ---------------------------------------------------------------------------

def load_results(path: str | Path) -> Dict[str, Dict[str, Any]]:
    """Load a per-question JSONL file keyed by ``qid``.

    Raises ``ValueError`` on duplicate qids or missing ``qid``/``metrics``.
    """
    out: Dict[str, Dict[str, Any]] = {}
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            qid = rec.get("qid", rec.get("id"))
            if qid is None:
                raise ValueError(f"{path}:{lineno}: record has no 'qid' (or 'id')")
            if qid in out:
                raise ValueError(f"{path}:{lineno}: duplicate qid {qid!r}")
            if "metrics" not in rec or not isinstance(rec["metrics"], dict):
                raise ValueError(f"{path}:{lineno}: record {qid!r} has no 'metrics' dict")
            out[str(qid)] = rec
    if not out:
        raise ValueError(f"{path}: no records found")
    return out


def _metric_values(
    records: Mapping[str, Dict[str, Any]], metric: str
) -> Dict[str, float]:
    vals: Dict[str, float] = {}
    for qid, rec in records.items():
        try:
            vals[qid] = float(rec["metrics"][metric])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"qid {qid!r}: metric {metric!r} missing/not numeric") from exc
    return vals


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------

def _percentile_ci(
    rng: np.random.Generator, values: Sequence[float], n_boot: int, alpha: float
) -> Tuple[float, float, float]:
    """Mean with a percentile bootstrap CI (single sample)."""
    x = np.asarray(values, dtype=float)
    mean = float(np.mean(x))
    idx = rng.integers(0, len(x), size=(n_boot, len(x)))
    boots = np.mean(x[idx], axis=1)
    lo = float(np.percentile(boots, 100 * alpha / 2))
    hi = float(np.percentile(boots, 100 * (1 - alpha / 2)))
    return mean, lo, hi


def bootstrap_mean_ci(
    diffs: Sequence[float], n_boot: int = N_BOOT, seed: int = SEED,
    alpha: float = 0.05,
) -> Tuple[float, float, float]:
    """Mean of paired differences with a percentile bootstrap CI."""
    d = np.asarray(list(diffs), dtype=float)
    if d.size == 0:
        raise ValueError("no paired differences")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, d.size, size=(n_boot, d.size))
    boots = np.mean(d[idx], axis=1)
    return float(np.mean(d)), float(np.percentile(boots, 100 * alpha / 2)), float(
        np.percentile(boots, 100 * (1 - alpha / 2)))


def cluster_bootstrap_mean_ci(
    diffs_by_cluster: Mapping[Any, Sequence[float]],
    n_boot: int = N_BOOT, seed: int = SEED, alpha: float = 0.05,
) -> Tuple[float, float, float]:
    """Mean paired difference with a cluster bootstrap CI.

    Resamples whole clusters (dialogues), then averages all member diffs —
    turns within a dialogue are correlated, so resampling turns would
    understate uncertainty.
    """
    clusters = [np.asarray(v, dtype=float) for v in diffs_by_cluster.values()]
    if not clusters:
        raise ValueError("no clusters")
    flat = np.concatenate(clusters)
    mean = float(np.mean(flat))
    rng = np.random.default_rng(seed)
    k = len(clusters)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.integers(0, k, size=k)
        boots[b] = np.mean(np.concatenate([clusters[i] for i in pick]))
    return mean, float(np.percentile(boots, 100 * alpha / 2)), float(
        np.percentile(boots, 100 * (1 - alpha / 2)))


def cohen_dz(diffs: Sequence[float]) -> float:
    """Standardized paired difference (mean / SD of differences)."""
    d = np.asarray(list(diffs), dtype=float)
    sd = float(np.std(d, ddof=1)) if d.size > 1 else 0.0
    if sd == 0.0:
        return 0.0 if float(np.mean(d)) == 0.0 else math.inf
    return float(np.mean(d) / sd)


def win_tie_loss(diffs: Sequence[float], tol: float = 1e-12) -> Dict[str, int]:
    """Count strictly-positive / tied / strictly-negative differences (B − A)."""
    w = t = l = 0
    for d in diffs:
        if d > tol:
            w += 1
        elif d < -tol:
            l += 1
        else:
            t += 1
    return {"B_wins": w, "ties": t, "A_wins": l}


def flip_list(
    qids: Sequence[str], diffs: Sequence[float], tol: float = 1e-12
) -> List[Dict[str, Any]]:
    """Per-question disagreements for the flip analysis (non-tied only)."""
    out = [
        {"qid": q, "diff_B_minus_A": float(d)}
        for q, d in zip(qids, diffs)
        if abs(d) > tol
    ]
    return sorted(out, key=lambda r: r["diff_B_minus_A"])


# ---------------------------------------------------------------------------
# Hypothesis tests (numpy-only)
# ---------------------------------------------------------------------------

def _normal_sf(x: float) -> float:
    return 0.5 * math.erfc(x / math.sqrt(2.0))


def wilcoxon_signed_rank(
    diffs: Sequence[float],
) -> Tuple[float, int]:
    """Two-sided Wilcoxon signed-rank p-value on paired differences.

    Zero differences are dropped (Wilcoxon convention); returns
    ``(p_value, n_nonzero)``. Normal approximation with continuity correction
    and tie correction — exact for the n this thesis uses.
    """
    d = np.asarray([x for x in diffs if abs(x) > 0.0], dtype=float)
    n = d.size
    if n == 0:
        return 1.0, 0
    ranks = _average_ranks(np.abs(d))
    w_plus = float(np.sum(ranks[d > 0]))
    # tie correction over |d| groups
    _, counts = np.unique(np.abs(d), return_counts=True)
    tie_corr = float(np.sum(counts ** 3 - counts) / 48.0)
    var = n * (n + 1) * (2 * n + 1) / 24.0 - tie_corr
    if var <= 0:
        return 1.0, int(n)
    z = (w_plus - n * (n + 1) / 4.0 - 0.5 * np.sign(
        w_plus - n * (n + 1) / 4.0)) / math.sqrt(var)
    return 2.0 * _normal_sf(abs(z)), int(n)


def _average_ranks(x: np.ndarray) -> np.ndarray:
    order = np.argsort(x, kind="mergesort")
    ranks = np.empty_like(order, dtype=float)
    i = 0
    n = len(x)
    while i < n:
        j = i
        while j + 1 < n and x[order[j + 1]] == x[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return ranks


def exact_mcnemar(b: int, c: int) -> float:
    """Two-sided exact (binomial) McNemar p-value.

    ``b`` = A wrong / B right, ``c`` = A right / B wrong.
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2.0 * _binom_cdf(k, n, 0.5))


def _binom_cdf(k: int, n: int, p: float) -> float:
    total = 0.0
    for i in range(0, k + 1):
        total += math.comb(n, i) * (p ** i) * ((1 - p) ** (n - i))
    return total


def wilson(
    successes: int, n: int, alpha: float = 0.05
) -> Tuple[float, float, float]:
    """Proportion with a Wilson score interval."""
    if n == 0:
        raise ValueError("wilson: n=0")
    z = Z_95 if alpha == 0.05 else math.sqrt(2.0) * _normal_ppf(1 - alpha / 2)
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, center - half), min(1.0, center + half)


def _normal_ppf(p: float) -> float:
    # Acklam's approximation, good to ~1e-9 — plenty for a CI multiplier.
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    if p <= 0.02425:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p >= 0.97575:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
            ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
        (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def holm(p_values: Sequence[float]) -> List[float]:
    """Holm–Bonferroni adjusted p-values (same order as input)."""
    m = len(p_values)
    order = sorted(range(m), key=lambda i: p_values[i])
    adj = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * p_values[idx])
        adj[idx] = min(1.0, running)
    return adj


# ---------------------------------------------------------------------------
# Full comparison
# ---------------------------------------------------------------------------

@dataclass
class ComparisonResult:
    metric: str
    n: int
    mean_A: float
    mean_B: float
    mean_diff_B_minus_A: float
    ci_lo: float
    ci_hi: float
    cohen_dz: float
    wins: int
    ties: int
    losses: int  # A wins
    wilcoxon_p: Optional[float]
    wilcoxon_n_nonzero: int
    binary: bool = False
    mcnemar_p: Optional[float] = None
    mcnemar_b: int = 0  # A wrong / B right
    mcnemar_c: int = 0  # A right / B wrong
    prop_A: Optional[float] = None
    prop_B: Optional[float] = None
    wilson_A: Optional[Tuple[float, float, float]] = None
    wilson_B: Optional[Tuple[float, float, float]] = None
    clustered: bool = False
    n_skipped_unscored: int = 0
    flips: List[Dict[str, Any]] = None  # type: ignore[assignment]

    def verdict(self, delta: Optional[float] = None) -> str:
        """Wording-rule verdict (Phase 2.3): never 'equal' from p > 0.05."""
        lo, hi = self.ci_lo, self.ci_hi
        if lo > 0:
            s = f"B higher (95% CI [{lo:.4f}, {hi:.4f}] excludes 0)"
        elif hi < 0:
            s = f"A higher (95% CI [{lo:.4f}, {hi:.4f}] excludes 0)"
        else:
            s = f"no evidence of a difference (95% CI [{lo:.4f}, {hi:.4f}])"
        if delta is not None:
            s += ("; equivalent within ±%.4f" % delta) if (
                -delta <= lo and hi <= delta) else ("; NOT equivalent within ±%.4f" % delta)
        return s


def _is_binary(values: Sequence[float]) -> bool:
    return all(v in (0.0, 1.0) for v in values)


def compare(
    path_a: str | Path, path_b: str | Path, metric: str,
    n_boot: int = N_BOOT, seed: int = SEED, alpha: float = 0.05,
    cluster_key: str = "dialogue_id",
) -> ComparisonResult:
    """Compare system B against system A on one metric (paired by qid)."""
    rec_a = load_results(path_a)
    rec_b = load_results(path_b)
    common = sorted(set(rec_a) & set(rec_b))
    if not common:
        raise ValueError("no shared qids between the two files")

    def _one(rec: Dict[str, Any]) -> Optional[float]:
        try:
            return float(rec["metrics"][metric])
        except (KeyError, TypeError, ValueError):
            return None

    # Unscored questions (e.g. negatives with no gold evidence) carry no
    # retrieval metric by design — pair only on qids scored in BOTH files,
    # mirroring the engine's n_skipped_no_gold convention.
    scored = [q for q in common
              if _one(rec_a[q]) is not None and _one(rec_b[q]) is not None]
    skipped = [q for q in common if q not in scored]
    if not scored:
        raise ValueError(f"no shared qids with metric {metric!r} "
                         f"({len(skipped)} shared qids unscored)")
    va = _metric_values({q: rec_a[q] for q in scored}, metric)
    vb = _metric_values({q: rec_b[q] for q in scored}, metric)
    common = scored
    avals = [va[q] for q in common]
    bvals = [vb[q] for q in common]
    diffs = [b - a for a, b in zip(avals, bvals)]

    # cluster bootstrap when both files tag dialogues
    clusters: Optional[Dict[Any, List[float]]] = None
    if all(cluster_key in rec_a[q] or "dialogue" in rec_a[q] for q in common) and \
       all(cluster_key in rec_b[q] or "dialogue" in rec_b[q] for q in common):
        def _cid(rec: Dict[str, Any]) -> Any:
            if cluster_key in rec:
                return rec[cluster_key]
            dlg = rec.get("dialogue") or {}
            return dlg.get("dialogue_id", rec.get("qid", rec.get("id")))
        clusters = {}
        for q, d in zip(common, diffs):
            ca, cb = _cid(rec_a[q]), _cid(rec_b[q])
            if ca != cb:
                clusters = None
                break
            clusters.setdefault(ca, []).append(d)

    if clusters is not None and len(clusters) < len(common):
        mean, lo, hi = cluster_bootstrap_mean_ci(clusters, n_boot, seed, alpha)
        clustered = True
    else:
        mean, lo, hi = bootstrap_mean_ci(diffs, n_boot, seed, alpha)
        clustered = False

    binary = _is_binary(avals) and _is_binary(bvals)
    mcnemar_p = mcnemar_b = mcnemar_c = None
    prop_A = prop_B = wilson_A = wilson_B = None
    if binary:
        b = sum(1 for a, bb in zip(avals, bvals) if a == 0.0 and bb == 1.0)
        c = sum(1 for a, bb in zip(avals, bvals) if a == 1.0 and bb == 0.0)
        mcnemar_p, mcnemar_b, mcnemar_c = exact_mcnemar(b, c), b, c
        prop_A = sum(avals) / len(avals)
        prop_B = sum(bvals) / len(bvals)
        wilson_A = wilson(int(sum(avals)), len(avals), alpha)
        wilson_B = wilson(int(sum(bvals)), len(bvals), alpha)

    wil_p, wil_n = wilcoxon_signed_rank(diffs)
    wtl = win_tie_loss(diffs)
    return ComparisonResult(
        metric=metric, n=len(common),
        mean_A=float(np.mean(avals)), mean_B=float(np.mean(bvals)),
        mean_diff_B_minus_A=mean, ci_lo=lo, ci_hi=hi,
        cohen_dz=cohen_dz(diffs),
        wins=wtl["B_wins"], ties=wtl["ties"], losses=wtl["A_wins"],
        wilcoxon_p=wil_p, wilcoxon_n_nonzero=wil_n,
        binary=binary, mcnemar_p=mcnemar_p,
        mcnemar_b=mcnemar_b or 0, mcnemar_c=mcnemar_c or 0,
        prop_A=prop_A, prop_B=prop_B, wilson_A=wilson_A, wilson_B=wilson_B,
        clustered=clustered, n_skipped_unscored=len(skipped),
        flips=flip_list(common, diffs),
    )


def describe(
    path: str | Path, metrics: Sequence[str],
    n_boot: int = N_BOOT, seed: int = SEED, alpha: float = 0.05,
) -> Dict[str, Dict[str, float]]:
    """Single-file summary: ``{metric: {mean, lo, hi, n}}``."""
    recs = load_results(path)
    rng = np.random.default_rng(seed)
    out: Dict[str, Dict[str, float]] = {}
    for metric in metrics:
        scored = [q for q in sorted(recs)
                  if _one_metric(recs[q], metric) is not None]
        if not scored:
            raise ValueError(f"{path}: no records carry metric {metric!r}")
        all_vals = _metric_values({q: recs[q] for q in scored}, metric)
        vals = [all_vals[q] for q in scored]
        mean, lo, hi = _percentile_ci(rng, vals, n_boot, alpha)
        out[metric] = {"mean": mean, "lo": lo, "hi": hi, "n": len(vals),
                       "n_skipped_unscored": len(recs) - len(scored)}
    return out


def _one_metric(rec: Dict[str, Any], metric: str) -> Optional[float]:
    try:
        return float(rec["metrics"][metric])
    except (KeyError, TypeError, ValueError):
        return None


def _fmt_ci(mean: float, lo: float, hi: float) -> str:
    return f"{mean:.4f} [95% CI {lo:.4f}, {hi:.4f}]"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Paired comparison of two per-question JSONL result files.")
    ap.add_argument("file_A", help="baseline per-question JSONL")
    ap.add_argument("file_B", help="challenger per-question JSONL")
    ap.add_argument("metric", help="metric key under 'metrics', e.g. ndcg@5")
    ap.add_argument("--n-boot", type=int, default=N_BOOT)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--delta", type=float, default=None,
                    help="equivalence margin for the verdict line")
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = ap.parse_args(argv)

    res = compare(args.file_A, args.file_B, args.metric, args.n_boot, args.seed)
    if args.json:
        print(json.dumps(asdict(res), ensure_ascii=False, indent=2))
        return 0
    a_name, b_name = Path(args.file_A).stem, Path(args.file_B).stem
    skip_note = (f"  ({res.n_skipped_unscored} shared qids unscored, skipped)"
                   if res.n_skipped_unscored else "")
    print(f"metric: {res.metric}  (n={res.n}{'  clustered by dialogue' if res.clustered else ''}{skip_note})")
    # single-file CIs for context
    da = describe(args.file_A, [args.metric])[args.metric]
    db = describe(args.file_B, [args.metric])[args.metric]
    print(f"A {a_name}: {_fmt_ci(da['mean'], da['lo'], da['hi'])}")
    print(f"B {b_name}: {_fmt_ci(db['mean'], db['lo'], db['hi'])}")
    print(f"paired diff B−A: {_fmt_ci(res.mean_diff_B_minus_A, res.ci_lo, res.ci_hi)}"
          f"  d_z={res.cohen_dz:.3f}  W/T/L={res.wins}/{res.ties}/{res.losses}")
    print(f"Wilcoxon p={res.wilcoxon_p:.4g} (n_nonzero={res.wilcoxon_n_nonzero})")
    if res.binary:
        assert res.wilson_A and res.wilson_B
        print(f"McNemar exact p={res.mcnemar_p:.4g} (b={res.mcnemar_b}, c={res.mcnemar_c})")
        print(f"prop A: {_fmt_ci(*res.wilson_A)}   prop B: {_fmt_ci(*res.wilson_B)}")
    print("verdict:", res.verdict(args.delta))
    if res.flips:
        print(f"flips ({len(res.flips)}), most extreme:")
        for flip in sorted(res.flips, key=lambda r: -abs(r["diff_B_minus_A"]))[:10]:
            print(f"  {flip['qid']}: {flip['diff_B_minus_A']:+.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
