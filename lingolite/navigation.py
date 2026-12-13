"""Bounded, synchronous, offline definition navigation. Never follows links itself."""
from __future__ import annotations
from collections import OrderedDict
from dataclasses import dataclass, replace
import sqlite3
import re

from .contextual import overlaps, phrase_at, word_cue
from .brand import NAME_EN
from .dictionary import OfflineDictionary, normalize
from .models import Sense


PART_OF_SPEECH_NAMES = {"n": "名词", "v": "动词", "a": "形容词", "r": "副词"}
CONTEXT_SOURCE = f"{NAME_EN} 离线搭配规则"


def dictionary_editions(result):
    """Keep the displayed book and the other matching books independently selectable."""
    return (result, *(replace(result, source_id=book.source_id, source_provider=book.source_provider,
                              source_attribution=book.source_attribution, entries=book.entries,
                              alternate_sources=(), message="") for book in result.alternate_sources))


@dataclass(frozen=True)
class GlossEntry:
    key: str
    definition: str
    found: bool
    source: str = ""
    chinese_hints: tuple[str, ...] = ()
    senses: tuple = ()
    source_language: str = "en"
    definition_language: str = "en"
    pronunciation: str = ""
    book_title: str = ""
    other_books: tuple[GlossEntry, ...] = ()
    recommended_index: int | None = None
    context_reason: str = ""
    context_chinese: str = ""
    headword: str = ""
    context_span: tuple[int, int] | None = None

    @classmethod
    def from_result(cls, result, part_of_speech=""):
        entry = next((entry for entry in result.entries if part_of_speech and
                      any(sense.part_of_speech == part_of_speech for sense in entry.senses)), result.entries[0])
        sense = entry.senses[0]
        return cls(normalize(entry.headword), sense.definition, True, sense.source,
                   entry.chinese_hints, entry.senses, result.source_language, result.target_language,
                   entry.pronunciation, result.source_provider, headword=entry.headword)


@dataclass
class GlossVisit:
    term: str
    entry: GlossEntry
    selected_span: tuple[int, int] | None = None
    scroll: int = 0
    sense_index: int = 0
    book_index: int = 0

    @property
    def active_entry(self):
        return self.entry.other_books[self.book_index - 1] if self.book_index else self.entry

    @property
    def definition(self):
        entry = self.active_entry
        return entry.senses[self.sense_index].definition if entry.senses else entry.definition


def contextual_entry(term, definition, cue, books, *, pronunciation="", span=None):
    sense_id = ":".join(filter(None, ("context", term, cue.sense_key)))
    sense = Sense(sense_id, cue.part_of_speech or "phrase", definition, source=CONTEXT_SOURCE)
    return GlossEntry(term, definition, True, CONTEXT_SOURCE, senses=(sense,), book_title=CONTEXT_SOURCE,
                      pronunciation=pronunciation, other_books=tuple(replace(book, other_books=()) for book in books),
                      recommended_index=0, context_reason=cue.reason, context_chinese=cue.chinese,
                      context_span=span)


class DefinitionTrail:
    MAX_HISTORY = 16
    MAX_CACHE = 64

    def __init__(self, dictionary=None):
        self.dictionary = dictionary or OfflineDictionary()
        self.pages: list[GlossVisit] = []
        self.cache: OrderedDict[str, GlossEntry] = OrderedDict()

    @property
    def current(self):
        return self.pages[-1] if self.pages else None

    def resolve(self, term, source_language="en", definition_language="en", *, part_of_speech=""):
        key = normalize(term)
        if not key or len(key) > 120:
            raise ValueError("请选择一个单词或短语。")
        cache_key = (source_language, definition_language, key, part_of_speech)
        if cache_key in self.cache:
            self.cache.move_to_end(cache_key)
            return self.cache[cache_key]
        try:
            multilingual = getattr(self.dictionary, "lookup_languages", None)
            result = multilingual(term, source_language, definition_language) if multilingual else self.dictionary.lookup(term)
        except (OSError, sqlite3.Error) as error:
            raise RuntimeError("Offline dictionary unavailable") from error
        if result.entries:
            primary, *others = (GlossEntry.from_result(book, part_of_speech) for book in dictionary_editions(result))
            value = replace(primary, other_books=tuple(others))
        else:
            value = GlossEntry(key, "词典暂未收录这个词。", False, source_language=source_language, definition_language=definition_language)
        self.cache[cache_key] = value
        while len(self.cache) > self.MAX_CACHE:
            self.cache.popitem(last=False)
        return value

    def resolve_in_context(self, term, text, span, source_language, definition_language, *, part_of_speech=""):
        if (source_language, definition_language) != ("en", "en"):
            return self.resolve(term, source_language, definition_language)
        match = phrase_at(text, span, part_of_speech=part_of_speech)
        if match:
            cue = match.cue
            entry = self.resolve(match.term)
            books = (entry, *entry.other_books) if entry.found else ()
            if not match.certain:
                alternatives = tuple(replace(book, other_books=()) for book in books)
                return GlossEntry(match.term, match.definition, True, CONTEXT_SOURCE,
                                  book_title=CONTEXT_SOURCE, other_books=alternatives,
                                  context_reason=cue.reason, context_chinese=cue.chinese, context_span=match.span)
            for book_index, book in enumerate(books):
                if (len(book.senses) == 1 and not book.senses[0].id.startswith("local:")
                        and re.search(cue.definition_pattern, book.senses[0].definition, re.I)):
                    alternatives = tuple(replace(b, other_books=()) for i, b in enumerate(books) if i != book_index)
                    return replace(book, recommended_index=0, context_reason=cue.reason,
                                   context_chinese=cue.chinese, other_books=alternatives, context_span=match.span)
            return contextual_entry(match.term, match.definition, cue, books, span=match.span)
        entry = self.resolve(term, part_of_speech=part_of_speech)
        cue = word_cue(entry.key, text, span)
        books = (entry, *entry.other_books) if entry.found else ()
        if cue:
            for book_index, book in enumerate(books):
                index = next((i for i, sense in enumerate(book.senses)
                              if sense.part_of_speech == cue.part_of_speech
                              and re.search(cue.definition_pattern, sense.definition, re.I)), None)
                if index is not None:
                    preferred = replace(book, recommended_index=index, context_reason=cue.reason,
                                        context_chinese=cue.chinese, other_books=())
                    alternatives = tuple(replace(b, other_books=()) for i, b in enumerate(books) if i != book_index)
                    return replace(preferred, other_books=alternatives)
            if cue.fallback_definition:
                return contextual_entry(entry.key, cue.fallback_definition, cue, books,
                                        pronunciation=entry.pronunciation)
            return replace(entry, context_reason="原句有语境线索，但现有词典没有可核对的对应义项。")
        if part_of_speech in PART_OF_SPEECH_NAMES:
            for index, book in enumerate(books):
                matching = tuple(sense for sense in book.senses if sense.part_of_speech == part_of_speech)
                if not matching:
                    continue
                senses = matching + tuple(sense for sense in book.senses if sense.part_of_speech != part_of_speech)
                alternatives = tuple(replace(other, other_books=()) for i, other in enumerate(books) if i != index)
                position = PART_OF_SPEECH_NAMES[part_of_speech]
                reason = f"句法提示为{position}，已将同词性义项排在前面。请结合上下文选择。"
                recommendation = overlaps(normalize(term), text, span, matching)
                if recommendation:
                    recommended_index, evidence = recommendation
                    return replace(book, senses=senses, definition=senses[0].definition, other_books=alternatives,
                                   recommended_index=recommended_index, context_reason=evidence)
                return replace(book, senses=senses, definition=senses[0].definition, other_books=alternatives,
                               context_reason=reason)
        if (match := overlaps(normalize(term), text, span, entry.senses)):
            index, reason = match
            return replace(entry, recommended_index=index, context_reason=reason)
        if entry.found:
            return replace(entry, context_reason="当前句的线索不足以确定具体词义，可切换义项比较。")
        return entry

    def open(self, term, entry, root=False):
        if root:
            self.pages.clear()
        for index, page in enumerate(self.pages):
            if (page.entry.key, page.entry.source_language, page.entry.definition_language) == (entry.key, entry.source_language, entry.definition_language):
                # A→B→A returns to A instead of growing another recursive layer.
                self.pages[index+1:] = []
                page.term = term
                return page
        page = GlossVisit(term, entry, sense_index=entry.recommended_index or 0)
        self.pages.append(page)
        if len(self.pages) > self.MAX_HISTORY:
            del self.pages[0]
        return page

    def back(self):
        if self.pages:
            self.pages.pop()
        return self.current

    def clear(self):
        self.pages.clear()
        self.cache.clear()
