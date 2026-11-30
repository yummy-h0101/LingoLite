import queue
import threading
import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument

from lingolite.dictionary import OfflineDictionary
from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.selection import SelectionIntent
from lingolite.storage import UserStore
from lingolite.theme import apply_theme
from lingolite.windows import AccessibleSelectionCapture, ClipboardAPI, WindowsSelectionCapture, is_document_process
from test_windows_ui import FakeClipboard


def test_late_accessibility_events_do_not_remove_mouse_selection_or_invalidate_copy_result():
    intent = SelectionIntent()
    intent.gesture((300, 200), 77, now=10)
    serial = intent.serial
    for moment in (10.05, 10.2, 10.9):
        assert not intent.accessibility(77, now=moment)
        assert intent.point == (300, 200) and intent.serial == serial
    assert intent.accessibility(88, now=11)
    assert intent.point is None and intent.serial != serial


def test_empty_uia_read_can_retry_only_the_current_selection_once():
    intent = SelectionIntent()
    intent.gesture((5, 9), 1)
    serial = intent.serial
    assert intent.retry_empty(serial)
    assert not intent.retry_empty(serial)
    intent.accessibility(2)
    assert not intent.retry_empty(serial)
    assert intent.retry_empty(intent.serial)
    intent.cancel()
    assert not intent.retry_empty(intent.serial)


def test_old_gesture_never_authorizes_later_keyboard_selection_copy():
    intent = SelectionIntent()
    intent.gesture((5, 9), 1, now=5)
    assert intent.accessibility(1, now=7)
    assert intent.point is None
    intent.gesture((3, 4), 1, now=8)
    intent.cancel()
    assert intent.point is None


@pytest.mark.parametrize("name", ["SumatraPDF.exe", "SumatraPDF-3.5.2-64.exe", "sumatrapdf-3.6.exe", "SumatraPDF-3.5.2-32.exe", "chrome.exe"])
def test_portable_and_versioned_pdf_viewers_are_recognized(name):
    assert is_document_process(name)
    assert not is_document_process("unknown-editor.exe")


def test_unresponsive_pdf_accessibility_falls_back_without_losing_selection(app, monkeypatch):
    monkeypatch.setattr("lingolite.windows.foreground_process_name", lambda target: "SumatraPDF-3.5.2-64.exe")
    api = FakeClipboard()
    clipboard = WindowsSelectionCapture(api)
    capture = AccessibleSelectionCapture(clipboard)
    results = []
    capture.callback = lambda text, error: results.append((text, error))
    capture.target = 123
    capture.document_fallback = True
    capture.pending = True
    capture.channel = queue.SimpleQueue()
    capture.started = time.monotonic() - 0.5
    capture._tick()
    clipboard._tick()
    clipboard._tick()
    assert results == [("hello", "")] and api.restored
    assert capture.last_route == "clipboard"


def test_stuck_accessibility_thread_does_not_disable_subsequent_pdf_gestures(app, monkeypatch):
    monkeypatch.setattr("lingolite.windows.foreground_process_name", lambda target: "SumatraPDF-3.5.2-64.exe")
    api = FakeClipboard()
    clipboard = WindowsSelectionCapture(api)
    capture = AccessibleSelectionCapture(clipboard)
    stop = threading.Event()
    capture.thread = threading.Thread(target=stop.wait, daemon=True)
    capture.thread.start()
    try:
        results = []
        capture.capture(lambda text, error: results.append((text, error)), allow_clipboard=False,
                        document_fallback=True, point=(20, 30))
        clipboard._tick()
        clipboard._tick()
        assert results == [("hello", "")] and api.restored
    finally:
        stop.set()
        capture.thread.join(1)


def test_native_clipboard_handle_is_released_once_and_not_after_ownership_transfer():
    released = []
    image = ClipboardAPI.NativeData(500, released.append)
    image.close()
    image.close()
    assert released == [500]
    image = ClipboardAPI.NativeData(600, released.append)
    image.handle = None  # ownership passed to the OS
    image.close()
    assert released == [500]


def test_rounded_surface_has_transparent_corners_and_adjustable_alpha(app, tmp_path):
    store = UserStore(tmp_path / "surface.sqlite3")
    panel = Popup(store)
    panel.set_result(OfflineDictionary().lookup("curious"))
    panel.show()
    values = []
    for transparency in (10, 50):
        apply_theme(app, "light", transparency)
        app.processEvents()
        image = panel.grab().toImage()
        assert image.pixelColor(0, 0).alpha() == 0
        assert image.pixelColor(8, 1).alpha() == 0
        values.append(image.pixelColor(5, panel.height() // 2).alpha())
    assert values[0] > values[1]
    panel.dismiss()
    panel.deleteLater()
    store.close()
    apply_theme(app, "light", 35)


def test_word_gloss_stays_inside_card_and_default_sentence_has_no_footer_or_instruction(app, tmp_path):
    store = UserStore(tmp_path / "gloss.sqlite3")
    panel = Popup(store)
    panel.set_result(LookupResult("Although it was raining, she went for a walk.", kind="sentence", view="english", reading_guide=ReadingGuide()))
    assert panel.footer.isHidden() and panel.status.isHidden() and panel.example.isHidden()
    panel.explain_expression("word:curious")
    assert not panel.inline_gloss.isHidden() and panel.inline_gloss.parentWidget() == panel.content
    assert panel.gloss_definition.text()
    panel.explain_expression("word:zzunlistedexample")
    assert panel.gloss_definition.text() == "词典暂未收录这个词。"
    panel.hide_gloss()
    assert panel.inline_gloss.isHidden()
    panel.dismiss()
    panel.deleteLater()
    store.close()
