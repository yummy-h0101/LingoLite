import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.storage import UserStore
from lingolite.theme import apply_theme


@pytest.mark.parametrize("repetitions", [1, 50])
def test_keyboard_returns_to_the_selected_occurrence_after_gloss_and_analysis(app, tmp_path, repetitions):
    store = UserStore(tmp_path / "keyboard.sqlite3")
    panel = Popup(store)
    panel.setWindowFlags(Qt.WindowType.Window)
    source = "💡 " + "The fan stopped, and " * repetitions + "the fan restarted."
    start = source.rindex("fan")
    qt_start = len(source[:start].encode("utf-16-le")) // 2
    try:
        panel.loading(source, "structure")
        panel.show()
        panel.show_input()
        app.processEvents()
        for _ in range(5 * repetitions + 15):
            if panel.definition.selectionStart() == qt_start and panel.definition.hasFocus():
                break
            QTest.keyClick(app.focusWidget(), Qt.Key.Key_Tab)
            app.processEvents()
        assert panel.definition.hasFocus()
        assert panel.definition.selectionStart() == qt_start
        assert panel.definition.selectedText() == "fan"
        scroll = panel.scroll.verticalScrollBar().value()
        if repetitions > 1:
            assert scroll > 0

        panel.set_result(LookupResult(source, kind="sentence", view="structure",
                                      reading_guide=ReadingGuide(main_spans=((start, start + 3),))))
        assert "font-weight:bold" in panel.definition.text()
        assert panel.definition.selectedText() == "fan" and panel.definition.selectionStart() == qt_start
        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Return)
        assert panel._selected_span == (start, start + 3)
        assert panel.gloss_back.hasFocus()

        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)
        assert panel.inline_gloss.isHidden()
        assert panel.definition.hasFocus()
        assert panel.definition.selectedText() == "fan" and panel.definition.selectionStart() == qt_start
        assert panel.scroll.verticalScrollBar().value() == scroll
        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Return)
        assert panel._selected_span == (start, start + 3)
        phrase_start = source.index("fan stopped")
        qt_phrase_start = len(source[:phrase_start].encode("utf-16-le")) // 2
        panel.definition.setSelection(qt_phrase_start, len("fan stopped"))
        panel.request_fragment()
        assert panel._fragment_pending
        panel.go_back()
        assert not panel.definition.hasSelectedText()
    finally:
        panel.dismiss()
        store.close()


def test_deliberate_keyboard_focus_can_enter_passive_sentence(app, tmp_path):
    store = UserStore(tmp_path / "passive.sqlite3")
    panel = Popup(store)
    panel.setWindowFlags(Qt.WindowType.Window)
    reader = QWidget()
    try:
        reader.show()
        reader.activateWindow()
        app.processEvents()
        panel.loading("The fan stopped.", "structure")
        panel.open_near_cursor()
        # Offscreen Qt activates a shown window when its events are processed, even with the no-activation flag.
        assert not panel.interactive and panel.search_bar.isHidden()
        assert panel.focus_reading()
        app.processEvents()
        assert panel.interactive and panel.definition.hasFocus() and panel.search_bar.isHidden()
        assert not panel.focus_reading()
        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Tab)
        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Return)
        assert panel.trail.current.term == "The"
    finally:
        panel.dismiss()
        reader.close()
        store.close()


def test_only_clicked_occurrence_is_highlighted_and_plain_sentence_is_preserved(app, tmp_path):
    store = UserStore(tmp_path / "words.sqlite3")
    panel = Popup(store)
    source = "You should read it, and I should too."
    panel.set_result(LookupResult(source, kind="sentence", view="english", reading_guide=ReadingGuide()))
    start = source.rindex("should")
    panel.explain_expression(f"word:should#{start}")
    html = panel.definition.text()
    assert html.count("background-color:") == 1
    assert f'word:should#{start}' in html
    assert panel._selected_span == (start, start+6)
    document = QTextDocument()
    document.setHtml(html)
    assert document.toPlainText() == source
    panel.hide_gloss()
    assert "background-color:" not in panel.definition.text()
    panel.set_result(LookupResult("Another sentence.", kind="sentence", view="english", reading_guide=ReadingGuide()))
    assert panel._selected_span is None
    panel.dismiss()
    store.close()


def test_technical_tokens_are_not_rendered_as_unrelated_dictionary_links(app, tmp_path):
    store = UserStore(tmp_path / "words.sqlite3")
    panel = Popup(store)
    source = "Keep ENABLE_PIN low on the STM32 before writing 0x1A to `board.output`."
    panel.set_result(LookupResult(source, kind="sentence", view="structure", reading_guide=ReadingGuide()))
    html = panel.definition.text()
    document = QTextDocument()
    document.setHtml(html)
    assert document.toPlainText() == source
    for technical in ("ENABLE", "PIN", "STM", "x", "A", "board", "output"):
        assert f"word:{technical}#" not in html
    assert f'word:low#{source.index("low")}' in html
    panel.dismiss()
    store.close()


def test_highlight_follows_theme_and_also_works_on_original_above_online_explanation(app, tmp_path):
    store = UserStore(tmp_path / "themes.sqlite3")
    panel = Popup(store)
    source = "You should read it."
    apply_theme(app, "light")
    panel.set_result(LookupResult(source, kind="sentence", view="english", english_explanation="Reading it would be a good idea."))
    panel.explain_expression("word:should#4")
    assert "background-color:#cfe2ff" in panel.match.text()
    apply_theme(app, "dark")
    panel.refresh_sentence_highlight()
    assert "background-color:#365881" in panel.match.text()
    assert "color:#f1f4fa" in panel.match.text()
    document = QTextDocument()
    document.setHtml(panel.definition.text())
    assert document.toPlainText() == "Reading it would be a good idea."
    panel.dismiss()
    store.close()
    apply_theme(app, "light")
