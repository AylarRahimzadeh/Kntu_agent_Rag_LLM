# Multi-turn Query Formation and Fusion Systems Specification (S0–S5)

**Document Reference:** Roadmap §Phase 4.3 (`4.3 [AGENT] Systems compared`) & §Phase 4.2 (`Cache expensive artifacts`)
**Target:** Bachelor's Thesis Contribution Axis B — Retrieval and Fusion for Multi-turn Persian Conversations.

---

## 1. System Taxonomy & Experimental Grid

All systems share the exact same first-stage retriever (BGE-M3 + BM25 hybrid), reranker (`bge-reranker-v2-m3`), and normalizer. Only the **query formation** and **fusion mechanism** differ.

| System ID | Name | Query Formulation | Fusion Mechanism | Cross-Encoder Pairs | Extra LLM Calls |
|---|---|---|---|---|---|
| **S0** | Raw Only | $q_{raw}$ (user follow-up alone) | Single-arm: rank by $\sigma_{raw}(c)$ | $k$ | 0 |
| **S1** | Condensed Only | $q_{cond}$ (LLM rewrite at $\alpha=0$) | Single-arm: rank by $\sigma_{cond}(c)$ | $k$ | 1 |
| **S2** | Concat History | $q_{concat}$ (History turns + follow-up) | Single-arm: rank by $\sigma_{concat}(c)$ | $k$ | 0 |
| **S3** | Dual Rank RRF | Dual: $q_{raw}$ and $q_{cond}$ | Pure Rank: $RRF(c) = \frac{1}{\kappa + r_a} + \frac{1}{\kappa + r_b}$ | **0** | 1 |
| **S4** | **Anchored Cross-Reranking** | Dual: $q_{raw}$ and $q_{cond}$ | Score: $S(c) = \alpha \sigma_{raw}(c) + (1-\alpha) \sigma_{cond}(c)$ | $2 \cdot \|C_{union}\|$ | 1 |
| **S5** | CW-RRF Fallback | Dual: $q_{raw}$ and $q_{cond}$ | Weighted Rank: $S(c) = \frac{w_r}{\kappa + r_a} + \frac{w_c}{\kappa + r_b}$ | **0** | 1 |

---

## 2. Mathematical Formulations

### S4 — Anchored Cross-Reranking (Primary Contribution)
For every candidate chunk $c$ in the deduplicated candidate union $C = C_{raw} \cup C_{cond}$:
$$S_{anchored}(c) = \alpha \cdot \sigma_{raw}(c) + (1 - \alpha) \cdot \sigma_{cond}(c)$$
- Default parameters: $\alpha = 0.6$, $\varepsilon = 0.02$.
- **Consensus Tie-break:** Within score intervals of width $\varepsilon$, preference is given to candidates with dual provenance (retrieved in both searches), then by first-stage rank in $q_{raw}$.
- **Emergent Adaptivity:** When $q_{raw}$ is purely anaphoric («نرخش چقدره؟»), cross-encoder score distribution $\sigma_{raw}$ is flat (low variance), allowing $\sigma_{cond}$ to decide. When $q_{raw}$ contains specific terminology, $\sigma_{raw}$ dominates, preventing condensation drift from poisoning the result.

### S5 — Confidence-Weighted RRF (CW-RRF Fallback)
When the cross-encoder reranker endpoint is offline:
$$S_{CW-RRF}(c) = \frac{w_{raw}}{\kappa + \text{rank}(c, q_{raw})} + \frac{w_{cond}}{\kappa + \text{rank}(c, q_{cond})}$$
- Defaults: $w_{raw} = 0.6$, $w_{cond} = 0.4$, $\kappa = 60$.

### S3 — Standard RRF
$$S_{RRF}(c) = \frac{1}{\kappa + \text{rank}(c, q_{raw})} + \frac{1}{\kappa + \text{rank}(c, q_{cond})}$$
- Default: $\kappa = 60$.

---

## 3. Artifact Caching for Zero-GPU Parameter Sweeps (§Phase 4.2)

To sweep the continuous parameter grid without repeating inference:

1. **`QueryCondensationCache`:**
   Key: `(dialogue_id, turn, history_window, condenser_version)` $\to$ `condensed_query_text`.
   Generated once at temperature 0.

2. **`RerankerScoreCache`:**
   Key: `(query_text, chunk_id)` $\to$ $\sigma \in [0.0, 1.0]$.
   Evaluated once per unique query and retrieved candidate.

3. **In-Memory Sweeping (`FusionSweeper`):**
   Given the cached score store, sweeping:
   - $\alpha \in \{0.0, 0.2, 0.4, 0.5, 0.6, 0.8, 1.0\}$
   - $\varepsilon \in \{0.0, 0.02, 0.05\}$
   - $\kappa \in \{10, 30, 60, 100\}$
   - History window $\in \{0, 2, 4, 6\}$
   runs as pure vectorized linear algebra in under 50 milliseconds across the entire dialogue suite.
