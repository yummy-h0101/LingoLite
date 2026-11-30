"""Deploy the runtime and built-in dictionaries to a stable workspace app directory."""
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "dist/windows-v040-build/LingoLite"
TARGET = ROOT / "app/LingoLite"


def main():
    source, target = BUNDLE.resolve(), TARGET.resolve()
    if not source.is_relative_to(ROOT.resolve()) or not target.is_relative_to(ROOT.resolve()) or target == ROOT.resolve():
        raise SystemExit("Invalid deployment directory")
    if not (source / "LingoLite.exe").is_file():
        raise SystemExit("Build and assemble the runtime first")
    if target.exists() and any(target.iterdir()) and not (target / "deployment.json").is_file():
        raise SystemExit("Refusing to overwrite an unrecognized application directory")
    for pair in ("en-zh", "zh-en", "en-de", "de-en", "en-ja", "ja-en"):
        model = ROOT / "models" / pair
        if not (model / "metadata.json").is_file():
            raise SystemExit("Missing multilingual model: " + pair)
        shutil.copytree(model, source / "models" / pair, dirs_exist_ok=True)
    for name in ("manifest.json", "multilingual-manifest.json"):
        shutil.copy2(ROOT / "models" / name, source / "models" / name)
    shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("portable.flag", "UserData"))
    data = target / "_internal/lingolite/data"
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    checks = {}
    for name, expected in manifest["outputs"].items():
        checks[name] = hashlib.sha256((data / name).read_bytes()).hexdigest() == expected
    multilingual = json.loads((data / "multilingual-manifest.json").read_text(encoding="utf-8"))
    with (data / "multilingual.sqlite3").open("rb") as file:
        checks["multilingual.sqlite3"] = hashlib.file_digest(file, "sha256").hexdigest() == multilingual["sha256"]
    if not all(checks.values()):
        raise SystemExit("Deployed dictionary checksum failed")
    report = {"version": "0.4.0", "directory": str(target), "exe": str(target / "LingoLite.exe"),
              "dictionary_checks": checks, "uses_existing_windows_user_data": True,
              "bytes": sum(path.stat().st_size for path in target.rglob("*") if path.is_file())}
    (target / "deployment.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "artifacts/deployment-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
