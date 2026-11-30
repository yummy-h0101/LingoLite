"""Observe real CPU model memory before/after the idle-release path; no network."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psutil
from lingolite.sentences import OfflineSentenceTranslator


def memory():
    info = psutil.Process().memory_full_info()
    return {"rss_mib": round(info.rss/1024**2, 2), "private_mib": round(info.uss/1024**2, 2)}


translator = OfflineSentenceTranslator()
before = memory()
value = translator.translate("Although it was raining, she went for a walk.", "zh")
assert "雨" in value and "散步" in value
loaded = memory()
assert translator.release_if_idle(now=translator.last_used + 181)
released = memory()
assert translator.translate("Although it was raining, she went for a walk.", "zh") == value
result = {"before": before, "model_loaded": loaded, "after_release": released, "reload_success": True,
          "note": "Actual offline model and allocations. Invoked normal idle-release path with a simulated elapsed threshold; did not wait three minutes. Native libraries may remain loaded."}
(ROOT / "artifacts/model-release-memory.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
