import json
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor

from lingolite.dialogs import VocabularyDialog
from lingolite.models import FragmentTranslation, LookupResult, ReadingGuide, Sense
from lingolite.panel import Popup
from lingolite.storage import UserStore


def test_fragment_review_keeps_each_occurrence_until_explicitly_removed(app, tmp_path):
    database = tmp_path / "user.sqlite3"
    with sqlite3.connect(database) as old:
        old.executescript("""
            CREATE TABLE vocabulary(term TEXT, sense_id TEXT, definition TEXT, part_of_speech TEXT,
                source TEXT, saved_at TEXT, PRIMARY KEY(term,sense_id));
            INSERT INTO vocabulary VALUES('example', 'old', 'legacy definition', 'n', 'WordNet', '2025-01-01');
            PRAGMA user_version=1;
        """)
    text = "They rule out one explanation but rule out another for different reasons."
    phrase = "rule out"
    first, second = text.index(phrase), text.rindex(phrase)
    store = UserStore(database)
    popup = Popup(store)
    try:
        popup.set_result(LookupResult(text, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        for start in (first, first, second):
            popup.show_fragment_translation((start, start + len(phrase)), "排除")
            assert not popup.save.isHidden()
            popup.save_current()
        assert len(store.reading_notes()) == 2
        assert store.vocabulary()[0]["definition"] == "legacy definition"
    finally:
        popup.dismiss()
        store.close()

    with sqlite3.connect(database) as migrated:
        assert migrated.execute("PRAGMA user_version").fetchone()[0] == 2
    store = UserStore(database)
    dialog = VocabularyDialog(store)
    try:
        assert dialog.review_original.toPlainText() == text
        assert "排除" not in dialog.review_original.toPlainText()
        assert dialog.review_answer.isHidden()
        cursor = dialog.review_original.textCursor()
        cursor.setPosition(second + 1)
        assert cursor.charFormat().background().color().name() == "#cfe2ff"
        cursor.setPosition(first + 1, QTextCursor.MoveMode.MoveAnchor)
        assert cursor.charFormat().background().color().name() != "#cfe2ff"
        dialog.reveal_answer.click()
        assert dialog.review_answer.text() == "排除"
        assert not dialog.review_answer.isHidden()
        output = tmp_path / "export.json"
        store.export(output)
        data = json.loads(output.read_text(encoding="utf-8"))
        assert {row["start"] for row in data["reading_notes"]} == {first, second}
        assert all(row["source_text"] == text for row in data["reading_notes"])
        dialog.remove()
        assert len(store.reading_notes()) == 1
        store.delete_learning_data()
        assert not store.reading_notes() and not store.vocabulary()
    finally:
        dialog.close()
        store.close()


def test_failed_fragment_has_no_save_action_and_exact_expansion_is_saved(app, tmp_path):
    store = UserStore(tmp_path / "fragments.sqlite3")
    popup = Popup(store)
    source = "💡 They attribute the decline to climate change."
    phrase = "attribute the decline to climate change"
    start = source.index(phrase)
    end = start + len(phrase)
    short = (start, start + len("attribute the decline to"))
    try:
        popup.set_result(LookupResult(source, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        popup.show_fragment_translation(short, FragmentTranslation("离线翻译失败"))
        assert popup.save.isHidden()
        popup.save_current()
        assert not store.reading_notes()
        popup.show_fragment_translation(short, FragmentTranslation("已显示解释，但范围不明确", "已显示解释"))
        assert popup.save.isHidden()

        def explain(begin, finish):
            assert (begin, finish) == short
            popup.show_fragment_translation(short, FragmentTranslation(
                f"按原句：{phrase}\n归因于气候变化", "归因于气候变化", (start, end), "离线译文"))

        popup.fragment_requested.connect(explain)
        popup.definition.setSelection(popup.text_units(source[:start]), short[1] - short[0])
        popup.request_fragment()
        assert popup._selected_span == (start, end)
        assert not popup.save.isHidden() and not store.reading_notes()
        popup.save.click()
        note, = store.reading_notes()
        assert (note["start"], note["end"], note["term"], note["definition"]) == (start, end, phrase, "归因于气候变化")
        popup.show_fragment_translation((start, end), FragmentTranslation("归因为气候变化", "归因为气候变化", (start, end)))
        popup.save.click()
        assert [note["definition"] for note in store.reading_notes()] == ["归因为气候变化"]
        popup.set_result(LookupResult("A new sentence.", kind="sentence", view="structure", reading_guide=ReadingGuide()))
        assert popup.save.isHidden()
    finally:
        popup.dismiss()
        store.close()


def test_contextual_phrase_is_saved_with_the_clicked_occurrence_and_returns_focus(app, tmp_path):
    store = UserStore(tmp_path / "context-review.sqlite3")
    popup = Popup(store)
    popup.setWindowFlags(Qt.WindowType.Window)
    text = "💡 The results rule out one idea but do not rule out another."
    term = "rule out"
    start = text.rindex(term)
    qt_start = popup.text_units(text[:start])
    try:
        popup.set_result(LookupResult(text, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        popup.show()
        popup.activateWindow()
        app.processEvents()
        popup.definition.setFocus(Qt.FocusReason.TabFocusReason)
        popup.definition.setSelection(qt_start, len("rule"))
        popup.explain_expression(f"word:rule#{start}")
        assert popup._selected_span == (start, start + len(term))
        assert popup.definition.text().count("background-color:") == 2
        assert not store.reading_notes()
        popup.gloss_save.click()
        note, = store.reading_notes()
        assert (note["term"], note["start"], note["source_text"]) == (term, start, text)
        popup.go_back()
        assert popup.definition.hasFocus()
        assert popup.definition.selectionStart() == qt_start and popup.definition.selectedText() == "rule"
        assert "background-color:" not in popup.definition.text()
    finally:
        popup.dismiss()
        store.close()


def test_old_withdrawn_lookup_is_hidden_in_review_and_export_without_deleting_it(tmp_path):
    store = UserStore(tmp_path / "legacy.sqlite3")
    definition = "A rule is a statement that tells whether you might get spanked for master baiting in class."
    source = "Simple English Wiktionary contributors · CC BY-SA 4.0"
    try:
        store.save_sense("rule", Sense("legacy", "n", definition, source=source))
        assert store.vocabulary()[0]["definition"] == "该学习义项已撤下，可重新查询。"
        assert store.db.execute("SELECT definition FROM vocabulary").fetchone()[0] == definition
        output = tmp_path / "legacy.json"
        store.export(output)
        assert definition not in output.read_text(encoding="utf-8")
    finally:
        store.close()


def test_explicitly_saving_a_corrected_edition_replaces_only_the_withdrawn_saved_sense(tmp_path):
    store = UserStore(tmp_path / "corrected.sqlite3")
    source = "Simple English Wiktionary contributors · CC BY-SA 4.0"
    withdrawn = "A rule tells whether you might get spanked for master baiting in class."
    corrected = "A rule is an instruction that says what is allowed or what people must do."
    try:
        store.save_sense("rule", Sense("original", "n", withdrawn, source=source))
        store.save_sense("rule", Sense("other", "v", "to control the affairs of a place", source=source))
        assert not store.has_saved_sense("rule", "original")
        assert store.has_saved_sense("rule", "other")
        store.save_sense("rule", Sense("original", "n", corrected, source=source))
        store.save_sense("rule", Sense("other", "v", "a changed duplicate", source=source))
        assert store.has_saved_sense("rule", "original")
        assert {row["sense_id"]: row["definition"] for row in store.vocabulary()} == {
            "original": corrected, "other": "to control the affairs of a place"}
    finally:
        store.close()
