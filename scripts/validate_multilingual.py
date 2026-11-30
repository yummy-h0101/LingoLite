"""Exercise the twelve offline sentence directions with public fixture sentences."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lingolite.sentences import OfflineSentenceTranslator, LookupService

translator = OfflineSentenceTranslator()
examples = {"en": "This is a small house.", "de": "Dies ist ein kleines Haus.",
            "ja": "これは小さな家です。", "zh": "这是一座小房子。"}
expected = {"en": ("house",), "de": ("haus",), "ja": ("家", "住宅"), "zh": ("房", "屋")}
results = []
for source, text in examples.items():
    for target in examples:
        if source == target:
            continue
        output = translator.translate(text, target, source)
        success = any(term in output.casefold() for term in expected[target]) and len(translator._loaded) <= 2
        row = {"source": source, "target": target, "route": translator.route(target, source),
               "output": output, "models_loaded": len(translator._loaded), "success": success}
        results.append(row)
        print(json.dumps(row, ensure_ascii=True), flush=True)
regression = LookupService(translator=translator).lookup("The house is small.", "zh", "native", "en")
assert not regression.translation and "异常重复" in regression.message
report = {"success": all(row["success"] for row in results), "directions": results,
          "repetitive_output_rejected": True, "scope": "Public fixture sentences, not a translation-quality benchmark."}
(ROOT / "artifacts/v040-model-validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
assert report["success"]
