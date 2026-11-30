"""Actual local measurements; no remote calls, GPUs, or model packages.

GUI results include a Qt event-loop settle timer, PNG capture and process teardown.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/benchmark.json")
    args = parser.parse_args()
    from lingolite.dictionary import DATA_DIR, OfflineDictionary
    import psutil
    provider = OfflineDictionary()
    words = ["hello", "curious", "went", "running", "take off", "ice cream", "privacy", "unknownzzzz"]
    latencies = []
    for _ in range(30):
        for word in words:
            started = time.perf_counter()
            provider.lookup(word)
            latencies.append((time.perf_counter() - started) * 1000)
    env = dict(os.environ, PYTHONUTF8="1")
    startup = []
    metrics = []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for index in range(3):
        started = time.perf_counter()
        process = subprocess.run([sys.executable, "-m", "lingolite", "--smoke-test",
                                  str(args.output.parent / f"benchmark-{index}.png"),
                                  "--lookup", "curious", "--data-dir",
                                  str(args.output.parent / f"benchmark-user-{index}")],
                                 cwd=ROOT, env=env, text=True, encoding="utf-8",
                                 capture_output=True, timeout=30, check=True)
        startup.append((time.perf_counter() - started) * 1000)
        metrics.append(json.loads(process.stdout.strip().splitlines()[-1]))
    # A separate real GUI process, not this dictionary-only benchmark process.
    process = subprocess.Popen([sys.executable, "-m", "lingolite", "--lookup", "curious",
                               "--data-dir", str(args.output.parent / "benchmark-idle-user")],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        parent = psutil.Process(process.pid)
        tree = [parent] + parent.children(recursive=True)
        memory = sum(p.memory_info().rss for p in tree) / (1024 * 1024)
        try:
            connections = sum(len(p.net_connections(kind="inet")) for p in tree)
        except (OSError, RuntimeError, psutil.Error):
            connections = "unavailable in this execution environment"
    finally:
        for child in psutil.Process(process.pid).children(recursive=True):
            child.terminate()
        process.terminate()
        process.wait(timeout=10)
    sorted_times = sorted(latencies)
    result = {
        "platform": platform.platform(), "python": platform.python_version(),
        "qt_platform": env.get("QT_QPA_PLATFORM", "native"),
        "cpu": platform.processor(), "logical_cpus": os.cpu_count(),
        "total_ram_gib": round(psutil.virtual_memory().total / 1024**3, 2),
        "dictionary_bytes": {p.name: p.stat().st_size for p in DATA_DIR.glob("*.sqlite3")},
        "lookup": {"samples": len(latencies), "words": words,
                   "median_ms": round(statistics.median(latencies), 3),
                   "p95_ms": round(sorted_times[int(len(sorted_times)*0.95)-1], 3),
                   "max_ms": round(max(latencies), 3)},
        "gui_startup": {"runs": 3, "process_wall_ms": [round(t, 2) for t in startup],
                        "in_app_render_metrics": metrics,
                        "note": "Warm filesystem; includes 350 ms settle timer. Wall includes PNG capture and exit; smoke mode skips tray/hotkey."},
        "gui_idle_rss_mib_after_3s": round(memory, 2),
        "gui_inet_connections_at_sample": connections,
        "notes": "RSS sums launcher and child process, may double-count shared pages. Connection sample is not a traffic audit. No model loaded.",
    }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

