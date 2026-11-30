"""Rebuild bundled databases from the supplied, checksum-verified archives.

No runtime download. WordNet and CC-CEDICT remain separate licensed works.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
import sqlite3
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "lingolite" / "data"
ARCHIVES = {
    "wordnet.zip": "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59",
    "cedict.txt.gz": "4dae08102569239a0d2b95984df49a05e3191ebfa4206b1a66fbbeaa6db734e4",
}


def normalized(value: str) -> str:
    return " ".join(value.replace("_", " ").casefold().split())


def build_wordnet() -> dict:
    path = DEST / "wordnet.sqlite3"
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE senses(id TEXT PRIMARY KEY, pos TEXT, definition TEXT,
                            examples TEXT, synonyms TEXT);
        CREATE TABLE entries(term TEXT, pos TEXT, sense_id TEXT, rank INTEGER);
        CREATE INDEX entry_lookup ON entries(term,rank);
        CREATE TABLE forms(form TEXT, lemma TEXT, pos TEXT);
        CREATE INDEX form_lookup ON forms(form);
        CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
    """)
    with zipfile.ZipFile(ROOT / "data/wordnet.zip") as archive:
        for category, pos in (("noun", "n"), ("verb", "v"), ("adj", "a"), ("adv", "r")):
            senses = []
            for line in archive.read(f"wordnet/data.{category}").decode().splitlines():
                if not line or not line[0].isdigit():
                    continue
                head, gloss = line.split("|", 1)
                fields = head.split()
                words = [re.sub(r"\((?:a|p|ip)\)$", "", fields[4 + 2*i]).replace("_", " ")
                         for i in range(int(fields[3], 16))]
                examples = re.findall(r'"([^"\n]+)"', gloss)
                definition = re.split(r';\s*"', gloss, maxsplit=1)[0].strip()
                senses.append((f"{pos}:{fields[0]}", pos, definition,
                               json.dumps(examples), json.dumps(words)))
            db.executemany("INSERT INTO senses VALUES(?,?,?,?,?)", senses)
            entries = []
            for line in archive.read(f"wordnet/index.{category}").decode().splitlines():
                if not line or line.startswith(" "):
                    continue
                fields = line.split()
                count = int(fields[2])
                for rank, offset in enumerate(fields[-count:]):
                    entries.append((normalized(fields[0]), pos, f"{pos}:{offset}", rank))
            db.executemany("INSERT INTO entries VALUES(?,?,?,?)", entries)
            forms = []
            for line in archive.read(f"wordnet/{category}.exc").decode().splitlines():
                form, *lemmas = line.split()
                forms.extend((normalized(form), normalized(lemma), pos) for lemma in lemmas)
            db.executemany("INSERT INTO forms VALUES(?,?,?)", forms)
        (DEST / "licenses/WordNet-LICENSE.txt").write_bytes(archive.read("wordnet/LICENSE"))
    db.execute("INSERT INTO metadata VALUES('version','WordNet 3.0')")
    db.commit()
    counts = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
              for table in ("senses", "entries", "forms")}
    counts["headwords"] = db.execute("SELECT count(DISTINCT term) FROM entries").fetchone()[0]
    db.execute("VACUUM")
    db.close()
    return counts


def build_hints() -> dict:
    path = DEST / "chinese_hints.sqlite3"
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE hints(term TEXT, simplified TEXT, original_gloss TEXT,
                           PRIMARY KEY(term,simplified,original_gloss));
        CREATE INDEX hint_lookup ON hints(term);
    """)
    rows = []
    header = []
    with gzip.open(ROOT / "data/cedict.txt.gz", "rt", encoding="utf-8") as source:
        for line in source:
            if line.startswith("#"):
                header.append(line)
                continue
            match = re.match(r"\S+ (\S+) \[.*?\] /(.*)/", line)
            if not match:
                continue
            chinese, glosses = match.groups()
            for gloss in glosses.split("/"):
                # Explicit semicolon-separated alternatives, never substring matching.
                for alternative in gloss.split(";"):
                    term = normalized(alternative).strip(" .,!?:;")
                    if term.startswith("to "):
                        term = term[3:]
                    if re.fullmatch(r"[a-z][a-z '\-]{0,79}", term):
                        rows.append((term, chinese, gloss))
    db.executemany("INSERT OR IGNORE INTO hints VALUES(?,?,?)", rows)
    db.commit()
    count = db.execute("SELECT count(*) FROM hints").fetchone()[0]
    terms = db.execute("SELECT count(DISTINCT term) FROM hints").fetchone()[0]
    db.execute("VACUUM")
    db.close()
    (DEST / "licenses/CC-CEDICT-HEADER.txt").write_text("".join(header), encoding="utf-8")
    return {"rows": count, "terms": terms}


def main() -> None:
    (DEST / "licenses").mkdir(parents=True, exist_ok=True)
    for name, expected in ARCHIVES.items():
        actual = hashlib.sha256((ROOT / "data" / name).read_bytes()).hexdigest()
        if actual != expected:
            raise SystemExit(f"Checksum mismatch: {name}: {actual}")
    manifest = {
        "schema_version": 1,
        "wordnet": {"version": "3.0", "license": "WordNet License",
                    "source": "https://wordnet.princeton.edu/",
                    "archive_url": "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip",
                    "sha256": ARCHIVES["wordnet.zip"], **build_wordnet()},
        "chinese_hints": {"version": "2026-11-10T08:36:22Z", "license": "CC-BY-SA-4.0",
                          "source": "https://www.mdbg.net/chinese/dictionary?page=cc-cedict",
                          "archive_url": "https://www.mdbg.net/chinese/export/cedict/cedict_1_0_ts_utf-8_mdbg.txt.gz",
                          "sha256": ARCHIVES["cedict.txt.gz"],
                          "transformation": "Invert whole English glosses and explicit semicolon alternatives; trim punctuation and leading 'to '; not sense-aligned.",
                          **build_hints()},
    }
    from build_learner_dictionary import build
    manifest["simple_english"] = build()
    from build_bilingual_dictionary import build as build_bilingual
    manifest["bilingual"] = build_bilingual()
    for filename in ("wordnet.sqlite3", "chinese_hints.sqlite3", "simple_english.sqlite3", "bilingual.sqlite3"):
        manifest.setdefault("outputs", {})[filename] = hashlib.sha256((DEST / filename).read_bytes()).hexdigest()
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()

