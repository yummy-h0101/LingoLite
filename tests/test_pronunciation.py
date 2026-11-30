import html
import re
import sqlite3

import pytest

from lingolite.dictionary import OfflineDictionary
from lingolite.local_dictionary import LocalDictionary, import_dictionary
from lingolite.models import Entry, LookupResult, ReadingGuide, Sense
from lingolite.panel import Popup
from lingolite.sentences import LookupService
from lingolite.storage import UserStore
from dictionary_fixtures import mdx


@pytest.mark.parametrize("word", ["apple", "curious", "dictionary", "hello", "of"])
def test_bundled_pronunciation_survives_learner_dictionary_merge(word):
    dictionary = OfflineDictionary()
    entry = dictionary.lookup(word).entries[0]
    assert entry.pronunciation == dictionary.pronunciation(word)
    assert entry.pronunciation
    if word == "apple":
        assert entry.pronunciation == "ˈæpl"


def test_inflection_pronunciation_belongs_to_displayed_lemma():
    dictionary = OfflineDictionary()
    entry = dictionary.lookup("texted").entries[0]
    assert entry.headword == "text" and entry.match == "inflection"
    assert entry.pronunciation == "tekst"


def test_legacy_or_missing_pronunciation_index_remains_usable(tmp_path):
    dictionary = OfflineDictionary(tmp_path)
    assert dictionary.pronunciation("apple") == ""
    with sqlite3.connect(tmp_path / "bilingual.sqlite3") as db:
        db.execute("CREATE TABLE entries(term TEXT PRIMARY KEY, translation TEXT)")
        db.execute("INSERT INTO entries VALUES('apple', '苹果')")
    assert dictionary.pronunciation("apple") == ""
    assert dictionary.hints("apple") == ("苹果",)


def test_local_and_bilingual_definitions_keep_offline_pronunciation(tmp_path):
    info = import_dictionary(mdx(tmp_path / "en.mdx", {"apple": "A public sample definition."}),
                             tmp_path / "dictionaries")
    dictionary = LocalDictionary(tmp_path / "dictionaries", [info])
    local = dictionary.lookup("apple").entries[0]
    assert local.senses[0].definition == "A public sample definition."
    assert local.pronunciation == "ˈæpl"
    assert dictionary.lookup_languages("apple", "en", "zh").entries[0].pronunciation == "ˈæpl"


def link_for(widget, word):
    return next(html.unescape(href) for href, text in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', widget.text())
                if html.unescape(text) == word)


@pytest.mark.parametrize(("size", "word", "phonetic"), [
    ({}, "dictionary", "/ˈdikʃənəri/"),
    ({"width": 250}, "apple", "/ˈæpl/"),
    ({"height": 85}, "texted", "/tekst/"),
])
def test_standalone_pronunciation_stays_visible_with_long_text_or_tight_layout(app, tmp_path, size, word, phonetic):
    store = UserStore(tmp_path / "user.sqlite3")
    store.set("popup_layout_size", size)
    dictionary = LocalDictionary(tmp_path / "dictionaries")
    popup = Popup(store, dictionary)
    try:
        popup.show()
        popup.set_result(LookupService(dictionary=dictionary).lookup(word))
        app.processEvents()
        assert popup.pronunciation.text() == phonetic
        assert popup.pronunciation.isVisible()
        viewport = popup.scroll.viewport()
        assert viewport.rect().contains(popup.pronunciation.mapTo(viewport, popup.pronunciation.rect().bottomLeft()))
        if word == "apple":
            popup.definition.linkActivated.emit(link_for(popup.definition, "red"))
            assert popup.pronunciation.isVisible()
            assert popup.gloss_pronunciation.isVisible()
            popup.go_back()
            assert popup.pronunciation.isVisible()
    finally:
        popup.dismiss()
        store.close()


def test_word_and_nested_cards_update_and_restore_pronunciation(app, tmp_path):
    class Dictionary:
        def lookup(self, word):
            definition, pronunciation = {
                "apple": ("curious", "ˈæpl"),
                "curious": ("plain", "ˈkjʊəriəs"),
                "plain": ("apple", ""),
            }[word]
            return LookupResult(word, (Entry(word, "exact", (Sense(word, "n", definition),),
                                             pronunciation=pronunciation),))

    dictionary = Dictionary()
    store = UserStore(tmp_path / "user.sqlite3")
    popup = Popup(store, dictionary)
    popup.set_result(dictionary.lookup("apple"))
    assert popup.pronunciation.text() == "/ˈæpl/" and not popup.pronunciation.isHidden()
    popup.set_result(LookupResult("apple", kind="sentence", view="english", reading_guide=ReadingGuide()))
    assert popup.pronunciation.isHidden()
    popup.explain_expression(link_for(popup.definition, "apple"))
    assert popup.gloss_pronunciation.text() == "/ˈæpl/"
    popup.explain_expression(link_for(popup.gloss_definition, "curious"))
    assert popup.gloss_pronunciation.text() == "/ˈkjʊəriəs/"
    popup.explain_expression(link_for(popup.gloss_definition, "plain"))
    assert popup.gloss_pronunciation.isHidden() and popup.gloss_pronunciation.text() == ""
    popup.go_back()
    assert popup.gloss_pronunciation.text() == "/ˈkjʊəriəs/" and not popup.gloss_pronunciation.isHidden()
    popup.go_back()
    assert popup.gloss_pronunciation.text() == "/ˈæpl/"
    popup.set_result(dictionary.lookup("plain"))
    assert popup.pronunciation.isHidden()
    popup.set_result(LookupResult("missing", message="未收录"))
    assert popup.pronunciation.isHidden()
    popup.dismiss()
    store.close()


def test_non_english_readings_are_preserved_without_english_delimiters(app, tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    popup = Popup(store)
    entry = Entry("语言", "exact", (Sense("language", "n", "language"),), pronunciation="yǔ yán", grammar="名词")
    popup.set_result(LookupResult("语言", (entry,), source_language="zh"))
    assert popup.pronunciation.text() == "yǔ yán" and popup.match.text() == "名词"
    popup.dismiss()
    store.close()
