"""Offline regression checks for one book per card and optional source comparison."""
import pytest
from PySide6.QtCore import Qt

from dictionary_fixtures import mdx
from lingolite.dictionary_dialog import DictionaryDialog
from lingolite.local_dictionary import LocalDictionary, import_dictionary
from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.sentences import LookupService
from lingolite.storage import UserStore


@pytest.fixture
def books(tmp_path):
    directory = tmp_path / "dictionaries"
    first = import_dictionary(mdx(tmp_path / "first.mdx", {
        "current": "Happening now.", "onlyfirstbook": "Found in the preferred book.",
    }), directory, title="Reader's Handbook", kind="multilingual",
        source_language="en", target_language="en")
    second = import_dictionary(mdx(tmp_path / "second.mdx", {
        "current": "An electric current in a conductor.",
        "onlysecondbook": "Found only in the supplemental book.",
    }), directory, title="Engineering Handbook", kind="multilingual",
        source_language="en", target_language="en")
    chinese = import_dictionary(mdx(tmp_path / "zh.mdx", {
        "current": "电流（工程义）",
    }), directory, title="Engineering EN-ZH", kind="multilingual",
        source_language="en", target_language="zh")
    return directory, first, second, chinese


def test_default_single_book_retains_multiple_senses_and_attributed_alternatives(tmp_path):
    result = LookupService(LocalDictionary(tmp_path)).lookup("current")
    assert result.source_id == "simple"
    senses = [sense for entry in result.entries for sense in entry.senses]
    assert {sense.part_of_speech for sense in senses} >= {"a", "n"}
    assert all("Simple English" in sense.source for sense in senses)
    other = next(item for item in result.alternate_sources if item.source_id == "wordnet")
    assert any("electricity" in sense.definition for entry in other.entries for sense in entry.senses)


def test_explicit_primary_fallback_disabled_and_independent_translation_direction(books):
    directory, first, second, chinese = books
    config = [second, chinese, first]
    dictionary = LocalDictionary(directory, config, primary_sources={
        "en-en": first["id"], "en-zh": chinese["id"],
    })
    result = LookupService(dictionary).lookup("current")
    assert result.source_id == first["id"]
    assert [sense.definition for entry in result.entries for sense in entry.senses] == ["Happening now."]
    assert second["id"] in {item.source_id for item in result.alternate_sources}
    assert chinese["id"] not in {item.source_id for item in result.alternate_sources}
    assert dictionary.lookup_languages("current", "en", "zh").source_id == chinese["id"]
    assert "电流" in dictionary.native_hints("current", "en", "zh")[0]
    fallback = LookupService(dictionary).lookup("onlysecondbook")
    assert fallback.source_id == second["id"] and "Engineering Handbook" in fallback.source_provider
    disabled = LocalDictionary(directory, [dict(first, enabled=False), second, chinese],
        primary_sources={"en-en": first["id"]}).lookup("onlyfirstbook")
    assert not disabled.entries


def test_primary_and_nested_source_switch_preserves_sentence_and_default(app, tmp_path, books):
    directory, first, second, _ = books
    dictionary = LocalDictionary(directory, [second, first], primary_sources={"en-en": first["id"]})
    store = UserStore(tmp_path / "ui.sqlite3")
    panel = Popup(store, dictionary)
    try:
        lookup = LookupService(dictionary)
        panel.set_result(lookup.lookup("current"))
        assert "Happening" in panel.definition.text()
        index = panel.source_combo.findText("Engineering Handbook", flags=Qt.MatchFlag.MatchContains)
        assert index > 0
        panel.source_combo.setCurrentIndex(index)
        assert "conductor" in panel.definition.text()
        source = "I wondered what current meant."
        panel.set_result(LookupResult(source, kind="sentence", view="english", reading_guide=ReadingGuide()))
        panel.explain_expression(f"word:current#{source.index('current')}")
        assert "Happening" in panel.gloss_definition.text()
        index = panel.gloss_source_combo.findText("Engineering Handbook", flags=Qt.MatchFlag.MatchContains)
        assert index > 0
        panel.gloss_source_combo.setCurrentIndex(index)
        assert "conductor" in panel.gloss_definition.text() and panel.result.source_text == source
        panel.set_result(lookup.lookup("current"))
        assert "Happening" in panel.definition.text() and panel.source_combo.currentIndex() == 0
    finally:
        panel.dismiss()
        store.close()


def test_management_persists_explicit_primary_and_disable(app, tmp_path, books):
    directory, first, second, chinese = books
    store = UserStore(tmp_path / "manager.sqlite3")
    store.set("local_dictionaries", [first, second, chinese])
    dialog = DictionaryDialog(store)
    try:
        dialog.source_language.setCurrentIndex(dialog.source_language.findData("en"))
        dialog.target_language.setCurrentIndex(dialog.target_language.findData("en"))
        dialog.primary.setCurrentIndex(dialog.primary.findData(second["id"]))
        dialog.target_language.setCurrentIndex(dialog.target_language.findData("zh"))
        dialog.primary.setCurrentIndex(dialog.primary.findData("ecdict"))
        assert store.get("dictionary_primary") == {"en-en": second["id"], "en-zh": "ecdict"}
        dictionary = LocalDictionary(directory, store.get("local_dictionaries"),
                                     primary_sources=store.get("dictionary_primary"))
        assert dictionary.lookup("current").source_id == second["id"]
        assert "onlysecondbook" in dictionary.exact_terms(["onlysecondbook"])
        dialog.list.setCurrentRow(1)
        dialog.disable()
        assert store.get("dictionary_primary")["en-en"] == first["id"]
        assert store.get("dictionary_primary")["en-zh"] == "ecdict"
    finally:
        dialog.close()
        store.close()
