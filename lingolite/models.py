from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Capability(StrEnum):
    WORD_LOOKUP = "word_lookup"
    PHRASE_LOOKUP = "phrase_lookup"
    ENGLISH_DEFINITION = "english_definition"
    DICTIONARY_DEFINITION = "dictionary_definition"
    SENTENCE_TRANSLATION = "sentence_translation"
    READING_GUIDE = "reading_guide"
    SENTENCE_EXPLANATION = "sentence_explanation"


DICTIONARY_CAPABILITIES = frozenset({Capability.WORD_LOOKUP, Capability.PHRASE_LOOKUP,
                                   Capability.ENGLISH_DEFINITION})


@dataclass(frozen=True)
class Sense:
    id: str
    part_of_speech: str
    definition: str
    examples: tuple[str, ...] = ()
    synonyms: tuple[str, ...] = ()
    source: str = "WordNet 3.0"


@dataclass(frozen=True)
class Entry:
    headword: str
    match: str  # exact | inflection
    senses: tuple[Sense, ...]
    chinese_hints: tuple[str, ...] = ()
    pronunciation: str = ""
    grammar: str = ""


@dataclass(frozen=True)
class DictionarySourceResult:
    source_id: str
    source_provider: str
    entries: tuple[Entry, ...]
    source_attribution: str


@dataclass(frozen=True)
class LookupResult:
    source_text: str
    entries: tuple[Entry, ...] = ()
    message: str = ""
    source_language: str = "en"
    target_language: str = "en"
    source_provider: str = "WordNet 3.0 · offline"
    source_attribution: str = "WordNet © 2006 Princeton University"
    available_capabilities: frozenset[Capability] = DICTIONARY_CAPABILITIES
    kind: str = "word"
    translation: str | None = None
    reading_guide: ReadingGuide | None = None
    view: str = "native"
    english_explanation: str | None = None
    learning_explanation: str | None = None
    source_id: str = ""
    alternate_sources: tuple[DictionarySourceResult, ...] = ()


@dataclass(frozen=True)
class Clause:
    role: str
    text: str
    note: str = ""


@dataclass(frozen=True)
class GlossaryItem:
    term: str
    definition: str
    part_of_speech: str = ""
    source: str = "WordNet 3.0"


@dataclass(frozen=True)
class FragmentTranslation:
    display: str
    definition: str = ""
    span: tuple[int, int] | None = None
    source: str = ""


@dataclass(frozen=True)
class ReadingGuide:
    clauses: tuple[Clause, ...] = ()
    expressions: tuple[GlossaryItem, ...] = ()
    grammar_notes: tuple[str, ...] = ()
    source: str = "WordNet + grammar rules"
    limitations: str = "Reading aids, not a complete paraphrase. Dictionary senses are candidates."
    main_spans: tuple[tuple[int, int], ...] = ()
    connector_spans: tuple[tuple[int, int], ...] = ()
    fragment_spans: tuple[tuple[int, int], ...] = ()
    structure_notice: str = ""
    word_parts: tuple[tuple[int, str], ...] = ()


@dataclass
class LearnerProfile:
    native_language: str = "zh"
    target_language: str = "en"
    proficiency: str = "B1"
    explanation_language: str = "en"
    explanation_level: int = 2
    automatic: bool = False
    store_progress: bool = True


@dataclass(frozen=True)
class Presentation:
    entry: Entry
    primary: Sense
    example: str | None
    show_native: bool
    level: int
    reason: str = "Manual setting"

