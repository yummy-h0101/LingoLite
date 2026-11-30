"""Convert pinned WikDict data into a compact language-indexed offline lexicon."""
from pathlib import Path
from collections import Counter
from urllib.parse import quote
import hashlib
import json
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lingolite.dictionary import normalize
from download_multilingual import BASE, LANGUAGES

POS = {"Substantiv": "n", "Verb": "v", "Adjektiv": "a", "Adverb": "r", "Noun": "n",
       "noun": "n", "verb": "v", "adjective": "a", "adverb": "r", "名詞": "n", "動詞": "v"}


def build():
    destination = ROOT / "lingolite/data/multilingual.sqlite3"
    pending = destination.with_suffix(".pending")
    pending.unlink(missing_ok=True)
    db = sqlite3.connect(pending)
    db.executescript("""
        CREATE TABLE senses(id INTEGER PRIMARY KEY, language TEXT, definition_language TEXT,
            term TEXT, display TEXT, pos TEXT, definition TEXT, rank INTEGER, source TEXT);
        CREATE UNIQUE INDEX unique_sense ON senses(language,definition_language,term,pos,definition);
        CREATE TABLE metadata(language TEXT, term TEXT, pronunciation TEXT, grammar TEXT,
            PRIMARY KEY(language,term));
        CREATE TABLE forms(language TEXT, form TEXT, lemma TEXT, PRIMARY KEY(language,form,lemma));
    """)
    sources = {}
    for a in LANGUAGES:
        for b in LANGUAGES:
            if a == b:
                continue
            file = ROOT / f"data/wikdict/{a}-{b}.sqlite3"
            sources[file.name] = {"url": BASE + file.name, "sha256": hashlib.file_digest(file.open("rb"), "sha256").hexdigest()}
            with sqlite3.connect(file) as source:
                for lexentry, number, sense, word, translations, score in source.execute(
                        "SELECT lexentry,sense_num,sense,written_rep,trans_list,score FROM translation ORDER BY score DESC"):
                    term = normalize(word)
                    if not term or len(term) > 120:
                        continue
                    category = (lexentry or "").split("__")
                    pos = POS.get(category[-2], category[-2]) if len(category) >= 3 else ""
                    url = f"https://{a}.wiktionary.org/wiki/" + quote(word)
                    attribution = "WikDict / Wiktionary contributors · CC BY-SA 4.0 · " + url
                    if sense and sense.strip():
                        db.execute("INSERT OR IGNORE INTO senses VALUES(NULL,?,?,?,?,?,?,?,?)",
                                   (a, a, term, word, pos, sense.strip(), 0, attribution))
                    if translations and translations.strip():
                        db.execute("INSERT OR IGNORE INTO senses VALUES(NULL,?,?,?,?,?,?,?,?)",
                                   (a, b, term, word, pos, translations.strip(), 1, attribution))
            db.commit()
            print(f"Indexed {a}-{b}", flush=True)
    for language in ("de", "ja", "zh"):
        headwords = {r[0] for r in db.execute("SELECT DISTINCT term FROM senses WHERE language=?", (language,))}
        file = ROOT / f"data/wikdict/{language}.sqlite3"
        sources[file.name] = {"url": BASE + file.name, "sha256": hashlib.file_digest(file.open("rb"), "sha256").hexdigest()}
        with sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True) as source:
            prefix = {"de": "deu", "ja": "jpn", "zh": "zho"}[language] + "/%"
            for word, pos, gender, pronunciation in source.execute("SELECT written_rep,part_of_speech,gender,pronun_list FROM entry ORDER BY (lexentry LIKE ?) DESC", (prefix,)):
                key = normalize(word)
                if key in headwords:
                    db.execute("INSERT OR IGNORE INTO metadata VALUES(?,?,?,?)", (language, key, pronunciation or "", " · ".join(str(v) for v in (pos, gender) if v)))
            # Join explicit inflections to their attested lemma; never guess German/Japanese suffixes.
            columns = {r[1] for r in source.execute("PRAGMA table_info(form)")}
            if "other_written" in columns:
                for forms, lemma in source.execute("SELECT f.other_written,e.written_rep FROM form f JOIN entry e ON e.lexentry=f.lexentry WHERE f.other_written IS NOT NULL"):
                    if normalize(lemma) not in headwords:
                        continue
                    for form in forms.split(" | "):
                        form = re.sub(r"^\([^)]*\)\s*", "", form)
                        if normalize(form) and normalize(form) != normalize(lemma):
                            db.execute("INSERT OR IGNORE INTO forms VALUES(?,?,?)", (language, normalize(form), normalize(lemma)))
        db.commit()
        print("Indexed metadata " + language, flush=True)
    from enrich_native_dictionaries import enrich
    sources.update(enrich(db))
    from enrich_cedict import enrich as enrich_cedict
    sources.update(enrich_cedict(db))
    counts = {f"{a}-{b}": n for a,b,n in db.execute("SELECT language,definition_language,count(DISTINCT term) FROM senses GROUP BY language,definition_language")}
    db.execute("DROP INDEX unique_sense")
    db.execute("CREATE INDEX lookup_senses ON senses(language,definition_language,term)")
    db.execute("CREATE INDEX language_terms ON senses(language,term)")
    db.execute("ANALYZE")
    db.commit()
    db.execute("UPDATE senses SET source=CASE WHEN source LIKE '%Kaikki%' THEN 'kaikki:' || substr(source,instr(source,'https://')+8,2) WHEN source LIKE '%https://%' THEN 'wikdict' ELSE source END")
    db.commit()
    db.execute("VACUUM")
    db.close()
    pending.replace(destination)
    manifest = {"version": "WikDict 2_2026-06 + native Wiktionary 2026-11-01", "license": "CC BY-SA 4.0",
        "attribution": "Wiktionary contributors / DBnary / WikDict (Karl Bartel)",
        "source": "https://www.wikdict.com/page/download", "sources": sources, "headwords": counts,
        "transformation": "Normalize search keys; retain native senses and direct translations from each language pair, attribution, pronunciation, grammar, explicit forms. No English pivot or generated definitions.",
        "sha256": hashlib.file_digest(destination.open("rb"), "sha256").hexdigest()}
    (ROOT / "lingolite/data/multilingual-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(counts), flush=True)


if __name__ == "__main__":
    build()
