"""Development-only downloads of native Japanese/Chinese Wiktionary snapshots."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {code: f"https://kaikki.org/{code}wiktionary/raw-wiktextract-data.jsonl.gz" for code in ("ja", "zh")}


def fetch(code):
    path = ROOT / f"data/{code}wiktionary-20261101.jsonl.gz"
    if path.is_file():
        return
    pending = path.with_suffix(".download")
    with urlopen(SOURCES[code], timeout=120) as source, pending.open("wb") as out:
        shutil.copyfileobj(source, out)
    pending.replace(path)
    print("Downloaded native " + code, flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(fetch, SOURCES))
