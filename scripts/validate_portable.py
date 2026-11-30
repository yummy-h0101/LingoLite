"""Relocate the ZIP and launch only its EXE with no Python/Conda/PYTHONPATH.

This test harness uses Python; the copied program itself uses its bundled runtime.
"""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
archive_path = ROOT / "dist/LingoLite-0.3.7-Windows-x64-Portable.zip"
destination = ROOT / "artifacts" / ("portable-validation-" + uuid.uuid4().hex[:8]) / "中文 空格目录"
destination.mkdir(parents=True)
with zipfile.ZipFile(archive_path) as archive:
    assert archive.testzip() is None, "ZIP checksum failed"
    for entry in archive.infolist():
        path = PurePosixPath(entry.filename)
        assert not path.is_absolute() and ".." not in path.parts
        output = destination.joinpath(*path.parts)
        assert output.resolve().is_relative_to(destination.resolve())
        if entry.is_dir():
            output.mkdir(parents=True, exist_ok=True)
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, output.open("wb") as target:
                shutil.copyfileobj(source, target)
bundle = destination / "LingoLite"
report = destination / "standalone-check.json"
env = dict(os.environ)
for name in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
    env.pop(name, None)
windows_directory = os.environ.get("SystemRoot", r"C:\Windows")
env["PATH"] = os.path.join(windows_directory, "System32") + ";" + windows_directory
env["PYTHONNOUSERSITE"] = "1"
completed = subprocess.run([str(bundle / "LingoLite.exe"), "--portable-check", str(report)],
                           cwd=destination, env=env, timeout=90, capture_output=True)
assert completed.returncode == 0, f"EXE exited {completed.returncode}; inspect {report}"
result = json.loads(report.read_text(encoding="utf-8"))
assert result["frozen"] and result["success"]
for name in ("spacy", "en_core_web_sm", "thinc", "blis", "pydantic_core"):
    assert not (bundle / "_internal" / name).exists(), "Unused grammar dependency present: " + name
assert not (bundle / "Source").exists() and not (bundle / "Licenses/Sources").exists()
source_archive = ROOT / "dist/LingoLite-0.3.7-Source-and-Licenses.zip"
with zipfile.ZipFile(source_archive) as source:
    assert source.testzip() is None
    assert "LingoLite-Source/Licenses/Sources/qtbase-everywhere-src-6.12.0.tar.xz" in source.namelist()
for module_name, module_path in result["module_paths"].items():
    if module_name in {"spacy", "en_core_web_sm"} and module_path == "not loaded":
        continue  # Compact English reading intentionally does not load syntax analysis.
    assert Path(module_path).resolve().is_relative_to(bundle.resolve()), module_path
summary = {"success": True, "relocated_directory": str(bundle), "report": str(report),
           "all_dependencies_in_bundle": True, "checks": {name: item["ok"] for name,item in result["checks"].items()},
           "grammar_dependencies_excluded": True, "corresponding_source_archive_valid": True,
           "note": "Launched copied EXE with Windows-only PATH and no Python/Conda environment paths; not a separate physical PC."}
(ROOT / "artifacts/portable-validation-result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary, ensure_ascii=False, indent=2))

