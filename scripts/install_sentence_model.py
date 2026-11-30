"""Explicit setup operation; the desktop app never downloads models by itself."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

URL = "https://argos-net.com/v1/translate-en_zh-1_9.argosmodel"
SHA256 = "433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="Explicitly download the pinned English→Chinese data")
    parser.add_argument("--archive", type=Path, default=ROOT / "models/translate-en_zh-1_9.argosmodel")
    parser.add_argument("--destination", type=Path, default=ROOT / "models")
    args = parser.parse_args()
    if not args.archive.is_file():
        if not args.download:
            parser.error("Archive not present. Supply --archive or explicitly use --download.")
        args.archive.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=60) as response, args.archive.open("wb") as output:
            import shutil
            shutil.copyfileobj(response, output)
    if hashlib.sha256(args.archive.read_bytes()).hexdigest() != SHA256:
        raise SystemExit("Archive checksum differs from the pinned, licensed package; refusing import.")
    from lingolite.sentences import install_translation_package
    target = args.destination / "en-zh"
    record = target / "import.json"
    if record.is_file() and json.loads(record.read_text())["archive_sha256"] == SHA256:
        print("Pinned English→Chinese data is already installed:", target)
    else:
        print("Installed:", install_translation_package(args.archive, args.destination))


if __name__ == "__main__":
    main()

