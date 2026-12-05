"""evaluation/inspect_mapping.py — audit the gold → node_id mapping.

After :func:`evaluation.node_resolver.NodeResolver.export_resolved` writes
``resolved_gold.jsonl`` (each ``relevant`` pair enriched with a ``node_id``),
this module lets a human confirm the mapping is actually right.  It does two
complementary jobs:

1. **Consistency check (machine).**  Re-resolve every pair with the *current*
   :class:`NodeResolver` and confirm it reproduces the ``node_id`` already
   stored in the file.  Any drift — stale ``resolved_gold`` vs. changed code or
   documents, or a stored ``node_id`` that no longer exists in the tree — is
   reported.  This is a regression guard, not a substitute for human eyes.

2. **Human review (printout).**  For a random (or filtered) sample, print the
   question, the gold node-path, and the *actual* tree node it maps to — full
   breadcrumb, title, and a content snippet — side by side.  The one thing
   formal matching cannot guarantee is *semantic* correctness (does this node
   really answer this question?); that is what a human verifies here.

Why the two sides look different
--------------------------------
The gold side is stored **verbatim** (human-authored, never normalised); the
tree side is **normalised** (the ingestion pipeline normalises in place).  So
trailing dots, digit forms, and Arabic/Persian variants legitimately differ
between ``gold`` and ``title`` — the resolver's transient canonical match-key
bridges them.  Such differences are expected and are *not* errors.

Usage — CLI::

    python evaluation/inspect_mapping.py --docs <DIR> [--resolved <FILE>]
        [--n 8] [--seed 42] [--via label] [--category multi_hop] [--all]
        [--no-check]

Usage — notebook / Kaggle::

    from evaluation.inspect_mapping import Inspector
    insp = Inspector.from_paths(docs_dir, resolved_path)  # builds trees + resolver
    insp.consistency_check()                  # machine check
    insp.review(n=8, seed=42)                 # per-node spot-check (flattened)
    insp.review(via="label")                  # focus the riskier label-matched ones
    insp.review_records(multi_hop_only=True,  # group by question — all nodes of a
                        show_all=True)        # multi-hop shown together
"""
from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Union

from core.models.hierarchy import LegalNode
from evaluation.node_resolver import NodeResolver

DEFAULT_RESOLVED = "evaluation/dataset/resolved_gold.jsonl"
_RULE = "=" * 95


def _walk(node: LegalNode) -> Iterable[LegalNode]:
    """Pre-order traversal yielding every node in the subtree."""
    yield node
    for child in node.children:
        yield from _walk(child)


@dataclass
class Inspector:
    """Holds the rebuilt trees + resolver + the resolved-gold records.

    Construct via :meth:`from_paths` (rebuilds trees from the source ``.md``
    files), or directly with the three fields for testing.
    """

    node_by_id: dict[str, LegalNode]   # node_id → live LegalNode (all docs)
    resolver: NodeResolver             # same resolver used to write the file
    records: list[dict]                # resolved_gold.jsonl records

    # -- construction ---------------------------------------------------

    @classmethod
    def from_paths(
        cls,
        docs_dir: Union[str, Path],
        resolved_path: Union[str, Path] = DEFAULT_RESOLVED,
        pipeline=None,
    ) -> "Inspector":
        """Rebuild trees from ``docs_dir`` and load ``resolved_path``.

        Args:
            docs_dir: Directory of the source ``.md`` files (indexed under their
                filename, which is the gold ``doc`` value).
            resolved_path: The ``resolved_gold.jsonl`` produced by
                ``export_resolved``.
            pipeline: An ``IngestionPipeline`` (constructed if ``None``).  Token
                counts are irrelevant here, so the default config is fine.
        """
        docs_dir = Path(docs_dir)
        if pipeline is None:
            from modules.ingestion.ingestion_pipeline import IngestionPipeline
            pipeline = IngestionPipeline()

        md_files = sorted(docs_dir.glob("*.md")) or sorted(docs_dir.rglob("*.md"))
        if not md_files:
            raise FileNotFoundError(f"no .md files found under {docs_dir}")

        node_by_id: dict[str, LegalNode] = {}
        resolver = NodeResolver(normalizer=pipeline.normalize_text)
        for md in md_files:
            tree = pipeline.run(md.read_text(encoding="utf-8"))
            resolver.add_tree(md.name, tree)          # key = "x.md" == gold 'doc'
            for node in _walk(tree.root):
                node_by_id[node.node_id] = node

        records = [
            json.loads(line)
            for line in Path(resolved_path).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return cls(node_by_id=node_by_id, resolver=resolver, records=records)

    # -- selection ------------------------------------------------------

    def pairs(
        self, *, via: Optional[str] = None, category: Optional[str] = None
    ) -> list[tuple[dict, dict]]:
        """Flatten records into ``(record, relevant_pair)`` tuples.

        ``negative`` records (empty ``relevant``) contribute nothing.  Optional
        filters: ``via`` (``"title"`` / ``"label"``) and ``category``.
        """
        out: list[tuple[dict, dict]] = []
        for record in self.records:
            if category is not None and record.get("category") != category:
                continue
            for pair in record.get("relevant", []):
                if via is not None and pair.get("resolve_via") != via:
                    continue
                out.append((record, pair))
        return out

    # -- job 1: consistency check --------------------------------------

    def consistency_check(self) -> list[tuple[dict, dict, object]]:
        """Re-resolve every pair and report any drift from the stored mapping.

        Returns the list of mismatching ``(record, pair, fresh_resolution)``.
        Also warns about any stored ``node_id`` that is absent from the trees.
        """
        all_pairs = self.pairs()
        mismatches = []
        for record, pair in all_pairs:
            fresh = self.resolver.resolve(pair["doc"], pair["node"])
            if (fresh.node_id != pair.get("node_id")
                    or fresh.status != pair.get("resolve_status")):
                mismatches.append((record, pair, fresh))

        ok = len(all_pairs) - len(mismatches)
        print(f"consistency: {ok}/{len(all_pairs)} pairs reproduce the stored "
              f"node_id with the current resolver")
        for record, pair, fresh in mismatches:
            print(f"  ✗ {record.get('id')}  {pair['doc']} :: {pair['node']}")
            print(f"      stored: {pair.get('resolve_status')}  {pair.get('node_id')}")
            print(f"      now   : {fresh.status}  {fresh.node_id}")

        for record, pair in all_pairs:
            nid = pair.get("node_id")
            if nid is not None and nid not in self.node_by_id:
                print(f"  ⚠ {record.get('id')}: stored node_id not in any tree: {nid}")
        return mismatches

    # -- job 2: human-review printout ----------------------------------

    def review(
        self,
        *,
        n: int = 8,
        seed: int = 42,
        via: Optional[str] = None,
        category: Optional[str] = None,
        show_all: bool = False,
        content_chars: int = 260,
    ) -> list[tuple[dict, dict]]:
        """Print question + gold path + the actual tree node for a sample.

        Args:
            n: Sample size (ignored when ``show_all``).
            seed: RNG seed, so a review is reproducible / shareable.
            via, category: Restrict the pool (e.g. ``via="label"`` to scrutinise
                the riskier label-matched pairs).
            show_all: Print every (filtered) pair instead of sampling.
            content_chars: How many characters of node content to show.

        Returns the sample actually shown.
        """
        pool = self.pairs(via=via, category=category)
        if show_all:
            sample = pool
        else:
            sample = random.Random(seed).sample(pool, min(n, len(pool)))

        for i, (record, pair) in enumerate(sample, 1):
            node = self.node_by_id.get(pair.get("node_id"))
            print(_RULE)
            print(f"[{i}] {record.get('id')}  ({record.get('category', '?')})  "
                  f"via={pair.get('resolve_via')}  status={pair.get('resolve_status')}")
            print(f"  question : {record.get('question', '')}")
            print(f"  gold     : {pair['doc']}  ::  {pair['node']}")
            print(f"  node_id  : {pair.get('node_id')}")
            if node is None:
                print("  ⚠ node_id not found in tree (unresolved, or stale file)")
                continue
            print(f"  tree path: {node.breadcrumb_path}")
            print(f"  title    : {node.title}")
            snippet = (node.content or "").strip().replace("\n", " ")
            ellipsis = "…" if len(snippet) > content_chars else ""
            print(f"  content  : {snippet[:content_chars]}{ellipsis}")
        print(_RULE)
        print(f"shown {len(sample)} pair(s)"
              + (f" (filter via={via})" if via else "")
              + (f" (filter category={category})" if category else ""))
        return sample

    # -- job 2b: record-grouped review (best for multi-hop) -------------

    def records_with_relevant(
        self, *, category: Optional[str] = None, multi_hop_only: bool = False
    ) -> list[dict]:
        """Records that have ≥1 relevant pair, optionally filtered.

        ``multi_hop_only`` keeps only questions whose answer is spread over two
        or more nodes (``len(relevant) >= 2``) — exactly the ones a per-pair
        view fragments and makes hard to judge.
        """
        out: list[dict] = []
        for record in self.records:
            relevant = record.get("relevant", [])
            if not relevant:
                continue
            if category is not None and record.get("category") != category:
                continue
            if multi_hop_only and len(relevant) < 2:
                continue
            out.append(record)
        return out

    def review_records(
        self,
        *,
        n: int = 8,
        seed: int = 42,
        category: Optional[str] = None,
        multi_hop_only: bool = False,
        show_all: bool = False,
        content_chars: int = 220,
    ) -> list[dict]:
        """Print each question once with **all** its relevant nodes together.

        Unlike :meth:`review` (which flattens to one node per block), this groups
        by question so a multi-hop question's nodes are shown side by side, under
        the question and its reference answer — letting a human judge whether the
        *union* of the mapped nodes actually covers the answer.

        Returns the sample of records actually shown.
        """
        pool = self.records_with_relevant(
            category=category, multi_hop_only=multi_hop_only)
        if show_all:
            sample = pool
        else:
            sample = random.Random(seed).sample(pool, min(n, len(pool)))

        for i, record in enumerate(sample, 1):
            relevant = record.get("relevant", [])
            print(_RULE)
            print(f"[{i}] {record.get('id')}  ({record.get('category', '?')})  "
                  f"— {len(relevant)} relevant node(s)")
            print(f"  question : {record.get('question', '')}")
            answer = (record.get("ground_truth_answer") or "").strip().replace("\n", " ")
            if answer:
                a_ell = "…" if len(answer) > content_chars else ""
                print(f"  answer   : {answer[:content_chars]}{a_ell}")
            for j, pair in enumerate(relevant, 1):
                node = self.node_by_id.get(pair.get("node_id"))
                print(f"  --- node {j}/{len(relevant)} ---  "
                      f"via={pair.get('resolve_via')}  status={pair.get('resolve_status')}")
                print(f"    gold     : {pair['doc']}  ::  {pair['node']}")
                print(f"    node_id  : {pair.get('node_id')}")
                if node is None:
                    print("    ⚠ node_id not found in tree (unresolved, or stale file)")
                    continue
                print(f"    tree path: {node.breadcrumb_path}")
                print(f"    title    : {node.title}")
                snippet = (node.content or "").strip().replace("\n", " ")
                ellipsis = "…" if len(snippet) > content_chars else ""
                print(f"    content  : {snippet[:content_chars]}{ellipsis}")
        print(_RULE)
        print(f"shown {len(sample)} question(s)"
              + (" (multi-hop only)" if multi_hop_only else "")
              + (f" (category={category})" if category else ""))
        return sample


def main(argv: Optional[list[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Audit the gold → node_id mapping.")
    ap.add_argument("--docs", required=True,
                    help="directory of the source .md files")
    ap.add_argument("--resolved", default=DEFAULT_RESOLVED,
                    help=f"resolved_gold.jsonl (default: {DEFAULT_RESOLVED})")
    ap.add_argument("--n", type=int, default=8, help="sample size for review")
    ap.add_argument("--seed", type=int, default=42, help="RNG seed (reproducible)")
    ap.add_argument("--via", default=None, help="filter: title | label")
    ap.add_argument("--category", default=None, help="filter by gold category")
    ap.add_argument("--all", action="store_true", help="show all, no sampling")
    ap.add_argument("--by-question", action="store_true",
                    help="group output by question (all relevant nodes together)")
    ap.add_argument("--multi-hop", action="store_true",
                    help="only questions with >=2 relevant nodes (implies --by-question)")
    ap.add_argument("--no-check", action="store_true",
                    help="skip the consistency check")
    args = ap.parse_args(argv)

    insp = Inspector.from_paths(args.docs, args.resolved)
    if not args.no_check:
        insp.consistency_check()
        print()
    if args.by_question or args.multi_hop:
        insp.review_records(n=args.n, seed=args.seed, category=args.category,
                            multi_hop_only=args.multi_hop, show_all=args.all)
    else:
        insp.review(n=args.n, seed=args.seed, via=args.via,
                    category=args.category, show_all=args.all)


if __name__ == "__main__":
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    main()
