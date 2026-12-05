# Chunker Specification — `AdaptiveHierarchicalChunker`

**Status:** derived from the implementation, not from the README.
Every behavioural claim below cites the exact source lines it was read from.
Code under spec: `modules/chunking/adaptive_hierarchical_chunker.py` (abbrev. **AHC**),
compared against `modules/chunking/hierarchical_chunker.py` (**HC**),
`modules/chunking/fixed_size_chunker.py` (**FS**),
`core/models/hierarchy.py`, `core/models/document.py`,
`core/interfaces/base_chunker.py`, `config/settings.yaml`, `core/constants.py`.

> Scope note for the thesis: the third file in the package,
> `modules/chunking/semantic_chunker.py`, is an unimplemented stub — its
> `__init__`, `chunk`, and `get_config` all raise `NotImplementedError`
> (`semantic_chunker.py:25-45`). It is therefore **not** a comparable system
> and is excluded from this spec and from the Phase 3 baselines.

---

## 1. Input and output types

**Input.** A fully normalised `HierarchyTree` (`core/models/hierarchy.py:134-144`)
produced by `IngestionPipeline.run()` (parse → extract → normalise;
`modules/ingestion/ingestion_pipeline.py:24-38`). The chunker contract requires
that every node's `direct_token_count`, `breadcrumb_token_count`, and
`breadcrumb_path` already carry accurate post-normalisation values
(`core/interfaces/base_chunker.py:29-46`; repeated in AHC `chunk` docstring,
`adaptive_hierarchical_chunker.py:224-236`).

Each `LegalNode` (`core/models/hierarchy.py:60-131`) contributes:

| Field | Meaning for the chunker |
|---|---|
| `title` | Heading text, `#`-markers stripped; used for labels and breadcrumbs |
| `content` | Body text between this heading and the next same-or-higher heading; **excludes** children (`hierarchy.py:86-90`) |
| `children` | Ordered direct children |
| `depth` | Heading level, 1-based (H1 root = 1; `hierarchy.py:93-94`) |
| `has_direct_content` | `content` non-empty after strip (`hierarchy.py:95-98`) |
| `direct_token_count` | Token estimate of `content` alone (`hierarchy.py:99-101`) |
| `breadcrumb_path` | Ancestry path `"root > … > node"`, segments joined with `BREADCRUMB_SEP = " > "` (`core/constants.py:12`; `hierarchy.py:102-107`) |
| `breadcrumb_token_count` | Token estimate of the breadcrumb alone; lets the chunker compute `available = max − breadcrumb` without re-estimation (`hierarchy.py:108-111`) |

**Output.** An ordered `list[Chunk]` in document reading order
(`base_chunker.py:29-46`). Each `Chunk` (`core/models/document.py:26-64`):

| Field | How AHC fills it |
|---|---|
| `chunk_id` | `"{node_id}-chunk-{part}"` (single: `adaptive_hierarchical_chunker.py:628`; merged: `:689`) |
| `doc_id` | Propagated from the tree |
| `text` | Pure content sent to the LLM (labelled-blocks format for merges, §5) |
| `hierarchy_path` | Node's own breadcrumb (single) or shared **parent** path (merged; `:662`) |
| `level` / `node_id` | Anchor node's depth / id |
| `metadata` | `node_type`, `part`/`total_parts`, plus `merged_count`, `merged_titles` (merges), `balanced_split: True` (Law 2 products, `:563`), `forced: True` (force-emits, `:488,508`), and always the provenance manifest below |
| `vector_text` | `"{breadcrumb}:\n{text}"` — the string passed to the embedding model (`document.py:45-50`; AHC `:635`, `:696`) |
| `covered_node_ids` / `covered_node_paths` | Provenance manifest: **every** node whose content is materially present in the chunk (single, horizontal merge, vertical absorption, or combined), deduped in document order (`:772-801`). The evaluation harness maps gold→chunk with the exact predicate `gold_node_id in chunk.metadata["covered_node_ids"]` (`:773-781`). HC and FS emit the same manifest with identical semantics (`hierarchical_chunker.py:347-372`; `fixed_size_chunker.py:400-430`), so all chunkers are scored by one unmodified harness |

**Interface.** All chunkers implement `BaseChunker.chunk(tree)` / `get_config()`
(`base_chunker.py:9-55`); the pipeline swaps them with a YAML-only change
(`pipeline/rag_orchestrator.py:375-428`; `chunking.strategy: adaptive |
hierarchical | fixed`, `config/settings.yaml:65`).

---

## 2. Token accounting (applies to every rule)

- Token estimates come from an injected callable `(text: str) -> int`. Default is
  `default_estimate_tokens` = `max(1, len(text) // 4)`
  (`modules/ingestion/hierarchy_extractor.py:47-57`; AHC `:201-203`).
  In the full pipeline `RAGOrchestrator` passes the active embedding model's real
  tokenizer and sets the ceiling to `tokenizer.model_max_length − 2`
  (`adaptive_hierarchical_chunker.py:160-164`; `pipeline/rag_orchestrator.py:375-398`).
- **Breadcrumb-aware budgets.** Every budget deducts the breadcrumb cost first:
  per-node `node_budget = max − node.breadcrumb_token_count` (`:313, :427`);
  merged bins use a shared `shared_budget = max − tokens(parent_header)` (`:399`),
  where the parent header is the Law 3 label (`:398`). The overflow splitter
  receives a content-only budget for the same reason (`:427-430`;
  HC `:212-223`).
- **Word boundaries.** Splitting (overflow/table paths only) tokenizes with
  `hazm.WordTokenizer(join_verb_parts=False)`, preserving ZWNJ compounds
  (e.g. «کتاب‌های» stays one token); per-word costs come from the injected
  estimator, never from hazm's word count (`:808-855`; HC `:419-496`;
  FS `:71-88` — same division of labour in all three chunkers).
- **Configuration.** `mode: auto` (default) derives
  `min = min(max × min_fill_ratio 0.75, min_cap 400)` and
  `overlap = min(max × overlap_ratio 0.12, overlap_cap 64)`; `mode: manual`
  uses explicit `min_chunk_tokens` / `overlap_tokens`
  (`:183-199`; `config/settings.yaml:71-84`). With the shipped defaults
  (`max: 512`) auto mode yields **min = 384, overlap = 61**.
- **Overlap scope (code-derived limitation).** `overlap_tokens` is consumed
  **only** by the sliding-window overflow splitter (`:824-853`, used at
  `:300` and `:430`). Merged bins have zero inter-chunk overlap — no sentence
  is ever duplicated across two merged chunks. The "overlap" knob therefore
  tunes only the oversized-single-node path, not the common merge path.

---

## 3. Traversal — bottom-up (post-order) DFS with horizontal bin-packing

AHC is post-order: **children before parent** (`:68-74`). HC is the mirror
image — pre-order, parent before children (`hierarchical_chunker.py:179-181`).
FS does not walk the tree as a tree at all; it flattens it pre-order into one
entry stream and slides a fixed window over it (`fixed_size_chunker.py:59-97`).

**Phase 1 — recursive resolution** (`_bottom_up_group`, `:261-353`). For each
node, in document order:

1. Recurse into its children first (post-order guarantee, `:288-291`).
2. Try to absorb returned pending children into the node's own content. If the
   tentative text fits `node_budget`, it becomes the node's *effective text*
   and the node is marked `has_absorbed_children = True` (`:320-330`).
   If it would overflow, the children are force-emitted immediately and the
   parent keeps only its own content (**EC-2**, `:322-325`).
3. Tables short-circuit: a node with direct table content never merges; pending
   children are force-emitted, and the table is emitted standalone, split with
   overlap only if it exceeds its individual budget (**EC-8**, `:293-309`).
4. Nodes with empty effective text (all children already finalized, no own
   body) are skipped (**EC-7**, `:334-337`) — the post-order analogue of HC's
   "Empty Parent" rule (`hierarchical_chunker.py:36-38, :204-206`).
5. Survivors become *effective nodes* carrying `(node, text, tokens,
   has_absorbed_children, covered)` (`:339-347`; `_EffNode` defined `:28-46`).

**Phase 2 — horizontal bin-packing, left → right** (`_bin_pack`, `:359-466`).
Siblings pack greedily: a node joins the current bin while the Law-3-aware
`_merged_tokens` total stays within `shared_budget`; once the bin reaches
`min` it is emitted at once (`:442-461`). The trailing bin below `min` is
resolved by Law 1 / Law 2 (`:404-421`).

**Termination.** Every recursion level returns `(finalized, pending)` with
pending strictly below `min` or Law-1-blocked; pending either absorbs into the
parent, force-emits on overflow (EC-2), or — at the root, which has no parent —
force-emits unconditionally (**EC-1**, `:238-242`). Bins only shrink or emit,
so the algorithm always terminates with every content node covered exactly once
(partition invariant; verified by the provenance tests,
`tests/test_adaptive_covered_nodes.py:1-20`).

**Complexity.** Each node is visited once; each node's text is token-counted a
constant number of times along the single root-to-leaf pass, so the common case
is linear in total input tokens. The exception is the Law 2 fallback
(`:549-558`), which retries progressively finer contiguous splits and
re-measures each candidate group — quadratic in sibling-group size in the worst
case. Sibling groups are small in regulatory documents (articles under a
chapter), so this never dominates in practice, but it is the only
super-linear term.

---

## 4. The Three Laws as precise conditions

### Law 1 — Absorption depth limit (`:113-118`, enforced `:412-417`, set `:328`)

- **Measured:** the boolean `has_absorbed_children` on each effective node —
  True iff the node vertically absorbed pending children in Phase 1 (`:328`).
- **Condition:** a below-`min` bin contains ≥ 1 member with the flag set.
- **Action:** the bin **must not** bubble up as pending to the parent. It is
  resolved in place via Law 2. Rationale (from the code): content that already
  moved one level up must not cascade further and smear across sections.
- **Ablation hook (for §3.3):** deleting the `:412` branch makes every
  undersized bin bubble up; Law-1-off = unlimited vertical cascading.

### Law 2 — Balanced split (`:120-124`, implemented `:516-566`, also used `:415-417`, `:504-505`)

- **Measured:** `_merged_tokens(group, parent_path)` per candidate group —
  the exact token count of the would-be emitted text *including* the Law 3
  header (`:732-761`).
- **Condition:** a bin cannot bubble up (Law 1) or is the final undersized bin,
  or a force-emit of multiple pending nodes is required (`:504`).
- **Action:** split the sibling list into the **minimum N** contiguous
  equal-sized slices (`ceil(n / N)` nodes each) such that **every** slice fits
  `shared_budget`; emit all N even if below `min`, tagged
  `balanced_split: True` (`:549-564`). N = 1 when the whole bin already fits,
  so a lone undersized bin is emitted as-is rather than fragmented.
- **Why "balanced":** unlike greedy fill (which strands a tiny tail chunk), the
  minimum-N equal slicing spreads the deficit evenly. The former greedy
  force-emit was explicitly replaced by this delegation (`:477-481`).
- **Ablation hook:** Law-2-off = fall back to greedy emit / bubble-up for the
  trailing bin.

### Law 3 — Context anchoring / parent-label injection (`:126-133`, built `:670-672`, budgeted `:758-761`, measured `:732-761`)

- **Measured:** nothing thresholded — unconditional whenever a multi-node chunk
  has a non-empty parent path.
- **Action:** the merged text is prefixed with the parent's last path segment:
  `<parent_label> :\n(title_1):\n<text_1>\n\n(title_2):\n<text_2>` (`:670-672`).
  Single-node bins delegate to `_make_single_chunk`, which keeps the node's own
  breadcrumb but still applies the same two-stage labelling
  (`:655-659` → `:584-636`).
- **Budgeted:** `_merged_tokens` simulates the full labelled format including
  this header, and `shared_budget` deducts it, so multi-node emissions cannot
  overflow (`:376-380`, `:442-444`).
- **Ablation hook:** Law-3-off = emit bare `(title):\n<text>` blocks with no
  parent header (this is exactly the B3-without-breadcrumb baseline's format).

**Output-format consequences of Law 3** (`:135-141`): merged-chunk breadcrumbs
carry the **parent path only** (`"آیین‌نامه > ماده ۱"`, never a
`"بند ۱ + بند ۲"` enumeration — the opposite of HC's underflow breadcrumb,
`hierarchical_chunker.py:378-413`); the per-node titles live inside the text as
flat labelled blocks.

---

## 5. Merge, split, and edge-case rules (complete inventory)

| ID | Rule | Precise condition → action | Lines |
|---|---|---|---|
| EC-1 | Root force-emit | Pending reaches the root (no parent exists) → emit regardless of size, tagged `forced` | `:109-111`, `:240-242`, `:472-510` |
| EC-2 | Overflow force-emit | Absorbing pending children would exceed `node_budget` → children force-emitted (via Law 2 if plural), parent keeps own content only | `:93-97`, `:322-325` |
| EC-5 | No depth cap | Vertical absorption recurses without an artificial depth limit; overflow is the only stop condition | `:99-100` |
| EC-7 | Skip empty parents | Effective text empty after children finalized → node skipped in bin-packing | `:102-104`, `:334-337` |
| EC-8 | Atomic tables | Content has a `\|`-leading line → standalone chunk(s), never merged; split with overlap only if over individual budget | `:106-107`, `:293-309`, `:803-806` |
| M1 | Vertical absorption | Pending children + own content ≤ `node_budget` → merged flat text via `_build_effective_text` (own body, then `(title):\n<child>` blocks), flag set, provenance extended | `:320-330`, `:703-730` |
| M2 | Horizontal pack | `_merged_tokens(bin + next) ≤ shared_budget` → append; bin emitted once ≥ `min` | `:442-461` |
| S1 | Individual overflow | Single effective node > its own `max − breadcrumb` budget → hazm-word sliding-window split with overlap stride `max(1, budget − overlap)` | `:424-440`, `:808-855` |
| S2 | Balanced split | §4 Law 2 | `:516-566` |
| P1 | Provenance | Every emission carries `covered_node_ids` + `covered_node_paths` (self + vertically absorbed descendants + horizontally merged siblings) | `:28-60`, `:677`, `:608`, `:772-801` |

**Two code-derived observations the docstrings get wrong** (recorded here
because this spec is derived from the code):

1. `_make_merged_chunk`'s docstring says single-node bins get "no Law 3 label
   injection" (`:647`), and `_merged_tokens` claims single-node lists need "no
   wrapper … no Law 3 label" (`:735-737`). The code path taken —
   `_make_single_chunk` (`:655-659`) — **unconditionally** prepends the parent
   label when one exists (stage 2, `:621-625`). Single-node chunks therefore
   *do* carry context anchoring; only the breadcrumb differs (own path, not the
   parent path).
2. The same delegation means the bin-pack budget check for single-node bins
   (`eff.tokens`, `:453`) does **not** count the ~2–6 tokens of label wrapper
   that emission will add. Multi-node bins are exact (wrappers simulated,
   `:739-761`); single-node bins can overshoot `max` by the wrapper cost.
   Magnitude is small (a few tokens), but Phase 3.4 should log the share of
   chunks whose `vector_text` exceeds the embedder's `max_length` — the roadmap
   already requires this measurement, and this is one candidate source.

---

## 6. Worked example (hand-trace, exact under a stated token model)

**Token model.** Whitespace-delimited words, one token each — the same
deterministic model the repo's own provenance tests inject
(`tests/test_adaptive_covered_nodes.py:40`; same in
`test_hierarchical_covered_nodes.py:29`). Real runs use `len // 4` or the
embedder tokenizer (§2); only the absolute numbers change, never the rule
firings. Breadcrumb tokens are counted identically
(`hierarchy.py:108-111`; `BREADCRUMB_SEP`, `constants.py:12`).

**Document.** Shape mirrors the real corpus file `taghir_reshteh_dakheli.md`
as seen through `resolved_gold.jsonl` (articles with nested تبصره children:
`ماده ۱`, `ماده ۱ > تبصره ۳`, `ماده ۲`, `ماده ۳ > تبصره ۲`, `ماده ۴`).
Contents are synthetic word counts; structure is real.

**Parameters.** `max = 80`, `min = 30` (test-scale, as in the repo's own
adaptive tests, `test_adaptive_covered_nodes.py:43-52`).

Tree (breadcrumb → body size):

```
آیین‌نامه (root, DOCUMENT, empty — EC-7 candidate)
├── ماده ۱ (SECTION, 40 w; breadcrumb 4 t) ── تبصره ۳ (8→... 5 w; breadcrumb 6 t)
├── ماده ۲ (SECTION, 12 w; breadcrumb 4 t)
├── ماده ۳ (SECTION, 10 w; breadcrumb 4 t) ── تبصره ۲ (6 w; breadcrumb 6 t)
└── ماده ۴ (SECTION, 35 w; breadcrumb 4 t)
```

Shared constant: `node_budget` for every ماده = 80 − 4 = 76.

**Phase 1, post-order (deepest first):**

1. `[تبصره ۳]`: no children; effective = 5 w. Bin-pack: single, 5 < 30, no
   absorbed flag → **pending** `[t3]` (`:418-419`).
2. `ماده ۱`: tentative = 40 + `(تبصره ۳):` (2 t) + 5 = **47 ≤ 76 → absorb**
   (`:321-330`). Effective node: 47 t, `absorbed=True`, covered `[m1, t3]`.
3. `ماده ۲`: no children → effective 12 t, `absorbed=False`, covered `[m2]`.
4. `[تبصره ۲]`: effective 6 w → **pending** `[t2]` (same rule as step 1).
5. `ماده ۳`: tentative = 10 + 2 + 6 = **18 ≤ 76 → absorb**. Effective 18 t,
   `absorbed=True`, covered `[m3, t2]`.
6. `ماده ۴`: effective 35 t, `absorbed=False`, covered `[m4]`.
7. Root: own content empty and children all resolved → **skipped, EC-7**
   (`:336-337`).

**Phase 2, bin-pack over `[m1(47,A), m2(12), m3(18,A), m4(35)]`:**
`parent_path = "آیین‌نامه"`, header 1 t, `shared_budget = 79` (`:395-399`).

| Step | Candidate | `_merged_tokens` | Decision |
|---|---|---|---|
| m1 alone | 47 (single → raw, `:751-752`) | 47 ≤ 79, ≥ 30 | **emit Chunk A** (single-node delegation, `:456-461` → `:655-659`) |
| m2 alone | 12 | 12 ≤ 79, < 30 | hold in bin |
| + m3 | `(ماده ۲):`(2)+12 + `(ماده ۳):`(2)+18 + header(2) = **36** | 36 ≤ 79, ≥ 30 | **emit Chunk B** (multi-node merge) |
| m4 alone | 35 | 35 ≤ 79, ≥ 30 | **emit Chunk C** |
| flush | bin empty | — | nothing; no pending reaches root, **EC-1 not triggered** |

**Emitted chunks (document order):**

- **Chunk A** — single, `hierarchy_path = "آیین‌نامه > ماده ۱"`,
  text = `آیین‌نامه :\n(ماده ۱):\n<40 w>\n\n(تبصره ۳):\n<5 w>`
  (stages 1+2, `:615-625`), `covered = [m1, t3]` — vertical absorption made visible.
- **Chunk B** — merged (`merged_count = 2`, `merged_titles = [ماده ۲, ماده ۳]`),
  `hierarchy_path = "آیین‌نامه"` (parent only, `:662`),
  text = `آیین‌نامه :\n(ماده ۲):\n<12 w>\n\n(ماده ۳):\n<10 w>\n\n(تبصره ۲):\n<6 w>`,
  `covered = [m2, m3, t2]` — horizontal merge × vertical absorption combined.
- **Chunk C** — single, `covered = [m4]`.

Every content node is covered exactly once; the empty root never appears
(partition invariant). Total: **3 chunks**.

**Law 1 / Law 2 vignette** (same parameters; parent P empty, children X = 4 own
words + absorbed 6-word child → effective 4+2+6 = 12 t, `absorbed=True`; Y = 6
words): bin-pack tentative = 1+12+1+6+header 2 = **22 < 30** → trailing bin.
X carries the absorbed flag → **Law 1 blocks bubble-up** (`:412`) →
**Law 2**: N=1 slice `[X,Y]` fits (22 ≤ 79) → single chunk emitted below `min`,
tagged `balanced_split: True`. Without Law 1, `[X,Y]` would have bubbled to P
and smeared into whatever P's siblings contain; without Law 2, a greedy
emitter would strand Y as a 6-token tail chunk.

**What HC (pre-order) does on the same tree** (illustrative `min = 30`):
`ماده ۱` (40) own chunk; recurse → `تبصره ۳` (5, sole child, no later siblings)
emitted alone below `min`; `ماده ۲` (12) underflows forward into `ماده ۳`
(12+10 = 22 < 30) and then `ماده ۴` (22+35 = 57 ≥ 30) — one chunk spanning
three articles with plain `"\n"`-joined text and a `"ماده ۲ + ماده ۳ + ماده ۴"`
breadcrumb (`hierarchical_chunker.py:237-263`, `:378-413`); then `ماده ۳`'s
child `تبصره ۲` emitted alone (6 t) and `ماده ۴`'s body already consumed.
Result: **4 chunks**, including two unlabelled sub-`min` fragments and one
heterogeneous triple-merge whose 35-word article dominates two small ones.
The contrast is structural, not parametric: pre-order greedy-forward merging
cannot absorb children into parents and cannot see the whole sibling group
before deciding.

---

## 7. What this does that a header-splitter + size cap does not

"Header-splitter + size cap" = B3 in the roadmap: split on the 8 header levels,
cap each section with a recursive splitter. The table is **not** empty, but two
rows are honest partial overlaps (marked ◐).

| # | Behaviour | AHC mechanism | Header-splitter + size cap |
|---|---|---|---|
| 1 | Small leaf sections are never emitted in isolation | `min` floor with pending/absorb-or-merge guarantee (§3–§5; EC-1 last resort) | ✗ — one-line sections become one-line chunks, or are glued only when a *ceiling* is hit, with no floor semantics |
| 2 | Cross-depth (vertical) merging with provenance | M1 absorption + `covered` trail (`:28-60`, `:329-330`) | ✗ — sections stay at their own level; a cap-split never moves child text into the parent |
| 3 | Absorbed content cannot cascade across sections | Law 1 (`:412-417`) | ✗ — no such concept; recursive capping has no memory of what already merged |
| 4 | No tiny-tail chunks | Law 2 minimum-N balanced slicing (`:549-564`) | ✗ — greedy capping strands a trailing fragment (the standard "last chunk is 3 tokens" pathology) |
| 5 | Tables never sliced mid-row | EC-8 atomicity (`:293-309`) | ✗ — a size cap cuts tables mid-row (FS documents this as accepted damage, `fixed_size_chunker.py:94-97`); HC likewise never splits tables (`hierarchical_chunker.py:40-42`) but AHC additionally overlap-splits only over budget |
| 6 | Parent context inside the embedded text | Law 3 header, budget-exact (`:670-672`, `:758-761`) | ◐ — the B3 **with-breadcrumb** variant replicates this; the without-breadcrumb variant does not (hence the roadmap runs both) |
| 7 | Persian word-safe splitting | hazm word boundaries + embedder-tokenizer costs (§2) | ◐ — true only if the recursive cap is given the embedder's tokenizer (roadmap mandates this); with default character length it splits Persian mid-word and miscounts against the model budget |
| 8 | Node→chunk mapping free for scoring | `covered_node_ids` manifest, identical across AHC/HC/FS (`:772-801`) | ✗ — external splitters need span-to-node remapping with a ≥ 99% character-coverage gate (roadmap §3.2) |
| 9 | Breadcrumb-deducted budgets | `node_budget` / `shared_budget` (§2) | ✗ — a plain cap applies one ceiling to raw text; breadcrumb + content can silently exceed the embedder limit (roadmap §3.4 logs exactly this) |

**Thin-spot statement (required by the roadmap).** Rows 6–7 show the honest
residue: a well-configured B3 (tokenizer-aware cap + breadcrumb prefix)
approximates Laws 3 + size discipline, and HC already owns rows 5 (partially),
8, and 9. If the Phase 3.5 test comparison finds no separation between AHC and
B3-with-breadcrumb, the defensible claim shrinks to rows 1–4 — the bottom-up
floor guarantee with Laws 1–2 — and the thesis must say so (decision gate §3.6).
The Law ablation (§3.3) is designed to isolate exactly this residue: Laws 1–2
are the only mechanisms with no header-splitter analogue.

---

## 8. Parameter surface for the Phase 3.4 sweep (read off the code, not chosen here)

- `max_chunk_tokens` — hard ceiling; production value is `model_max_length − 2`
  (`:160-164`). Sweep set {256, 384, 512, 768} per roadmap §3.4.
- Floor: `min_fill_ratio` × max capped by `min_cap` (auto) or `min_chunk_tokens`
  (manual) — the floor is what Laws 1–2 pivot on, so it is the primary AHC
  sweep dimension, not overlap.
- `overlap_tokens` / `overlap_ratio` — affects **only** the S1/EC-8 overflow
  path (§2); sweeping it for AHC measures almost nothing by construction.
  Sweep overlap on B1/B2 instead, as the roadmap specifies.
- Fixed for honesty: normalizer, embedder (`bge-m3`), hybrid retriever, reranker
  (`bge-reranker-v2-m3`) — only the chunker changes (roadmap §3.2).

---

## 9. Reproducibility notes

- Determinism: given the same tree, token estimator, and YAML, the algorithm is
  fully deterministic (no randomness, no tie-breaking by hash). Same inputs →
  same chunks.
- The worked example above can be replayed without hazm or a GPU by injecting
  the whitespace token model and bypassing `__init__`, exactly as the repo's
  own tests do (`tests/test_adaptive_covered_nodes.py:43-52`).
- Line references in this spec pin revision-sensitive claims; re-verify them
  against the file if the implementation moves before the thesis freeze.
