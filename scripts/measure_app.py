"""Measure a specific EXE with disposable public settings; never reads desktop selection."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psutil
from lingolite.storage import UserStore

parser = argparse.ArgumentParser()
parser.add_argument("exe", type=Path)
parser.add_argument("--label", required=True)
args = parser.parse_args()
exe = args.exe.resolve()
folder = ROOT / "artifacts" / ("measure-" + args.label + "-" + uuid.uuid4().hex[:6])
folder.mkdir(parents=True)
store = UserStore(folder / "user.sqlite3")
store.set("welcome_seen", True)
store.set("automatic_selection", False)
store.close()
diagnostics = folder / "diagnostics.json"
start = time.monotonic()
process = subprocess.Popen([str(exe), "--data-dir", str(folder), "--exit-after-ms", "9000", "--diagnostics", str(diagnostics)],
                           cwd=folder, creationflags=subprocess.CREATE_NO_WINDOW)
try:
    while not diagnostics.exists() and time.monotonic() - start < 6:
        if process.poll() is not None: raise RuntimeError("App exited before becoming ready")
        time.sleep(.02)
    ready_ms = (time.monotonic() - start) * 1000
    time.sleep(1)
    parent = psutil.Process(process.pid)
    tree = [parent] + parent.children(recursive=True)
    cpu_before = sum(sum(p.cpu_times()[:2]) for p in tree)
    sample_start = time.monotonic()
    time.sleep(2)
    cpu_after = sum(sum(p.cpu_times()[:2]) for p in tree)
    memory = [p.memory_full_info() for p in tree]
    result = {"label": args.label, "exe": str(exe), "ready_ms": round(ready_ms, 1),
              "idle_rss_mib": round(sum(item.rss for item in memory) / 1024**2, 2),
              "idle_private_mib": round(sum(getattr(item, "uss", getattr(item, "private", 0)) for item in memory) / 1024**2, 2),
              "idle_cpu_one_core_percent": round((cpu_after-cpu_before)/(time.monotonic()-sample_start)*100, 2),
              "directory_mib": round(sum(file.stat().st_size for file in exe.parent.rglob("*") if file.is_file()) / 1024**2, 2),
              "note": "Single warm-cache sample. Automatic capture disabled; no model loaded. Process ready includes native hooks. RSS may count shared pages."}
    (ROOT / "artifacts" / ("measure-"+args.label+".json")).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
finally:
    process.terminate() if process.poll() is None else None
    process.wait(timeout=10)
