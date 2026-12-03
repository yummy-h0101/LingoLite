from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lingolite.dictionary import OfflineDictionary
from lingolite.models import Clause, LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.selection import GestureState, is_english_selection
from lingolite.storage import UserStore
from lingolite.windows import AccessibleSelectionCapture, WindowsSelectionCapture

from test_windows_ui import FakeClipboard


def test_drag_and_double_click_are_selection_candidates():
    state = GestureState()
    state.press(100, 100, 1.0)
    assert not state.release(100, 100, 1.05)
    state.press(101, 100, 1.2)
    assert state.release(101, 100, 1.25)
    state.press(-1400, 80, 2.0)
    assert state.release(-1300, 80, 2.4)
    assert not state.release(-1000, 80, 2.5)


def test_automatic_mode_ignores_native_text_and_numbers():
    assert is_english_selection("Although it was raining, she went for a walk.")
    assert is_english_selection("running")
    assert not is_english_selection("我在这里选中了一段中文")
    assert not is_english_selection("2026 / 11 / 11")


def test_automatic_capture_never_simulates_copy(app):
    api = FakeClipboard()
    capture = AccessibleSelectionCapture(WindowsSelectionCapture(api), reader=lambda point: ("", "missing"))
    results = []
    capture.capture(lambda text, error: results.append((text, error)), allow_clipboard=False, point=(10, 20))
    capture.thread.join(1)
    capture._tick()
    assert results == [("", "")]
    assert api.seq == 1 and not capture.clipboard.busy


def test_compact_word_has_no_persistent_search_or_selectors(app, tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    popup = Popup(store)
    popup.set_result(OfflineDictionary().lookup("curious"))
    assert popup.width() == 308 and popup.height() < 280
    assert popup.search_bar.isHidden() and popup.entry_combo.isHidden() and popup.sense_combo.isHidden()
    popup.more.setChecked(True)
    assert not popup.sense_combo.isHidden()
    popup.dismiss()
    popup.deleteLater()
    store.close()


def test_manual_lookup_keeps_overlong_input_and_requires_shortening(app, tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    popup = Popup(store)
    popup.setWindowFlags(Qt.WindowType.Window)
    requested = []
    popup.lookup_requested.connect(requested.append)
    text = "The printer is ready. " * 86 + "Do not press Reset."
    try:
        popup.open_near_cursor(interactive=True)
        app.processEvents()
        popup.search.insert(text)
        QTest.keyClick(popup.search, Qt.Key.Key_Return)
        QTest.mouseClick(popup.go, Qt.MouseButton.LeftButton)
        assert popup.search.text() == text and requested == []
        assert popup.search_error.isVisible() and "1800" in popup.search_error.text()
        assert not popup.go.isEnabled()

        popup.search.setText("a" * 1801)
        popup.submit()
        assert not requested and popup.search_error.isVisible()
        popup.search.setText("a" * 1800)
        QTest.keyClick(popup.search, Qt.Key.Key_Return)
        assert requested == ["a" * 1800]
        assert popup.search_error.isHidden() and popup.go.isEnabled()
    finally:
        popup.dismiss()
        store.close()


def test_sentence_has_two_views_and_cannot_be_saved_as_word(app, tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    popup = Popup(store)
    popup.set_result(LookupResult("This is a sentence.", kind="sentence", translation="这是一个句子。"))
    assert not popup.sentence_switch.isHidden()
    assert popup.definition.text() == "这是一个句子。" and not popup.save.isEnabled()
    guide = ReadingGuide(clauses=(Clause("Subject", "This"),))
    popup.set_result(LookupResult("This is a sentence.", kind="sentence", reading_guide=guide, view="english"))
    from PySide6.QtGui import QTextDocument
    document = QTextDocument()
    document.setHtml(popup.definition.text())
    assert document.toPlainText() == "This is a sentence."
    assert popup.word.isHidden() and popup.english_view.isChecked()
    popup.dismiss()
    popup.deleteLater()
    store.close()
