"""Measure the optional CPU engines separately from the dictionary application's idle cost."""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psutil
from lingolite.sentences import LookupService

sample = "Although it was raining, she went for a walk."
service = LookupService()
process = psutil.Process()
result = {"sample": sample, "rss_before_optional_engines_mib": round(process.memory_info().rss / 1024**2, 2)}
for view in ("native", "english"):
    started = time.perf_counter()
    value = service.lookup(sample, sentence_view=view)
    cold = (time.perf_counter() - started) * 1000
    if not (value.translation or value.reading_guide):
        raise SystemExit(value.message)
    warm = []
    for _ in range(5):
        started = time.perf_counter()
        service.lookup(sample, sentence_view=view)
        warm.append((time.perf_counter() - started) * 1000)
    result[view] = {"first_call_ms": round(cold, 2), "warm_median_ms": round(statistics.median(warm), 2),
                    "rss_after_loading_mib": round(process.memory_info().rss / 1024**2, 2)}
result["notes"] = "One process, engines loaded cumulatively. RSS is not GUI total or private memory. No GPU or LLM; file cache may already be warm."
output = ROOT / "artifacts/benchmark-sentences-v02.json"
output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=2))

