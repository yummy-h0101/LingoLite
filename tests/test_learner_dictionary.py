import hashlib
import json

import pytest

from lingolite.dictionary import OfflineDictionary, DATA_DIR
from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.storage import UserStore


@pytest.mark.parametrize("word,pos", [("of", "prep"), ("the", "det"), ("a", "det"), ("an", "det"),
    ("to", "prep"), ("and", "conj"), ("or", "conj"), ("he", "pron"), ("she", "pron"),
    ("we", "pron"), ("they", "pron"), ("you", "pron"), ("it", "pron"), ("me", "pron"),
    ("us", "pron"), ("him", "pron"), ("her", "pron"), ("his", "pron"), ("its", "pron"),
    ("should", "v"), ("would", "v"), ("could", "v")])
def test_common_function_words_precede_abbreviations_or_false_suffix_guesses(word, pos):
    entry = OfflineDictionary().lookup(word).entries[0]
    assert entry.headword == word and entry.match == "exact"
    assert entry.senses[0].part_of_speech == pos
    assert "Simple English Wiktionary" in entry.senses[0].source
    if word in {"his", "its"}:
        assert all(e.headword == word for e in OfflineDictionary().lookup(word).entries)


@pytest.mark.parametrize("word,lemma", [("texted", "text"), ("googled", "google"), ("went", "go"),
    ("taught", "teach"), ("taken", "take"), ("preferred", "prefer"), ("cancelled", "cancel")])
def test_explicit_past_forms_resolve_to_verbs_and_keep_other_meanings(word, lemma):
    result = OfflineDictionary().lookup(word)
    entry = result.entries[0]
    assert entry.headword == lemma and entry.match == "inflection"
    assert entry.senses[0].part_of_speech == "v"
    if word == "taken":
        assert any(e.headword == "taken" and any(s.part_of_speech == "a" for s in e.senses) for e in result.entries)


def test_new_learner_headwords_and_attribution_are_real_data():
    dictionary = OfflineDictionary()
    entry = dictionary.lookup("wiki").entries[0]
    assert "website" in entry.senses[0].definition and "wiki" in entry.senses[0].source
    manifest = json.loads((DATA_DIR / "manifest.json").read_text())
    path = DATA_DIR.parent.parent / "data" / manifest["simple_english"]["archive"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest["simple_english"]["sha256"]
    assert manifest["simple_english"]["forms"] > 30000


def test_nested_lookup_and_word_card_display_lemma_without_losing_sentence(app, tmp_path):
    store = UserStore(tmp_path / "words.sqlite3")
    panel = Popup(store)
    source = "She texted a friend."
    panel.set_result(LookupResult(source, kind="sentence", view="english", reading_guide=ReadingGuide()))
    panel.explain_expression("word:texted#4")
    assert panel.gloss_term.toolTip().startswith("texted → text\n")
    assert panel.result.source_text == source
    assert "Simple English Wiktionary" in panel.gloss_term.toolTip()
    panel.set_result(OfflineDictionary().lookup("texted"))
    assert panel.word.text() == "text" and "texted → text" in panel.source.toolTip()
    panel.dismiss()
    store.close()
