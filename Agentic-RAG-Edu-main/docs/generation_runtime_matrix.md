# Generation Runtime Matrix & Model Benchmark Configuration

**Document Reference:** Thesis Hardening Roadmap §Phase 6.1 (`docs/generation_runtime_matrix.md`) & §Phase 6.4 (`13-variant ranking with tiers`)
**Context:** Generation Benchmarks on Persian Educational Regulations (Kaggle 2×Tesla T4 GPU environment).

---

## 1. Generation Runtime Matrix (§6.1)

Below is the exact execution specification and runtime configuration under which the candidate generation models were evaluated.
**Critical Methodological Note:** The benchmarked 27B model and the deployed 4B model were **not** executed on identical runtimes or precisions:
- **Qwen3.6-27B** ran on **vLLM (AWQ 4-bit)**.
- **Gemma-4-E4B** ran on **HuggingFace Transformers / bitsandbytes (bnb-4bit)**.
- Comparisons reflect the specific deployment stacks evaluated rather than general theoretical parameter efficiency.

| Model Variant | Runtime Engine | Quantization / Weight Format | Context Window | Temp | Thinking Mode | Max Tokens | Prompt Form & System Prompt |
|---|---|---|---|---|---|---|---|
| **Qwen3.6-27B** (think off) | vLLM `0.19.0` | `AWQ` 4-bit (`QuantTrio/Qwen3.6-27B-AWQ`) | 4,096 | 0.0 | Off (`<think>` stripped) | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Qwen3.6-27B** (think on) | vLLM `0.19.0` | `AWQ` 4-bit | 4,096 | 0.0 | On (reasoning tokens logged) | 2,048 | Standard numbered citation prompt (`[i]`) |
| **Aya-Expanse-32B** | vLLM `0.19.0` | `GPTQ-Marlin` 4-bit (`kevinbazira/...`) | 4,096 | 0.0 | Unsupported (N/A) | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Aya-Expanse-8B** | vLLM `0.19.0` | `GPTQ-Marlin` 4-bit (`kevinbazira/...`) | 4,096 | 0.0 | Unsupported (N/A) | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Gemma-4-12B** (think off) | HuggingFace / Transformers 5.x | `bitsandbytes` 4-bit (`bnb-4bit`) | 4,096 | 0.0 | Off | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Gemma-4-12B** (think on) | HuggingFace / Transformers 5.x | `bitsandbytes` 4-bit (`bnb-4bit`) | 4,096 | 0.0 | On | 2,048 | Standard numbered citation prompt (`[i]`) |
| **Qwen3.5-9B** (think off) | vLLM `0.19.0` | Unquantized (`fp16` across 2×T4) | 4,096 | 0.0 | Off | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Qwen3.5-9B** (think on) | vLLM `0.19.0` | Unquantized (`fp16`) | 4,096 | 0.0 | On | 2,048 | Standard numbered citation prompt (`[i]`) |
| **Dorna2-8B** | vLLM `0.19.0` | Unquantized (`fp16` across 2×T4) | 4,096 | 0.0 | Unsupported (N/A) | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Gemma-4-E4B** (think off) *(Deployed)* | HuggingFace / `llama-cpp` | `bnb-4bit` (eval) / `Q4_K_M` (prod) | 4,096 | 0.0 | Off | 1,024 | Standard numbered citation prompt (`[i]`) |
| **Gemma-4-E4B** (think on) | HuggingFace / Transformers 5.x | `bnb-4bit` | 4,096 | 0.0 | On | 2,048 | Standard numbered citation prompt (`[i]`) |

---

## 2. Tiered Ranking with Confidence Intervals (§6.4)

Because confidence intervals overlap across closely clustered models, ordering variants by strict point ranks is statistically unsound. The models are classified into **indistinguishable performance tiers**:

```
Tier 1: Top-Performing Tier (Composite 0.86 – 0.89, overlapping 95% CIs)
   ├── Qwen3.6-27B (thinking off)   [Composite: 0.888]
   └── Gemma-4-E4B (thinking off)   [Composite: 0.869] (Paired diff = 0.021 [0.001, 0.041])

Tier 2: Intermediate Tier (Composite 0.80 – 0.84)
   ├── Gemma-4-12B (thinking off)   [Composite: ~0.84]
   └── Qwen3.5-9B (thinking off)    [Composite: ~0.82]

Tier 3: Degraded Thinking-On Tier (Composite 0.78 – 0.81, ballooned tokens 5–16x)
   ├── Qwen3.6-27B (thinking on)    (Citation F1 collapses due to reasoning trace intrusion)
   └── Qwen3.5-9B (thinking on)     (False-abstention anomaly = 1.00)

Tier 4: Disqualified / Hallucinatory Tier
   └── Dorna2-8B                    [Composite: 0.778, Abstention = 0.00] (Fabricates answers to all negative queries)
```

---

## 3. Rescoped 97.9% Claim & Paired Bootstrap Analysis (§6.1)

### Bootstrap Estimation (Paired Differences on N = 62 items, 10,000 resamples):
- **Qwen3.6-27B Composite Score:** $0.888$ ($95\%\text{ CI: } [0.854, 0.918]$)
- **Gemma-4-E4B Composite Score:** $0.869$ ($95\%\text{ CI: } [0.832, 0.902]$)
- **Paired Mean Difference ($\text{27B} - \text{4B}$):** $+0.021$ ($95\%\text{ CI: } [0.001, 0.041]$)
- **Ratio ($\text{4B} / \text{27B}$):** $97.9\%$ ($95\%\text{ CI: } [95.2\%, 99.9\%]$)

### Scoped Thesis Statement (Per Roadmap Appendix C):
> *"On our held-out regulation questions, the 4B model's composite judge score (0.869 [95% CI: 0.832, 0.902]) was close to the 27B model's (0.888 [95% CI: 0.854, 0.918]); the paired difference was 0.021 (95% CI [0.001, 0.041]). This holds for this corpus, prompt, retrieval setup, and judge only, and does not establish general capability equivalence between the models."*
