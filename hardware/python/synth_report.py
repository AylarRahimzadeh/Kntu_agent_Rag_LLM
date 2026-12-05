"""Collect the Vivado out-of-context reports into a compact summary.

Usage:
    python synth_report.py --run-dir data/synth/p19.0

The script reads ``utilization_route.rpt``, ``timing_route.rpt`` and
``power_route.rpt`` from the run directory and writes ``summary.json`` and
``summary.md`` next to them.  It deliberately extracts only the values that
are quoted in the thesis; the raw reports remain the source of truth.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


def _first(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text)
    return match.group(1) if match else None


def _number(pattern: str, text: str, cast=float):
    value = _first(pattern, text)
    return cast(value) if value is not None else None


def parse_utilization(text: str) -> dict[str, int | None]:
    return {
        "lut": _number(r"\|\s*Slice LUTs\s*\|\s*(\d+)\s*\|", text, int),
        "ff": _number(r"\|\s*Slice Registers\s*\|\s*(\d+)\s*\|", text, int),
        "dsp": _number(r"\|\s*DSPs\s*\|\s*(\d+)\s*\|", text, int),
        "bram": _number(r"\|\s*Block RAM Tile\s*\|\s*(\d+)\s*\|", text, int),
    }


def parse_timing(text: str) -> dict[str, object]:
    match = re.search(r"Slack \((MET|VIOLATED)\)\s*:\s*([-\d.]+)ns", text)
    if not match:
        return {}
    status, slack = match.group(1), float(match.group(2))
    head = text[match.start(): match.start() + 8000]
    return {
        "status": status,
        "slack_ns": slack,
        "hold_slack_ns": _number(
            r"clk\s+[-\d.]+\s+[-\d.]+\s+\d+\s+\d+\s+([-\d.]+)", text
        ),
        "source": _first(r"Source:\s+(\S+)", head),
        "destination": _first(r"Destination:\s+(\S+)", head),
        "requirement_ns": _number(r"Requirement:\s+([\d.]+)ns", head),
        "data_path_ns": _number(r"Data Path Delay:\s+([\d.]+)ns", head),
        "logic_levels": _number(r"Logic Levels:\s+(\d+)", head, int),
    }


def parse_power(text: str) -> dict[str, object]:
    return {
        "total_w": _number(r"Total On-Chip Power \(W\)\s*\|\s*([\d.]+)", text),
        "dynamic_w": _number(r"Dynamic \(W\)\s*\|\s*([\d.]+)", text),
        "static_w": _number(r"Device Static \(W\)\s*\|\s*([\d.]+)", text),
        "confidence": _first(r"Confidence Level\s*\|\s*(\w+)", text),
    }


def build_summary(run_dir: Path) -> dict[str, object]:
    util = parse_utilization((run_dir / "utilization_route.rpt").read_text(encoding="utf-8", errors="replace"))
    timing = parse_timing((run_dir / "timing_route.rpt").read_text(encoding="utf-8", errors="replace"))
    power = parse_power((run_dir / "power_route.rpt").read_text(encoding="utf-8", errors="replace"))

    period = timing.get("requirement_ns")
    slack = timing.get("slack_ns")
    signed_off_mhz = (1000.0 / period) if period else None
    fmax_est_mhz = (
        1000.0 / (period - slack)
        if period is not None and slack is not None and (period - slack) > 0
        else None
    )

    return {
        "design": "text_frontend",
        "part": "xc7a35tcsg324-1",
        "tool": "Vivado 2019.1",
        "run_dir": run_dir.as_posix(),
        "clock": {
            "period_ns": period,
            "signed_off_mhz": signed_off_mhz,
            "wns_ns": slack,
            "whs_ns": timing.get("hold_slack_ns"),
            "status": timing.get("status"),
            "fmax_estimate_mhz": fmax_est_mhz,
        },
        "area": {k: util.get(k) for k in ("lut", "ff", "dsp", "bram")},
        "power": {
            "total_w": power.get("total_w"),
            "dynamic_w": power.get("dynamic_w"),
            "static_w": power.get("static_w"),
            "confidence": power.get("confidence"),
            "method": "vectorless",
        },
        "critical_path": {
            "source": timing.get("source"),
            "destination": timing.get("destination"),
            "data_path_ns": timing.get("data_path_ns"),
            "logic_levels": timing.get("logic_levels"),
        },
        "notes": [
            "Out-of-context synthesis + opt/place/route on xc7a35tcsg324-1.",
            "HD.CLK_SRC was set to BUFGCTRL_X0Y0 so clock skew is estimated.",
            "The FNV-1a prime multiply was strength-reduced to a shift-add tree (no DSP).",
            "Fmax_estimate_mhz extrapolates the signed-off period by the positive slack.",
            "Power is a vectorless estimate (no SAIF); confidence is reported by Vivado.",
        ],
    }


def render_markdown(summary: dict[str, object]) -> str:
    clock = summary["clock"]
    area = summary["area"]
    power = summary["power"]
    path = summary["critical_path"]
    period = clock["period_ns"]
    signed = clock["signed_off_mhz"]
    fmax = clock["fmax_estimate_mhz"]

    return f"""# گزارش سنتز و پیاده‌سازی — `text_frontend`

**ابزار:** {summary['tool']} — **قطعه:** `{summary['part']}` — **جریان:** OOC synthesis + opt/place/route

## زمان‌بندی

| پارامتر | مقدار |
|---|---|
| دورهٔ ساعت مقیدشده | {period:.3f} ns ({signed:.2f} MHz) |
| WNS | {clock['wns_ns']:+.3f} ns ({clock['status']}) |
| WHS | {clock['whs_ns']:+.3f} ns |
| Fmax تخمینی | {fmax:.2f} MHz |
| مسیر بحرانی | `{path['source']}` → `{path['destination']}` |
| تأخیر مسیر | {path['data_path_ns']:.3f} ns |
| سطوح منطقی | {path['logic_levels']} |

## منابع

| منبع | مصرف | سهم از دستگاه |
|---|---|---|
| LUT | {area['lut']} | {area['lut'] / 20800 * 100:.2f}% |
| Flip-Flop | {area['ff']} | {area['ff'] / 41600 * 100:.2f}% |
| DSP48E1 | {area['dsp']} | {area['dsp'] / 90 * 100:.2f}% |
| Block RAM | {area['bram']} | {area['bram'] / 50 * 100:.2f}% |

## توان

| پارامتر | مقدار |
|---|---|
| توان کل | {power['total_w']:.3f} W |
| توان دینامیک | {power['dynamic_w']:.3f} W |
| توان استاتیک | {power['static_w']:.3f} W |
| روش | {power['method']} |
| سطح اطمینان | {power['confidence']} |

## نکات

- Fmax تخمینی از رابطهٔ `1 / (period - WNS)` به‌دست آمده و باید به‌عنوان
  «تخمین post-route» گزارش شود، نه یک عدد قطعی.
- توان بدون فایل فعالیت (SAIF) محاسبه شده؛ بنابراین توان دینامیک واقعی
  با بار کاری پیکره می‌تواند بیشتر باشد.
- مسیر بحرانی، گام هش PHT-64 است: پس از تجزیهٔ `prime` به جمع شیفت‌ها،
  یک درخت جمع ۶۴ بیتی جای ضرب ۶۴×۶۴ را گرفته و DSPها حذف شده‌اند.
  برای Fmax بالاتر، می‌توان همین گام را دو مرحله‌ای کرد.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--run-dir",
        type=Path,
        default=Path("data/synth/p19.0"),
        help="directory containing the Vivado post-route reports",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="output directory (defaults to --run-dir)",
    )
    args = parser.parse_args()

    run_dir = args.run_dir
    out_dir = args.out_dir or run_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = build_summary(run_dir)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "summary.md").write_text(render_markdown(summary), encoding="utf-8")

    clock = summary["clock"]
    print(
        f"{summary['design']} @ {summary['part']}: "
        f"LUT={summary['area']['lut']} FF={summary['area']['ff']} "
        f"DSP={summary['area']['dsp']} BRAM={summary['area']['bram']} | "
        f"WNS={clock['wns_ns']:+.3f} ns, "
        f"Fmax~{clock['fmax_estimate_mhz']:.1f} MHz | "
        f"power={summary['power']['total_w']:.3f} W"
    )
    print(f"wrote {out_dir / 'summary.json'}")
    print(f"wrote {out_dir / 'summary.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
