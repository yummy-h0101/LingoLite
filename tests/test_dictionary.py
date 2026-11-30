import hashlib
import json

import pytest

from lingolite.dictionary import DATA_DIR, OfflineDictionary, normalize
from lingolite.models import Capability


@pytest.fixture
def dictionary():
    return OfflineDictionary()


@pytest.mark.parametrize("text", ["hello", "curious", "dictionary", "learn", "privacy", "serendipity"])
def test_real_english_definitions(dictionary, text):
    result = dictionary.lookup(text)
    assert result.entries
    assert result.entries[0].headword == text
    assert result.entries[0].match == "exact"
    assert result.entries[0].senses[0].definition
    assert Capability.ENGLISH_DEFINITION in result.available_capabilities


@pytest.mark.parametrize(("text", "lemma"), [("went", "go"), ("running", "run"),
    ("children", "child"), ("studies", "study"), ("stopped", "stop"), ("better", "good")])
def test_inflections(dictionary, text, lemma):
    assert lemma in [entry.headword for entry in dictionary.lookup(text).entries]


def test_ambiguity_keeps_exact_word(dictionary):
    result = dictionary.lookup("saw")
    assert result.entries[0].headword == "saw"
    assert "see" in [e.headword for e in result.entries]
    assert result.entries[0].match == "exact"


@pytest.mark.parametrize("text", ["take off", "ice cream", "look up", "in fact"])
def test_phrase_exact_match(dictionary, text):
    result = dictionary.lookup(text)
    assert result.entries[0].headword == text
    assert result.entries[0].match == "exact"


def test_examples_are_bound_to_sense():
    # These glosses and examples are from WordNet's entry for "curious".
    result = OfflineDictionary(learner_first=False).lookup("curious")
    sense = next(s for s in result.entries[0].senses if "eager to investigate" in s.definition)
    assert any("curious" in example for example in sense.examples)
    assert "curious hybrid accent" not in " ".join(sense.examples)


def test_normalization():
    assert normalize("  ‘TAKE_OFF!’  ") == "take off"
    assert normalize("It’s") == "it's"


@pytest.mark.parametrize("text", ["zzyyxxnonexistent", "你好", "", "word\nword", "word " * 30])
def test_unavailable_and_unsupported(dictionary, text):
    result = dictionary.lookup(text)
    assert not result.entries
    assert result.message


def test_chinese_hints_are_optional(dictionary):
    assert any("喂" in hint or "你好" in hint for hint in dictionary.lookup("hello").entries[0].chinese_hints)
    assert dictionary.hints("nonexistent_word") == ()


def test_missing_database_has_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="词库缺失"):
        OfflineDictionary(tmp_path).lookup("hello")


def test_missing_hints_does_not_break_english(tmp_path):
    import shutil
    shutil.copy(DATA_DIR / "wordnet.sqlite3", tmp_path)
    result = OfflineDictionary(tmp_path).lookup("hello")
    assert result.entries and result.entries[0].chinese_hints == ()


def test_bundled_data_checksums():
    manifest = json.loads((DATA_DIR / "manifest.json").read_text())
    for name, expected in manifest["outputs"].items():
        assert hashlib.sha256((DATA_DIR / name).read_bytes()).hexdigest() == expected
    assert manifest["wordnet"]["headwords"] > 100000

