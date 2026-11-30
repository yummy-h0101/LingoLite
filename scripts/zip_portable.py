from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "dist/windows-v037-build/LingoLite"
OUTPUT = ROOT / "dist/LingoLite-0.3.7-Windows-x64-Portable.zip"
SOURCE_BUNDLE = ROOT / "dist/windows-v037-source-build/LingoLite-Source"
SOURCE_OUTPUT = ROOT / "dist/LingoLite-0.3.7-Source-and-Licenses.zip"

if not (BUNDLE / "LingoLite.exe").is_file():
    raise SystemExit("Standalone EXE not built")
if (BUNDLE / "UserData").exists():
    raise SystemExit("Refusing to distribute any user-data directory")
for required in ("开始使用.txt", "运行自检.cmd", "models/en-zh/model/model.bin", "_internal/lingolite/data/wordnet.sqlite3",
                 "_internal/lingolite/data/simple_english.sqlite3", "_internal/lingolite/data/licenses/Simple-English-NOTICE.txt",
                 "_internal/lingolite/data/bilingual.sqlite3", "_internal/lingolite/data/import-selfcheck.mdx",
                 "_internal/lingolite/data/chinese_hints.sqlite3", "Licenses/LGPL-3.0.txt", "Licenses/GPL-3.0.txt",
                 "Licenses/源码与组件说明.txt"):
    if not (BUNDLE / required).is_file():
        raise SystemExit(f"Missing required component: {required}")
for required in ("Licenses/Sources/qtbase-everywhere-src-6.12.0.tar.xz", "Licenses/Sources/qtsvg-everywhere-src-6.12.0.tar.xz",
                 "Licenses/Sources/pyside-setup-everywhere-src-6.12.0.tar.xz", "Source/lingolite/app.py", "Source/data/ecdict-20261112.csv.gz"):
    if not (SOURCE_BUNDLE / required).is_file():
        raise SystemExit(f"Missing corresponding source: {required}")
for excluded in ("spacy", "en_core_web_sm", "thinc", "blis", "pydantic", "pydantic_core"):
    if (BUNDLE / "_internal" / excluded).exists():
        raise SystemExit("Unused grammar package found: " + excluded)
with zipfile.ZipFile(SOURCE_OUTPUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for file in sorted(SOURCE_BUNDLE.rglob("*")):
        if file.is_file():
            archive.write(file, Path("LingoLite-Source") / file.relative_to(SOURCE_BUNDLE))
source_digest = hashlib.sha256(SOURCE_OUTPUT.read_bytes()).hexdigest()
SOURCE_OUTPUT.with_suffix(".zip.sha256.txt").write_text(source_digest+"  "+SOURCE_OUTPUT.name+"\n", encoding="ascii")
with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for file in sorted(BUNDLE.rglob("*")):
        if file.is_file():
            if "UserData" in file.relative_to(BUNDLE).parts or file.name in {"user.sqlite3", "startup-error.txt", "自检报告.json"}:
                raise SystemExit("Personal/test data found in distribution")
            archive.write(file, Path("LingoLite") / file.relative_to(BUNDLE))
digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
OUTPUT.with_suffix(".zip.sha256.txt").write_text(digest + "  " + OUTPUT.name + "\n", encoding="ascii")
print(json.dumps({"file": str(OUTPUT), "bytes": OUTPUT.stat().st_size,
                  "size_mib": round(OUTPUT.stat().st_size / 1024**2, 2), "sha256": digest,
                  "source_archive": str(SOURCE_OUTPUT), "source_size_mib": round(SOURCE_OUTPUT.stat().st_size/1024**2, 2)}, indent=2))

