"""Import local dictionary text into a private, indexed database. No network or HTML execution."""
from contextlib import closing
from dataclasses import replace
from html.parser import HTMLParser
import gzip
import json
from pathlib import Path
import sqlite3
import uuid

from .dictionary import OfflineDictionary, RULES, normalize, select_dictionary_source
from .models import DictionarySourceResult, Entry, LookupResult, Sense


class PlainEntry(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "iframe", "object"}:
            self.hidden += 1
        if not self.hidden and tag in {"p", "div", "br", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "iframe", "object"}:
            self.hidden = max(0, self.hidden - 1)
        if not self.hidden and tag in {"p", "div", "li", "tr"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_entry(value):
    parser = PlainEntry()
    parser.feed(value)
    return "\n".join(line.strip() for line in "".join(parser.parts).replace("\r", "").splitlines() if line.strip()).strip()


def stardict_entries(path):
    text = path.read_text(encoding="utf-8-sig")
    if not text.startswith("StarDict's dict ifo file"):
        raise ValueError("这不是有效的 StarDict 信息文件。")
    meta = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    sequence = meta.get("sametypesequence", "")
    if sequence not in {"m", "h", "x"}:
        raise ValueError("当前支持纯文本、HTML 或 XDXF 类型的 StarDict 词库。")
    base = path.with_suffix("")
    idx_path, data_path = Path(str(base) + ".idx"), Path(str(base) + ".dict")
    def load(file, limit):
        if file.is_file():
            if file.stat().st_size > limit:
                raise ValueError("词典文件过大。")
            return file.read_bytes()
        compressed = Path(str(file) + (".gz" if file.suffix == ".idx" else ".dz"))
        with gzip.open(compressed, "rb") as source:
            value = source.read(limit + 1)
        if len(value) > limit:
            raise ValueError("词典解压后过大。")
        return value
    index, data = load(idx_path, 128 * 1024**2), load(data_path, 1024**3)
    width = 8 if meta.get("idxoffsetbits", "32") == "64" else 4
    position, count, headwords = 0, 0, []
    while position < len(index):
        end = index.index(b"\0", position)
        word = index[position:end].decode("utf-8")
        position = end + 1
        if position + width + 4 > len(index):
            raise ValueError("词典索引不完整。")
        offset = int.from_bytes(index[position:position+width], "big")
        size = int.from_bytes(index[position+width:position+width+4], "big")
        position += width + 4
        if offset + size > len(data):
            raise ValueError("词典正文与索引不匹配。")
        count += 1
        headwords.append(word)
        yield word, data[offset:offset+size].decode("utf-8"), sequence != "m"
    if count != int(meta.get("wordcount", count)):
        raise ValueError("词典条目数量与索引不匹配。")
    synonyms = Path(str(base) + ".syn")
    if synonyms.is_file():
        if synonyms.stat().st_size > 128 * 1024**2:
            raise ValueError("别名索引过大。")
        aliases, position = synonyms.read_bytes(), 0
        while position < len(aliases):
            end = aliases.index(b"\0", position)
            alias = aliases[position:end].decode("utf-8")
            target = int.from_bytes(aliases[end+1:end+5], "big")
            if end+5 > len(aliases) or target >= len(headwords):
                raise ValueError("别名索引不完整。")
            yield alias, "@@@LINK=" + headwords[target], False
            position = end + 5


def mdx_entries(path):
    from .mdx_reader import entries
    for word, value in entries(path):
        yield word, value, True


def import_dictionary(source, directory, title="", kind="english", progress=None, source_language=None, target_language=None):
    source, directory = Path(source).resolve(), Path(directory).resolve()
    from .languages import LANGUAGES
    source_language = source_language or "en"
    target_language = target_language or ("zh" if kind == "chinese" else "en")
    if source_language not in LANGUAGES or target_language not in LANGUAGES:
        raise ValueError("当前支持中文、日语、德语和英语词典。")
    if kind not in {"english", "chinese", "multilingual"}:
        raise ValueError("请选择有效的词典语言方向。")
    if source.suffix.lower() not in {".mdx", ".ifo"}:
        raise ValueError("请选择 MDX 或 StarDict .ifo 词库文件。")
    if source.stat().st_size > 2 * 1024**3:
        raise ValueError("当前支持 2 GB 以内的单个词库文件。")
    directory.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    pending, target = directory / (token + ".pending"), directory / (token + ".sqlite3")
    db = sqlite3.connect(pending)
    count = 0
    try:
        db.executescript("CREATE TABLE entries(term TEXT, display TEXT, content TEXT, redirect TEXT); CREATE INDEX word_lookup ON entries(term);")
        iterator = mdx_entries(source) if source.suffix.lower() == ".mdx" else stardict_entries(source)
        for word, raw, markup in iterator:
            term = normalize(word)
            if not term or len(term) > 120 or len(raw) > 256 * 1024:
                continue
            redirect = normalize(raw.strip()[8:]) if raw.strip().startswith("@@@LINK=") else ""
            content = "" if redirect else plain_entry(raw) if markup else raw.strip()
            if not content and not redirect:
                continue
            db.execute("INSERT INTO entries VALUES(?,?,?,?)", (term, word, content, redirect))
            count += 1
            if count % 1000 == 0 and progress:
                progress(count)
            if count > 3000000:
                raise ValueError("词库条目数量超出支持范围。")
        if not count:
            raise ValueError("词库中没有可读取的文本条目。")
        if progress:
            progress(count)
        info = {"id": token, "title": title.strip()[:100] or source.stem[:100], "kind": kind, "entries": count, "file": target.name,
                "source_language": source_language, "target_language": target_language}
        db.execute("CREATE TABLE metadata(value TEXT)")
        db.execute("INSERT INTO metadata VALUES(?)", (json.dumps(info, ensure_ascii=False),))
        db.commit()
        db.close()
        pending.replace(target)
        return info
    except Exception:
        db.close()
        pending.unlink(missing_ok=True)
        raise


def dictionary_sources(config, source, target, learner_first=True):
    books = []
    for item in config:
        pair = (item.get("source_language", "en"), item.get("target_language", "zh" if item.get("kind") == "chinese" else "en"))
        if item.get("enabled", True) and pair == (source, target):
            books.append((item["id"], item.get("title") or "本地词典"))
    if source == target == "en":
        builtins = [("simple", "Simple English Wiktionary"), ("wordnet", "WordNet 3.0")]
        books.extend(builtins if learner_first else reversed(builtins))
    else:
        if (source, target) == ("en", "zh"):
            books.append(("ecdict", "ECDICT"))
        books.append(("wikdict", "WikDict"))
    return books


class LocalDictionary(OfflineDictionary):
    def __init__(self, directory, config=(), primary_sources=None, **kwargs):
        super().__init__(**kwargs)
        self.directory = Path(directory).resolve()
        self.config = tuple(dict(item) for item in config)
        self.primary_sources = dict(primary_sources or {})

    def _select(self, base, groups, source, target):
        choices = dictionary_sources(self.config, source, target, self.learner_first)
        titles = dict(choices)
        preferred = self.primary_sources.get(f"{source}-{target}")
        if preferred not in titles:
            preferred = choices[0][0]
        by_id = {group.source_id: group for group in groups}
        ordered = [by_id[key] for key in titles if key in by_id]
        result = select_dictionary_source(base, ordered, preferred)
        if result.entries and result.source_id != preferred:
            result = replace(result, message=f"{titles[preferred]} 未返回词条，已使用 {result.source_provider}。")
        return result

    def lookup_languages(self, text, source="en", target="en"):
        from .multilingual_dictionary import MultilingualLexicon
        if source == target == "en":
            return self.lookup(text)
        lexical = MultilingualLexicon(self.data_dir).lookup(text, source, target)
        groups = [DictionarySourceResult("wikdict", lexical.source_provider, lexical.entries, lexical.source_attribution)]
        term = normalize(text)
        candidates = [term]
        if source == "en":
            english = super().lookup(text)
            for entries in (english.entries, *(g.entries for g in english.alternate_sources)):
                candidates.extend(e.headword for e in entries)
        candidates.extend(normalize(e.headword) for e in lexical.entries)
        candidates = list(dict.fromkeys(candidates))
        groups.extend(self._imported_groups(term, candidates, source, target))
        if (source, target) == ("en", "zh"):
            entries = []
            for lemma in candidates:
                hints = self._bilingual_hints(lemma)
                if hints:
                    senses = tuple(Sense(f"bilingual:{lemma}:{i}", "", hint, source="ECDICT") for i, hint in enumerate(hints))
                    entries.append(Entry(lemma, "exact" if lemma == term else "inflection", senses, pronunciation=self.pronunciation(lemma)))
            groups.append(DictionarySourceResult("ecdict", "ECDICT", tuple(entries), "ECDICT"))
        return self._select(lexical, groups, source, target)

    def native_hints(self, text, source, native, pos=None):
        if source == "en" and native == "zh":
            return self.hints(text, pos)
        result = self.lookup_languages(text, source, native)
        return tuple(s.definition for entry in result.entries for s in entry.senses)[:8]

    def exact_terms_languages(self, terms, source):
        from .multilingual_dictionary import MultilingualLexicon
        return self.exact_terms(terms) if source == "en" else MultilingualLexicon(self.data_dir).exact_terms(terms, source)

    def _read_local(self, item, candidates):
        file = (self.directory / item.get("file", "")).resolve()
        if not file.is_relative_to(self.directory) or file.suffix != ".sqlite3" or not file.is_file():
            return None
        with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
            for candidate in candidates:
                visited, current = set(), candidate
                for _ in range(8):
                    if current in visited:
                        break
                    visited.add(current)
                    rows = db.execute("SELECT content,redirect FROM entries WHERE term=? LIMIT 16", (current,)).fetchall()
                    text = "\n\n".join(dict.fromkeys(row[0] for row in rows if row[0]))
                    if text:
                        return current, text
                    current = next((row[1] for row in rows if row[1]), "")
                    if not current:
                        break
        return None

    def _imported_groups(self, term, candidates, source, target):
        groups = []
        books = dict(dictionary_sources(self.config, source, target, self.learner_first))
        for item in self.config:
            key = item["id"]
            if key not in books:
                continue
            match = self._read_local(item, candidates)
            if match:
                lemma, definition = match
                title = books[key]
                sense = Sense("local:" + key + ":" + lemma, "", definition, source="本地词典 · " + title)
                entry = Entry(lemma, "exact" if lemma == term else "inflection", (sense,),
                              self.hints(lemma) if source == target == "en" else (),
                              pronunciation=self.pronunciation(lemma) if source == "en" else "")
                groups.append(DictionarySourceResult(key, title, (entry,), sense.source))
        return groups

    def _local(self, term, kind):
        # Legacy callers seeking raw imported text (without entry enrichment).
        target = "zh" if kind == "chinese" else "en"
        books = dict(dictionary_sources(self.config, "en", target))
        result = []
        for item in self.config:
            if item["id"] in books:
                match = self._read_local(item, [term])
                if match:
                    result.append((*match, books[item["id"]]))
        return result

    def lookup(self, text):
        base = super().lookup(text)
        term = normalize(text)
        groups = []
        if base.entries:
            groups.append(DictionarySourceResult(base.source_id, base.source_provider, base.entries, base.source_attribution))
            groups.extend(base.alternate_sources)
        candidates = [term] + [entry.headword for group in groups for entry in group.entries]
        if not base.entries:
            for rules in RULES.values():
                for suffix, replacement in rules:
                    if term.endswith(suffix) and len(term) > len(suffix) + 2:
                        stem = term[:-len(suffix)]
                        candidates.append(stem + replacement)
                        if suffix in {"ed", "ing"} and len(stem) > 2 and stem[-1] == stem[-2]:
                            candidates.append(stem[:-1] + replacement)
        groups.extend(self._imported_groups(term, list(dict.fromkeys(candidates)), "en", "en"))
        return self._select(base, groups, "en", "en")

    def hints(self, term, pos=None):
        from .multilingual_dictionary import MultilingualLexicon
        term = normalize(term)
        choices = dictionary_sources(self.config, "en", "zh")
        preferred = self.primary_sources.get("en-zh")
        imports = {item["id"]: item for item in self.config}
        for key, _ in sorted(choices, key=lambda pair: pair[0] != preferred):
            if key == "ecdict":
                lines = self._bilingual_hints(term, pos)
            elif key == "wikdict":
                rows = MultilingualLexicon(self.data_dir).lookup(term, "en", "zh").entries
                lines = tuple(s.definition for entry in rows for s in entry.senses)[:8]
            else:
                match = self._read_local(imports[key], [term])
                lines = (match[1],) if match else ()
            if lines:
                return lines
        return self._cedict_hints(term)

    def exact_terms(self, terms):
        keys = list(dict.fromkeys(normalize(term) for term in terms))
        found = super().exact_terms(keys)
        for item in self.config:
            if item.get("source_language", "en") != "en" or item.get(
                "target_language", "zh" if item.get("kind") == "chinese" else "en"
            ) != "en" or not item.get("enabled", True):
                continue
            path = (self.directory / item.get("file", "")).resolve()
            if not path.is_relative_to(self.directory) or not path.is_file() or path.suffix != ".sqlite3":
                continue
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
                for start in range(0, len(keys), 400):
                    batch = keys[start:start+400]
                    if batch:
                        found.update(row[0] for row in db.execute("SELECT DISTINCT term FROM entries WHERE term IN ("+",".join("?" for _ in batch)+")", batch))
        return found
