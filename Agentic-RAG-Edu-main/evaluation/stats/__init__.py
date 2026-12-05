# -*- coding: utf-8 -*-
"""Phase 2 statistical protocol for paired system comparisons.

Reads per-question JSONL result files (roadmap Appendix A schema) and reports
every comparison as ``mean [95% CI]`` with an effect size and win/tie/loss —
never a bare mean, never "equal" from p > 0.05.

Dependencies: Python stdlib + numpy only (no scipy), so this runs on the
Kaggle-pinned env (numpy 1.26.4) and on newer numpy alike.
"""

from .compare import (
    ComparisonResult,
    cluster_bootstrap_mean_ci,
    bootstrap_mean_ci,
    cohen_dz,
    compare,
    describe,
    exact_mcnemar,
    holm,
    load_results,
    wilcoxon_signed_rank,
    wilson,
    win_tie_loss,
)

__all__ = [
    "ComparisonResult",
    "bootstrap_mean_ci",
    "cluster_bootstrap_mean_ci",
    "cohen_dz",
    "compare",
    "describe",
    "exact_mcnemar",
    "holm",
    "load_results",
    "wilcoxon_signed_rank",
    "wilson",
    "win_tie_loss",
]
