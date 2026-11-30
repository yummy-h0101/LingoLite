"""Build offline English→Chinese and pronunciation indexes from pinned ECDICT."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "ecdict-20261112.csv.gz"
SHA256 = "eff7be9cb29ebb96d079e61bbb5bc11c3981aebf8af6f003c5ed4fe95261eece"


def normalize_phonetic(value):
    # ECDICT uses apostrophes for stress and a Cyrillic schwa in some entries.
    return value.strip().translate(str.maketrans({"'": "ˈ", '"': "ˌ", "ә": "ə", ":": "ː"}))


def build():
    path = ROOT / "data" / ARCHIVE
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("ECDICT archive checksum mismatch")
    output = ROOT / "lingolite/data/bilingual.sqlite3"
    pending = output.with_suffix(".sqlite3.build")
    pending.unlink(missing_ok=True)
    db = sqlite3.connect(pending)
    db.execute("CREATE TABLE entries(term TEXT PRIMARY KEY, translation TEXT)")
    db.execute("CREATE TABLE pronunciations(term TEXT PRIMARY KEY, phonetic TEXT)")
    with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            word = " ".join(row["word"].casefold().split())
            translation = row.get("translation", "").strip()
            if word and len(word) <= 120:
                if translation:
                    db.execute("INSERT OR REPLACE INTO entries VALUES(?,?)", (word, translation))
                phonetic = normalize_phonetic(row.get("phonetic", ""))
                if phonetic:
                    db.execute("INSERT OR REPLACE INTO pronunciations VALUES(?,?)", (word, phonetic))
    db.commit()
    count = db.execute("SELECT count(*) FROM entries").fetchone()[0]
    pronunciations = db.execute("SELECT count(*) FROM pronunciations").fetchone()[0]
    db.execute("VACUUM")
    db.close()
    pending.replace(output)
    return {"archive": ARCHIVE, "sha256": SHA256, "source": "https://github.com/skywind3000/ECDICT",
            "archive_url": "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv",
            "snapshot_date": "2026-11-12", "license": "MIT (upstream ECDICT)", "headwords": count,
            "pronunciations": pronunciations,
            "transformation": "Index complete Chinese translations and supplied phonetic fields separately by normalized English word; normalize stress, schwa and length symbols; no generated pronunciations or definitions."}


if __name__ == "__main__":
    info = build()
    path = ROOT / "lingolite/data/manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["bilingual"] = info
    manifest["outputs"]["bilingual.sqlite3"] = hashlib.sha256((path.parent / "bilingual.sqlite3").read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))
