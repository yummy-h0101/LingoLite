"""Add attested Chinese/Japanese definitions, usage examples and readings."""
from pathlib import Path
from urllib.parse import quote
import gzip
import hashlib
import json

from lingolite.dictionary import normalize
from download_native_dictionaries import SOURCES

ROOT = Path(__file__).resolve().parents[1]
POS = {"noun": "n", "verb": "v", "adj": "a", "adv": "r", "prep": "prep", "pron": "pron", "conj": "conj"}


def enrich(db):
    db.execute("ALTER TABLE senses ADD COLUMN examples TEXT DEFAULT '[]'")
    sources = {}
    for edition in ("ja", "zh"):
        file = ROOT / f"data/{edition}wiktionary-20261101.jsonl.gz"
        with file.open("rb") as raw:
            checksum = hashlib.file_digest(raw, "sha256").hexdigest()
        sources[file.name] = {"url": SOURCES[edition], "sha256": checksum,
            "dump": "2026-11-01", "extract": "2026-11-02", "definition_language": edition}
        count = 0
        with gzip.open(file, "rt", encoding="utf-8") as stream:
            for line in stream:
                entry = json.loads(line)
                source = entry.get("lang_code")
                if source not in {"zh", "ja", "de", "en"}:
                    continue
                word = entry.get("word", "")
                term = normalize(word)
                if not term or len(term) > 120:
                    continue
                pos = POS.get(entry.get("pos", ""), entry.get("pos", ""))
                attribution = "Wiktionary contributors / Kaikki · CC BY-SA 4.0 · " + f"https://{edition}.wiktionary.org/wiki/" + quote(word)
                readings = [s["ipa"] for s in entry.get("sounds", []) if s.get("ipa")]
                readings = [s["zh_pron"] for s in entry.get("sounds", []) if s.get("zh_pron") and "Pinyin" in s.get("tags", [])] + readings
                readings += [f["form"] for f in entry.get("forms", []) if f.get("form") and set(f.get("tags", [])) & {"hiragana", "katakana", "romanization", "transliteration"}]
                if readings:
                    pronunciation = " · ".join(dict.fromkeys(readings))[:350]
                    db.execute("INSERT INTO metadata VALUES(?,?,?,?) ON CONFLICT(language,term) DO UPDATE SET pronunciation=CASE WHEN pronunciation='' THEN excluded.pronunciation ELSE pronunciation END",
                               (source, term, pronunciation, pos))
                for form in entry.get("forms", []):
                    if form.get("form") and form["form"] != word and not set(form.get("tags", [])) & {"romanization", "transliteration"}:
                        db.execute("INSERT OR IGNORE INTO forms VALUES(?,?,?)", (source, normalize(form["form"]), term))
                for sense in entry.get("senses", []):
                    glosses = sense.get("glosses", [])
                    if not glosses:
                        continue
                    labels = [str(t) for t in sense.get("tags", []) if t not in {"no-gloss", "form-of", "alt-of"}]
                    labels += sense.get("raw_tags", []) + sense.get("topics", [])
                    definition = ("〔" + " / ".join(labels[:5]) + "〕 " if labels else "") + "；".join(glosses)
                    examples = [e["text"] for e in sense.get("examples", []) if e.get("text") and not e.get("ref") and len(e["text"]) <= 300][:3]
                    db.execute("INSERT OR IGNORE INTO senses(language,definition_language,term,display,pos,definition,rank,source,examples) VALUES(?,?,?,?,?,?,?,?,?)",
                        (source, edition, term, word, pos, definition, -1, attribution, json.dumps(examples, ensure_ascii=False)))
                    count += 1
                    for form in sense.get("form_of", []) + sense.get("alt_of", []):
                        if form.get("word"):
                            db.execute("INSERT OR IGNORE INTO forms VALUES(?,?,?)", (source, term, normalize(form["word"])))
        db.commit()
        print(f"Indexed native {edition}: {count} senses", flush=True)
    return sources
