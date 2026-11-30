"""Indexed, attested multilingual senses. No runtime downloads or generated glosses."""
from contextlib import closing
from dataclasses import replace
import json
import sqlite3
from urllib.parse import quote

from .dictionary import normalize
from .languages import language_name
from .models import Capability, Entry, LookupResult, Sense


class MultilingualLexicon:
    def __init__(self, data_dir):
        self.path = data_dir / "multilingual.sqlite3"

    def lookup(self, text, source, target):
        term = normalize(text)
        entries = []
        if self.path.is_file() and term:
            with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                candidates = [term] + [r[0] for r in db.execute(
                    "SELECT DISTINCT lemma FROM forms WHERE language=? AND form=? LIMIT 12", (source, term))]
                for lemma in dict.fromkeys(candidates):
                    rows = db.execute("SELECT * FROM senses WHERE language=? AND definition_language=? AND term=? ORDER BY rank,id LIMIT 24",
                                      (source, target, lemma)).fetchall()
                    if not rows:
                        continue
                    metadata = db.execute("SELECT pronunciation,grammar FROM metadata WHERE language=? AND term=? LIMIT 1",
                                          (source, lemma)).fetchone()
                    senses = tuple(Sense("wikdict:" + str(r["id"]), r["pos"], r["definition"],
                                         tuple(json.loads(r["examples"])) if "examples" in r.keys() else (),
                                         source=self.attribution(r)) for r in rows)
                    entries.append(Entry(rows[0]["display"], "exact" if lemma == term else "inflection", senses,
                                         pronunciation=metadata[0] if metadata else "",
                                         grammar=metadata[1] if metadata else ""))
        return LookupResult(text, tuple(entries), source_language=source, target_language=target,
            available_capabilities=frozenset({Capability.WORD_LOOKUP, Capability.PHRASE_LOOKUP, Capability.DICTIONARY_DEFINITION}),
            source_provider="WikDict · offline", source_attribution="Wiktionary contributors / DBnary / WikDict · CC BY-SA 4.0",
            message="" if entries else f"离线词典暂无{language_name(source)} → {language_name(target)}的对应释义。可导入此语言方向的 MDX / StarDict 词典。")

    @staticmethod
    def attribution(row):
        value = row["source"]
        if value == "cedict":
            return "CC-CEDICT / MDBG contributors · CC BY-SA 4.0 · https://www.mdbg.net/chinese/dictionary?page=cc-cedict"
        if value == "wikdict" or value.startswith("kaikki:"):
            edition = value.split(":", 1)[1] if value.startswith("kaikki:") else row["language"]
            provider = "Kaikki" if value.startswith("kaikki:") else "WikDict"
            return f"Wiktionary contributors / {provider} · CC BY-SA 4.0 · https://{edition}.wiktionary.org/wiki/" + quote(row["display"])
        return value

    def exact_terms(self, terms, source):
        if not self.path.is_file():
            return set()
        keys = list(dict.fromkeys(normalize(t) for t in terms))
        found = set()
        with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            for start in range(0, len(keys), 350):
                batch = keys[start:start+350]
                if batch:
                    found.update(r[0] for r in db.execute("SELECT DISTINCT term FROM senses WHERE language=? AND term IN (" +
                        ",".join("?" for _ in batch) + ")", [source, *batch]))
        return found
