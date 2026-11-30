"""Fetch pinned, openly licensed WikDict source databases (development only)."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://download.wikdict.com/dictionaries/sqlite/2_2026-06/"
LANGUAGES = ("zh", "ja", "de", "en")


def fetch(name):
    path = ROOT / "data/wikdict" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with path.open("rb") as existing:
            if existing.read(16) == b"SQLite format 3\0":
                return name
    pending = path.with_suffix(".download")
    with urlopen(BASE + name, timeout=120) as source, pending.open("wb") as output:
        shutil.copyfileobj(source, output)
    pending.replace(path)
    print("Downloaded " + name, flush=True)
    return name


if __name__ == "__main__":
    names = [f"{a}-{b}.sqlite3" for a in LANGUAGES for b in LANGUAGES if a != b]
    # Language metadata contains pronunciation, gender, and explicit inflections.
    names += [f"{code}.sqlite3" for code in ("de", "zh", "ja")]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(fetch, names))
