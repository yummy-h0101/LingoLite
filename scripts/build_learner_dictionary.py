"""Build a separate CC BY-SA learner dictionary from a pinned public JSONL archive."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lingolite.learner_quality import revise_learner_fields

ARCHIVE = "simplewiktionary-20261002.jsonl.gz"
SHA256 = "ddcd73f43d23daff9c38510e8f7a63c5a7262dc962f7cce85f105da4c418e79f"
POS = {"noun": "n", "verb": "v", "adj": "a", "adv": "r"}
FUNCTION_POS = {"prep", "pron", "det", "conj", "contraction"}


def key(text):
    value = " ".join(text.replace("’", "'").casefold().split())
    return value if len(value) <= 120 and re.fullmatch(r"[a-z0-9][a-z0-9 '\-./]*", value) else ""


def build():
    archive = ROOT / "data" / ARCHIVE
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == SHA256, "Learner dictionary checksum mismatch"
    destination = ROOT / "lingolite/data/simple_english.sqlite3"
    temporary = destination.with_suffix(".sqlite3.build")
    if temporary.exists():
        temporary.unlink()
    db = sqlite3.connect(temporary)
    db.executescript("""
        CREATE TABLE entries(id INTEGER PRIMARY KEY, term TEXT, pos TEXT, definition TEXT,
            examples TEXT, synonyms TEXT, rank INTEGER, priority INTEGER, source_url TEXT);
        CREATE INDEX learner_lookup ON entries(term,priority,rank);
        CREATE TABLE forms(form TEXT, lemma TEXT, pos TEXT, tags TEXT, PRIMARY KEY(form,lemma,pos));
        CREATE INDEX learner_form_lookup ON forms(form);
    """)
    with gzip.open(archive, "rt", encoding="utf-8") as source:
        for line in source:
            item = json.loads(line)
            term = key(item.get("word", ""))
            pos = item.get("pos", "")
            if not term or pos in {"hard-redirect", "prefix", "suffix", "symbol"} or item.get("lang_code") != "en":
                continue
            forms = item.get("forms", [])
            base = next((key(f["form"]) for f in forms if "canonical" in f.get("tags", [])), "")
            if not base and pos == "adj":
                base = next((key(f["form"]) for f in forms if "positive" in f.get("tags", [])), "")
            if not base and pos == "noun":
                base = next((key(f["form"]) for f in forms if "singular" in [t.casefold() for t in f.get("raw_tags", [])]), "")
            if base:
                for form in forms:
                    surface = key(form.get("form", ""))
                    tags = form.get("tags", [])
                    if surface and surface != base and set(tags) & {"past", "participle", "plural", "third-person", "comparative", "superlative"}:
                        db.execute("INSERT OR IGNORE INTO forms VALUES(?,?,?,?)", (surface, base, POS.get(pos, pos), json.dumps(tags)))
            # Inflection-only pages must lead to the lemma, not stop at 'past tense of ...'.
            if base and base != term:
                continue
            for rank, sense in enumerate(item.get("senses", [])):
                glosses = sense.get("glosses", [])
                if not glosses:
                    continue
                examples = [ex["text"] for ex in sense.get("examples", []) if ex.get("text") and not ex.get("ref")]
                synonyms = [s["word"] for s in sense.get("synonyms", []) if s.get("word")]
                definition, examples, synonyms = revise_learner_fields(term, " ".join(glosses), examples, synonyms)
                modal = "modal" in sense.get("raw_tags", []) or "Modal auxiliary verbs" in sense.get("categories", [])
                priority = 0 if pos in FUNCTION_POS or modal else 1
                url = "https://simple.wiktionary.org/wiki/" + quote(item["word"].replace(" ", "_"), safe="")
                db.execute("INSERT INTO entries(term,pos,definition,examples,synonyms,rank,priority,source_url) VALUES(?,?,?,?,?,?,?,?)",
                    (term, POS.get(pos, pos), definition, json.dumps(examples), json.dumps(synonyms), rank, priority, url))
    db.commit()
    counts = {"headwords": db.execute("SELECT count(DISTINCT term) FROM entries").fetchone()[0],
              "senses": db.execute("SELECT count(*) FROM entries").fetchone()[0],
              "forms": db.execute("SELECT count(*) FROM forms").fetchone()[0]}
    db.execute("VACUUM")
    db.close()
    temporary.replace(destination)
    info = {"version": "Simple English Wiktionary dump 2026-10-02; extracted 2026-11-02",
            "license": "CC-BY-SA-4.0", "authors": "Simple English Wiktionary contributors; extracted by Wiktextract / Kaikki.org",
            "source": "https://kaikki.org/simplewiktionary/rawdata.html",
            "archive_url": "https://kaikki.org/simplewiktionary/raw-wiktextract-data.jsonl.gz",
            "archive": ARCHIVE, "sha256": SHA256,
            "transformation": "English-only plain glosses and unattributed examples; indexed explicit inflections; omit inflection-only pages and affixes; retain per-entry source links; correct the vandalized rule sense and wording in local, model, policy and progress.", **counts}
    return info


def main():
    info = build()
    path = ROOT / "lingolite/data/manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["simple_english"] = info
    manifest["outputs"]["simple_english.sqlite3"] = hashlib.sha256((path.parent / "simple_english.sqlite3").read_bytes()).hexdigest()
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
