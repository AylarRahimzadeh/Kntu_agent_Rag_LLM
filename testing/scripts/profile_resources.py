"""Resource profiler for the chat backend (no third-party deps).

Runs a closed-loop HTTP load against POST /api/chat/query while sampling the
backend process' CPU time and memory through the Windows API. The goal is to
turn "req/s" into "how many cores and how many GB does one request cost", so
server sizing can be derived from the existing JMeter/load results.

Usage:
    python testing/scripts/profile_resources.py --pid 1234 --mode mock \
        --levels 1,5,10,25 --duration 20

Output: JSON under testing/reports/resources_<timestamp>/ and a console table.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import math
import os
import statistics
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

# ---------------------------------------------------------------------------
# Windows process counters
# ---------------------------------------------------------------------------

if os.name == "nt":
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _psapi = ctypes.WinDLL("psapi", use_last_error=True)

    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_VM_READ = 0x0010

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    def _ft_to_seconds(ft: FILETIME) -> float:
        return ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7

    def sample_process(pid: int) -> Optional[Dict[str, float]]:
        handle = _kernel32.OpenProcess(
            PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid
        )
        if not handle:
            return None
        try:
            creation, exit_t, kernel_t, user_t = (
                FILETIME(), FILETIME(), FILETIME(), FILETIME()
            )
            ok = _kernel32.GetProcessTimes(
                handle,
                ctypes.byref(creation),
                ctypes.byref(exit_t),
                ctypes.byref(kernel_t),
                ctypes.byref(user_t),
            )
            if not ok:
                return None
            counters = PROCESS_MEMORY_COUNTERS_EX()
            counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS_EX)
            _psapi.GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb
            )
            return {
                "cpu_s": _ft_to_seconds(kernel_t) + _ft_to_seconds(user_t),
                "ws_mb": counters.WorkingSetSize / 1024 / 1024,
                "peak_ws_mb": counters.PeakWorkingSetSize / 1024 / 1024,
                "private_mb": counters.PrivateUsage / 1024 / 1024,
                "at": time.time(),
            }
        finally:
            _kernel32.CloseHandle(handle)

else:  # pragma: no cover - the project targets Windows for these tests

    def sample_process(pid: int) -> Optional[Dict[str, float]]:
        return None


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (p / 100.0)
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


async def _worker(
    client: httpx.AsyncClient,
    base_url: str,
    username: str,
    deadline: float,
    stats: Dict[str, Any],
    lock: asyncio.Lock,
) -> None:
    session_id: Optional[int] = None
    while time.perf_counter() < deadline:
        payload: Dict[str, Any] = {
            "question": "شرایط مهمانی و اسکان دانشجویان چگونه است؟",
            "agent_mode": "rag",
        }
        if session_id:
            payload["session_id"] = session_id
        started = time.perf_counter()
        try:
            resp = await client.post(
                f"{base_url}/api/chat/query",
                json=payload,
                headers={"X-Demo-User": username},
            )
            elapsed = time.perf_counter() - started
            body: Dict[str, Any] = {}
            try:
                body = resp.json()
            except Exception:  # noqa: BLE001
                pass
            if not session_id and isinstance(body.get("session_id"), int):
                session_id = body["session_id"]
            answer = body.get("answer") or ""
            offline = ("در دسترس نیست" in answer) or ("تولید پاسخ" in answer and "در دسترس" in answer)
            ok = (
                resp.status_code == 200
                and bool(answer)
                and body.get("mock") is False
                and not offline
                if stats.get("require_real")
                else resp.status_code == 200 and bool(answer)
            )
            async with lock:
                stats["latencies"].append(elapsed)
                stats["requests"] += 1
                if resp.status_code != 200:
                    key = "http_%d" % resp.status_code
                    stats[key] = stats.get(key, 0) + 1
                if offline:
                    stats["offline"] += 1
                if not ok:
                    stats["invalid"] += 1
                if body.get("mock"):
                    stats["mock"] += 1
        except Exception as exc:  # noqa: BLE001
            async with lock:
                stats["errors"] += 1
                stats["last_error"] = f"{type(exc).__name__}: {exc}"


async def run_level(
    base_url: str,
    concurrency: int,
    duration: float,
    pid: int,
    username: str,
    require_real: bool,
) -> Dict[str, Any]:
    limits = httpx.Limits(
        max_connections=concurrency + 5, max_keepalive_connections=concurrency + 5
    )
    timeout = httpx.Timeout(180.0, connect=30.0)
    stats: Dict[str, Any] = {
        "latencies": [],
        "requests": 0,
        "errors": 0,
        "invalid": 0,
        "mock": 0,
        "offline": 0,
        "require_real": require_real,
    }

    # idle sample before the load, then peak tracking during it
    baseline = sample_process(pid)
    lock = asyncio.Lock()
    deadline = time.perf_counter() + duration
    samples: List[Dict[str, float]] = []

    async def _sampler() -> None:
        while time.perf_counter() < deadline:
            snap = sample_process(pid)
            if snap:
                samples.append(snap)
            await asyncio.sleep(0.25)

    async with httpx.AsyncClient(limits=limits, timeout=timeout) as client:
        tasks = [
            asyncio.create_task(
                _worker(client, base_url, username, deadline, stats, lock)
            )
            for _ in range(concurrency)
        ]
        sampler = asyncio.create_task(_sampler())
        started = time.perf_counter()
        await asyncio.gather(*tasks)
        wall = time.perf_counter() - started
        await sampler

    final = sample_process(pid)
    cpu_delta = 0.0
    if baseline and final:
        cpu_delta = max(0.0, final["cpu_s"] - baseline["cpu_s"])
    ws_values = [s["ws_mb"] for s in samples] or ([final["ws_mb"]] if final else [0.0])
    priv_values = [s["private_mb"] for s in samples] or (
        [final["private_mb"]] if final else [0.0]
    )
    requests = int(stats["requests"])
    latencies: List[float] = stats["latencies"]

    return {
        "concurrency": concurrency,
        "duration_s": round(wall, 2),
        "requests": requests,
        "throughput_rps": round(requests / wall, 3) if wall else 0.0,
        "errors": stats["errors"],
        "last_error": stats.get("last_error"),
        "invalid": stats["invalid"],
        "mock_responses": stats["mock"],
        "offline_responses": stats["offline"],
        "latency_p50_ms": round(_percentile(latencies, 50) * 1000, 1),
        "latency_p95_ms": round(_percentile(latencies, 95) * 1000, 1),
        "latency_p99_ms": round(_percentile(latencies, 99) * 1000, 1),
        "cpu_s_total": round(cpu_delta, 3),
        "cpu_s_per_request": round(cpu_delta / requests, 6) if requests else None,
        "cpu_pct_one_core": round(cpu_delta / wall * 100, 1) if wall else None,
        "ws_start_mb": round(baseline["ws_mb"], 1) if baseline else None,
        "ws_end_mb": round(final["ws_mb"], 1) if final else None,
        "ws_peak_mb": round(max(ws_values), 1),
        "private_start_mb": round(baseline["private_mb"], 1) if baseline else None,
        "private_end_mb": round(final["private_mb"], 1) if final else None,
        "private_peak_mb": round(max(priv_values), 1),
    }


def _resolve_pid(pid: Optional[int], port: Optional[int]) -> int:
    """Resolve the real server PID (venv python.exe is a thin launcher)."""
    if port:
        out = os.popen(f'netstat -ano | findstr ":{port}" | findstr LISTENING').read()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[-1].isdigit():
                return int(parts[-1])
    if pid:
        return pid
    raise SystemExit("either --pid or --port is required")


async def main_async(args: argparse.Namespace) -> int:
    pid = _resolve_pid(args.pid, args.port)
    levels = [int(x) for x in args.levels.split(",") if x.strip()]
    results = {
        "base_url": args.base_url,
        "mode": args.mode,
        "pid": pid,
        "duration_per_level_s": args.duration,
        "levels": [],
    }
    print(f"mode={args.mode} pid={pid} base={args.base_url}")
    for level in levels:
        if level == 0:
            print(f"\n=== idle ({args.duration}s) ===", flush=True)
            snaps = []
            deadline = time.perf_counter() + args.duration
            while time.perf_counter() < deadline:
                snap = sample_process(pid)
                if snap:
                    snaps.append(snap)
                await asyncio.sleep(0.5)
            ws = [s["ws_mb"] for s in snaps] or [0.0]
            priv = [s["private_mb"] for s in snaps] or [0.0]
            results["idle"] = {
                "duration_s": args.duration,
                "ws_mb_min": round(min(ws), 1),
                "ws_mb_avg": round(sum(ws) / len(ws), 1),
                "ws_mb_max": round(max(ws), 1),
                "private_mb_avg": round(sum(priv) / len(priv), 1),
            }
            print("idle " + json.dumps(results["idle"]), flush=True)
            continue
        print(f"\n=== concurrency {level} ===", flush=True)
        row = await run_level(
            args.base_url,
            level,
            args.duration,
            pid,
            args.username,
            require_real=(args.mode == "real"),
        )
        results["levels"].append(row)
        print(
            "requests={requests} rps={throughput_rps} p50={latency_p50_ms}ms "
            "p95={latency_p95_ms}ms errors={errors} invalid={invalid} "
            "offline={offline_responses} cpu/req={cpu_s_per_request}s "
            "cpu%={cpu_pct_one_core} ws={ws_start_mb}->{ws_end_mb}MB "
            "peak={ws_peak_mb}MB".format(**row),
            flush=True,
        )
        if args.pause:
            await asyncio.sleep(args.pause)

    out_dir = Path(args.out) if args.out else None
    if args.post_idle and args.post_idle > 0:
        print(f"\n=== post-load idle ({args.post_idle}s) ===", flush=True)
        snaps = []
        deadline = time.perf_counter() + args.post_idle
        while time.perf_counter() < deadline:
            snap = sample_process(pid)
            if snap:
                snaps.append(snap)
            await asyncio.sleep(0.5)
        ws = [s["ws_mb"] for s in snaps] or [0.0]
        priv = [s["private_mb"] for s in snaps] or [0.0]
        results["post_idle"] = {
            "duration_s": args.post_idle,
            "ws_mb_min": round(min(ws), 1),
            "ws_mb_avg": round(sum(ws) / len(ws), 1),
            "ws_mb_max": round(max(ws), 1),
            "private_mb_avg": round(sum(priv) / len(priv), 1),
        }
        print("post-idle " + json.dumps(results["post_idle"]), flush=True)
    if out_dir is None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out_dir = Path("testing/reports") / f"resources_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"resources_{args.mode}.json"
    path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nreport: {path.resolve()}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--pid", type=int, default=None,
                        help="server PID (the real python.exe, not the venv shim)")
    parser.add_argument("--port", type=int, default=None,
                        help="resolve the PID from the listening port instead")
    parser.add_argument("--mode", choices=["mock", "real"], required=True)
    parser.add_argument("--levels", default="1,5,10,25")
    parser.add_argument("--duration", type=float, default=20)
    parser.add_argument("--post-idle", type=float, default=0,
                        help="seconds to keep sampling after the last level")
    parser.add_argument("--pause", type=float, default=2)
    parser.add_argument("--username", default="student")
    parser.add_argument("--out", default=None)
    return asyncio.run(main_async(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
