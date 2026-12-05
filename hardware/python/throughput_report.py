"""Summarise the measured front-end throughput from the xsim runs.

The runner stores one ``cycles`` value per vector (active cycles from the first
input byte to ``done``).  This script converts those cycle counts into MB/s and
tokens/s at the signed-off 13 ns clock (76.92 MHz).

Usage:
    python throughput_report.py
    python throughput_report.py --period-ns 13.0 --results data/frontend_results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def _mbps(byte_count: int, cycles: int, period_ns: float) -> float:
    seconds = cycles * period_ns * 1e-9
    return (byte_count / seconds / 1e6) if seconds > 0 else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=Path("data/frontend_results.json"),
        help="front-end runner results",
    )
    parser.add_argument(
        "--period-ns",
        type=float,
        default=13.0,
        help="signed-off clock period in ns (default: 13.0)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data"),
        help="output directory for throughput.json/.md",
    )
    args = parser.parse_args()

    data = json.loads(args.results.read_text(encoding="utf-8-sig"))
    results = data.get("results", [])

    corpus = [
        row
        for row in results
        if row.get("kind") == "corpus" and int(row.get("cycles", -1)) > 0
    ]
    if not corpus:
        print("no corpus rows with cycle counts found")
        return 2

    total_bytes = sum(int(row["bytes"]) for row in corpus)
    total_tokens = sum(int(row["tokens"]) for row in corpus)
    total_cycles = sum(int(row["cycles"]) for row in corpus)
    seconds = total_cycles * args.period_ns * 1e-9

    aggregate = {
        "clock_period_ns": args.period_ns,
        "clock_mhz": 1000.0 / args.period_ns,
        "documents": len(corpus),
        "bytes": total_bytes,
        "tokens": total_tokens,
        "cycles": total_cycles,
        "seconds": seconds,
        "mb_per_s": total_bytes / seconds / 1e6,
        "tokens_per_s": total_tokens / seconds,
        "cycles_per_byte": total_cycles / total_bytes,
        "peak_mb_per_s": 1000.0 / args.period_ns,
    }
    aggregate["efficiency_percent"] = (
        100.0 * aggregate["mb_per_s"] / aggregate["peak_mb_per_s"]
    )

    per_document = []
    for row in sorted(corpus, key=lambda item: int(item["bytes"]), reverse=True):
        cycles = int(row["cycles"])
        per_document.append(
            {
                "vector": row["vector"],
                "bytes": int(row["bytes"]),
                "tokens": int(row["tokens"]),
                "cycles": cycles,
                "cycles_per_byte": cycles / int(row["bytes"]),
                "mb_per_s": _mbps(int(row["bytes"]), cycles, args.period_ns),
            }
        )

    output = {
        "source": args.results.as_posix(),
        "aggregate": aggregate,
        "per_document": per_document,
        "notes": [
            "Cycles are measured from the first input byte to done with out_ready=1.",
            "The aggregate is the sum of the 22 separate document simulations.",
            "MB is 1e6 bytes; peak assumes one input byte per clock cycle.",
        ],
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "throughput.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# اندازه‌گیری Throughput واقعی — `text_frontend`",
        "",
        f"**ساعت:** {args.period_ns:.3f} ns ({1000.0 / args.period_ns:.2f} MHz) — "
        "**پیکره:** ۲۲ سند کانونی — **out_ready:** همیشه ۱",
        "",
        "## جمع کل",
        "",
        "| پارامتر | مقدار |",
        "|---|---|",
        f"| بایت پردازش‌شده | {total_bytes:,} |",
        f"| توکن تولیدشده | {total_tokens:,} |",
        f"| چرخهٔ فعال | {total_cycles:,} |",
        f"| زمان مؤثر | {seconds * 1e3:.3f} ms |",
        f"| Throughput | **{aggregate['mb_per_s']:.2f} MB/s** |",
        f"| نرخ توکن | **{aggregate['tokens_per_s'] / 1e6:.3f} M token/s** |",
        f"| چرخه به ازای بایت | {aggregate['cycles_per_byte']:.3f} |",
        f"| سقف نظری (۱ بایت/چرخه) | {aggregate['peak_mb_per_s']:.2f} MB/s |",
        f"| بازدهی نسبت به سقف | {aggregate['efficiency_percent']:.1f}% |",
        "",
        "## به تفکیک سند",
        "",
        "| سند | بایت | توکن | چرخه | MB/s |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in per_document:
        lines.append(
            f"| `{row['vector']}` | {row['bytes']:,} | {row['tokens']:,} | "
            f"{row['cycles']:,} | {row['mb_per_s']:.2f} |"
        )

    lines += [
        "",
        "## نکات",
        "",
        "- چرخه‌ها از اولین بایت ورودی تا بالا رفتن `done` اندازه‌گیری شده‌اند؛",
        "  reset و انتظار GSR در این عدد نیستند.",
        "- پیکره به‌صورت ۲۲ اجرای مستقل پردازش شده و جمع آن‌ها به‌عنوان",
        "  throughput کل گزارش شده است.",
        "- سقف نظری یک بایت در هر چرخه است؛ فاصلهٔ بازدهی عمدتاً از bubbleهای",
        "  flush توکن و replay توالی‌های نامعتبر می‌آید.",
        "",
    ]
    (args.out_dir / "throughput.md").write_text("\n".join(lines), encoding="utf-8")

    print(
        f"{aggregate['documents']} docs, {total_bytes:,} bytes, {total_tokens:,} tokens, "
        f"{total_cycles:,} cycles -> {aggregate['mb_per_s']:.2f} MB/s, "
        f"{aggregate['tokens_per_s'] / 1e6:.3f} M token/s "
        f"({aggregate['efficiency_percent']:.1f}% of 1 byte/cycle)"
    )
    print(f"wrote {args.out_dir / 'throughput.json'}")
    print(f"wrote {args.out_dir / 'throughput.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
