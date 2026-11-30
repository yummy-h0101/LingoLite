"""Explicit developer setup: download official Argos models for four languages."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
from urllib.error import HTTPError
import hashlib
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lingolite.sentences import install_translation_package


def install(entry):
    source, target = entry["from_code"], entry["to_code"]
    destination = ROOT / "models" / f"{source}-{target}"
    if (destination / "import.json").is_file():
        return json.loads((destination / "import.json").read_text(encoding="utf-8"))
    url = next(u for u in entry["links"] if u.startswith("https://argos-net.com/"))
    path = ROOT / "models" / url.rsplit("/", 1)[1]
    if not path.is_file():
        pending = path.with_suffix(".download")
        try:
            reader = urlopen(url, timeout=120)
        except HTTPError as error:
            if error.code != 403:
                raise
            url = "https://data.argosopentech.com/argospm/v1/" + path.name
            reader = urlopen(url, timeout=120)
        with reader, pending.open("wb") as writer:
            shutil.copyfileobj(reader, writer)
        pending.replace(path)
    installed = install_translation_package(path, ROOT / "models")
    record_path = installed / "import.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record.update({"url": url, "index": "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"})
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Installed {source} → {target}", flush=True)
    return record


if __name__ == "__main__":
    entries = json.loads((ROOT / "data/argos-index.json").read_text(encoding="utf-8"))
    entries = [e for e in entries if e.get("from_code") in {"en","de","ja","zh"}
               and e.get("to_code") in {"en","de","ja","zh"}]
    with ThreadPoolExecutor(max_workers=3) as pool:
        records = list(pool.map(install, entries))
    (ROOT / "models/multilingual-manifest.json").write_text(json.dumps({"packages": records,
        "routing": "Prefer direct models; otherwise use explicit English intermediate translation.",
        "runtime": "CPU int8; load at most the current route's one or two models; unload after idle."},
        ensure_ascii=False, indent=2), encoding="utf-8")
