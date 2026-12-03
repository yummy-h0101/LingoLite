from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from .learner_quality import is_revised_learner_definition, revise_learner_fields
from .models import Capability, DICTIONARY_CAPABILITIES, DictionarySourceResult, Entry, LookupResult, Sense

DATA_DIR = Path(__file__).resolve().parent / "data"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("_", " ")
    return " ".join(text.casefold().split()).strip("\"'“”‘.,!?;:()[]{} ")


def select_dictionary_source(base, sources, preferred):
    hits = sorted((source for source in sources if source.entries),
                  key=lambda source: source.source_id != preferred)
    if not hits:
        return base
    primary = hits[0]
    return replace(base, entries=primary.entries, message="", source_id=primary.source_id,
                   source_provider=primary.source_provider, source_attribution=primary.source_attribution,
                   alternate_sources=tuple(hits[1:]))


class DictionaryProvider(Protocol):
    capabilities: frozenset[Capability]

    def lookup(self, text: str) -> LookupResult: ...


RULES = {
    "n": (("s", ""), ("ses", "s"), ("ves", "f"), ("xes", "x"), ("zes", "z"),
          ("ches", "ch"), ("shes", "sh"), ("men", "man"), ("ies", "y")),
    "v": (("s", ""), ("ies", "y"), ("es", "e"), ("es", ""), ("ed", "e"),
          ("ed", ""), ("ing", "e"), ("ing", "")),
    "a": (("er", ""), ("est", ""), ("er", "e"), ("est", "e")),
    "r": (),
}


class OfflineDictionary:
    capabilities = DICTIONARY_CAPABILITIES

    def __init__(self, data_dir: Path = DATA_DIR, learner_first=True):
        self.data_dir = Path(data_dir)
        self.learner_first = learner_first

    def _connect(self, filename: str) -> sqlite3.Connection:
        # Fresh connections per request: safe for a worker thread, no mutable cache.
        path = (self.data_dir / filename).resolve()
        if not path.is_file():
            raise FileNotFoundError("离线词库缺失，请重新安装或执行 scripts/build_dictionary.py。")
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        return db

    def lookup(self, text: str) -> LookupResult:
        term = normalize(text)
        if not term:
            return LookupResult(text, message="输入一个英语单词或短语。")
        if len(term) > 120 or len(term.split()) > 8 or "\n" in text.strip():
            return LookupResult(text, message="首版提供词典查询，暂不支持整句翻译。请缩小到单词或短语。")
        if not re.fullmatch(r"[a-z0-9][a-z0-9 '\-./]*", term):
            return LookupResult(text, message="首版支持英语查词，请输入英语单词或短语。")
        learner = self._learner_entries(term)
        wordnet = self._wordnet_entries(term) if (self.data_dir / "wordnet.sqlite3").is_file() or not (self.data_dir / "simple_english.sqlite3").is_file() else []
        sources = []
        for key, title, entries, attribution in (
            ("simple", "Simple English Wiktionary", learner, "Simple English Wiktionary contributors · CC BY-SA 4.0"),
            ("wordnet", "WordNet 3.0", wordnet, "WordNet © 2006 Princeton University"),
        ):
            if entries:
                complete = tuple(replace(entry, pronunciation=self.pronunciation(entry.headword)) for entry in entries)
                sources.append(DictionarySourceResult(key, title, complete, attribution))
        empty = LookupResult(text, message="离线词库未收录该词或短语。可检查拼写或查询更短的表达。")
        return select_dictionary_source(empty, sources, "simple" if self.learner_first else "wordnet")

    def _wordnet_entries(self, term):
        with closing(self._connect("wordnet.sqlite3")) as db:
            candidates: dict[str, set[str]] = {}
            exact = db.execute("SELECT DISTINCT pos FROM entries WHERE term=?", (term,)).fetchall()
            if exact:
                candidates[term] = {row["pos"] for row in exact}
            for row in db.execute("SELECT lemma,pos FROM forms WHERE form=?", (term,)):
                candidates.setdefault(row["lemma"], set()).add(row["pos"])
            for pos, rules in RULES.items():
                for suffix, replacement in rules:
                    if term.endswith(suffix) and len(term) > len(suffix) + 1:
                        stem = term[:-len(suffix)]
                        variants = [stem + replacement]
                        if suffix in ("ing", "ed") and len(stem) > 2 and stem[-1] == stem[-2]:
                            variants.append(stem[:-1] + replacement)
                        for lemma in variants:
                            if db.execute("SELECT 1 FROM entries WHERE term=? AND pos=?", (lemma, pos)).fetchone():
                                candidates.setdefault(lemma, set()).add(pos)
            entries = []
            for lemma, positions in candidates.items():
                rows = db.execute("""
                    SELECT s.* FROM entries e JOIN senses s ON s.id=e.sense_id
                    WHERE e.term=? ORDER BY e.rank, CASE e.pos WHEN 'n' THEN 0 WHEN 'v' THEN 1 ELSE 2 END
                """, (lemma,)).fetchall()
                senses = tuple(Sense(row["id"], row["pos"], row["definition"],
                                     tuple(json.loads(row["examples"])), tuple(json.loads(row["synonyms"])))
                               for row in rows if row["pos"] in positions)
                if senses:
                    entries.append(Entry(lemma, "exact" if lemma == term else "inflection", senses,
                                         self.hints(lemma)))
            return entries

    def _learner_entries(self, term):
        if not (self.data_dir / "simple_english.sqlite3").is_file():
            return []
        with closing(self._connect("simple_english.sqlite3")) as db:
            exact = db.execute("SELECT * FROM entries WHERE term=? ORDER BY priority,rank,id", (term,)).fetchall()
            forms = db.execute("SELECT lemma,pos FROM forms WHERE form=? ORDER BY lemma,pos LIMIT 16", (term,)).fetchall()
            groups = {term: exact} if exact else {}
            for form in forms:
                rows = db.execute("SELECT * FROM entries WHERE term=? AND pos=? ORDER BY priority,rank,id",
                                  (form["lemma"], form["pos"])).fetchall()
                groups.setdefault(form["lemma"], []).extend(rows)
        result = []
        for lemma, rows in groups.items():
            if not rows:
                continue
            unique = {row["id"]: row for row in rows}
            senses = []
            for row in unique.values():
                definition, examples, synonyms = revise_learner_fields(
                    lemma, row["definition"], tuple(json.loads(row["examples"])), tuple(json.loads(row["synonyms"])))
                attribution = "Simple English Wiktionary contributors · CC BY-SA 4.0 · " + row["source_url"]
                if is_revised_learner_definition(lemma, definition):
                    attribution += " · LingoLite 校订"
                senses.append(Sense(f"simple:{row['id']}", row["pos"], definition, examples, synonyms, attribution))
            result.append(Entry(lemma, "exact" if lemma == term else "inflection", tuple(senses), self.hints(lemma)))
        # A participial adjective can hide the verb behind it ('taken', 'preferred').
        # Preserve independent nouns/verbs such as saw/found; both readings remain available.
        if result and result[0].headword == term and all(s.part_of_speech == "a" for s in result[0].senses):
            verbs = {row["lemma"] for row in forms if row["pos"] == "v"}
            index = next((i for i, entry in enumerate(result) if entry.headword in verbs and any(s.part_of_speech == "v" for s in entry.senses)), None)
            if index is not None:
                result.insert(0, result.pop(index))
        return result

    def pronunciation(self, term: str) -> str:
        if not (self.data_dir / "bilingual.sqlite3").is_file():
            return ""
        with closing(self._connect("bilingual.sqlite3")) as db:
            # Older installed dictionaries can still be used without this index.
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='pronunciations'").fetchone():
                return ""
            row = db.execute("SELECT phonetic FROM pronunciations WHERE term=?", (normalize(term),)).fetchone()
            return row[0] if row else ""

    def hints(self, term: str, pos=None) -> tuple[str, ...]:
        return self._bilingual_hints(term, pos) or self._cedict_hints(term)

    def _bilingual_hints(self, term, pos=None):
        if (self.data_dir / "bilingual.sqlite3").is_file():
            with closing(self._connect("bilingual.sqlite3")) as db:
                row = db.execute("SELECT translation FROM entries WHERE term=?", (normalize(term),)).fetchone()
            if row:
                lines = tuple(line.strip() for line in row[0].replace('\\n', '\n').splitlines() if line.strip())
                patterns = {"n": r"^(?:n|num)\.", "v": r"^(?:v|vt|vi)[. &]", "a": r"^(?:a|adj)\.",
                            "r": r"^(?:adv|ad)\.", "prep": r"^prep\.", "pron": r"^pron\.", "conj": r"^conj\."}
                aligned = tuple(line for line in lines if pos in patterns and re.search(patterns[pos], line, re.I))
                return (aligned or lines)[:8]
        return ()

    def _cedict_hints(self, term):
        if not (self.data_dir / "chinese_hints.sqlite3").is_file():
            return ()
        with closing(self._connect("chinese_hints.sqlite3")) as db:
            rows = db.execute("""SELECT DISTINCT simplified FROM hints WHERE term=?
                                 ORDER BY length(simplified),simplified LIMIT 8""", (term,))
            return tuple(row[0] for row in rows)

    def exact_terms(self, terms) -> set[str]:
        keys = list(dict.fromkeys(normalize(term) for term in terms))
        found = set()
        with closing(self._connect("wordnet.sqlite3")) as db:
            for start in range(0, len(keys), 400):
                batch = keys[start:start+400]
                placeholders = ",".join("?" for _ in batch)
                if batch:
                    found.update(row[0] for row in db.execute(f"SELECT DISTINCT term FROM entries WHERE term IN ({placeholders})", batch))
        if (self.data_dir / "simple_english.sqlite3").is_file():
            with closing(self._connect("simple_english.sqlite3")) as db:
                for start in range(0, len(keys), 400):
                    batch = keys[start:start+400]
                    if batch:
                        found.update(row[0] for row in db.execute("SELECT DISTINCT term FROM entries WHERE term IN (" + ",".join("?" for _ in batch) + ")", batch))
        return found

