import pytest
from PySide6.QtGui import QTextDocument

from lingolite.dictionary import OfflineDictionary
from lingolite.models import LookupResult
from lingolite.storage import UserStore
from lingolite.ui import Popup, clamped_position
from lingolite.windows import AccessibleSelectionCapture, WindowsSelectionCapture, parse_hotkey


@pytest.mark.parametrize("key", ["Ctrl+Alt+E", "Ctrl+Shift+F11", "Alt+1"])
def test_valid_hotkeys(key):
    modifiers, main = parse_hotkey(key)
    assert modifiers & 0x4000
    assert main > 0


@pytest.mark.parametrize("key", ["E", "Ctrl+F12", "Ctrl+Ctrl+E", "Ctrl+Unknown", "Nope+E"])
def test_invalid_hotkeys(key):
    with pytest.raises(ValueError):
        parse_hotkey(key)


@pytest.mark.parametrize("screen", [(0, 0, 1920, 1080), (-1920, -200, 1920, 1080), (100, 100, 800, 600)])
def test_popup_position(screen):
    left, top, width, height = screen
    for x, y in ((left-400, top-400), (left+width, top+height), (left+50, top+50)):
        px, py = clamped_position(x, y, 352, 400, *screen)
        assert left <= px <= left + width - 352
        assert top <= py <= top + height - 400


class FakeClipboard:
    def __init__(self):
        self.seq = 1
        self.restored = False
        self.fail = False

    def foreground(self): return 123
    def modifiers_down(self): return False
    def snapshot(self):
        if self.fail:
            raise OSError("特殊格式")
        return [(13, b"previous")]
    def sequence(self): return self.seq
    def copy(self): self.seq += 1
    def text(self): return "hello"
    def restore(self, snapshot, expected):
        self.restored = snapshot == [(13, b"previous")] and expected == self.seq
        return self.restored


def test_capture_success_restores_clipboard_and_releases_snapshot(app):
    api = FakeClipboard()
    capture = WindowsSelectionCapture(api)
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture._tick()
    capture._tick()
    assert results == [("hello", "")]
    assert api.restored and not capture.busy and capture.snapshot == []


def test_unsafe_clipboard_falls_back_without_copy(app):
    api = FakeClipboard()
    api.fail = True
    capture = WindowsSelectionCapture(api)
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture._tick()
    assert results == [("", "特殊格式")]
    assert api.seq == 1


def test_capture_timeout_does_not_query_stale_clipboard(app):
    api = FakeClipboard()
    api.copy = lambda: None
    capture = WindowsSelectionCapture(api)
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture._tick()
    capture.started -= 2
    capture._tick()
    assert results[0][0] == "" and results[0][1]
    assert not api.restored


def test_capture_retains_result_and_reports_restore_failure(app):
    api = FakeClipboard()
    def fail_restore(*_):
        raise OSError("blocked")
    api.restore = fail_restore
    capture = WindowsSelectionCapture(api)
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture._tick()
    capture._tick()
    assert results[0][0] == "hello" and "未能完整恢复" in results[0][1]


def test_uia_success_never_changes_clipboard(app):
    api = FakeClipboard()
    capture = AccessibleSelectionCapture(WindowsSelectionCapture(api), reader=lambda: ("running", "ok"))
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture.thread.join(1)
    capture._tick()
    assert results == [("running", "")]
    assert api.seq == 1 and not api.restored


@pytest.mark.parametrize("status", ["protected", "long"])
def test_uia_protected_or_long_selection_never_copies(app, status):
    api = FakeClipboard()
    capture = AccessibleSelectionCapture(WindowsSelectionCapture(api), reader=lambda: ("", status))
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture.thread.join(1)
    capture._tick()
    assert results[0][0] == "" and results[0][1]
    assert api.seq == 1


def test_uia_unsupported_uses_clipboard_fallback(app):
    api = FakeClipboard()
    clipboard = WindowsSelectionCapture(api)
    capture = AccessibleSelectionCapture(clipboard, reader=lambda: ("", "missing"))
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture.thread.join(1)
    capture._tick()
    clipboard._tick()
    clipboard._tick()
    assert results == [("hello", "")] and api.restored


def test_uia_focus_change_discards_selection(app):
    api = FakeClipboard()
    capture = AccessibleSelectionCapture(WindowsSelectionCapture(api), reader=lambda: ("private", "ok"))
    results = []
    capture.capture(lambda text, error: results.append((text, error)))
    capture.thread.join(1)
    api.foreground = lambda: 999
    capture._tick()
    assert results[0][0] == "" and results[0][1]
    assert api.seq == 1 and capture.channel is None


def test_uia_timeout_does_not_inject_copy(app):
    import queue
    import time
    api = FakeClipboard()
    capture = AccessibleSelectionCapture(WindowsSelectionCapture(api))
    capture.pending = True
    capture.target = api.foreground()
    capture.started = time.monotonic() - 2
    capture.channel = queue.SimpleQueue()
    results = []
    capture.callback = lambda text, error: results.append((text, error))
    capture._tick()
    assert results[0][0] == "" and results[0][1]
    assert api.seq == 1 and not capture.pending


def test_native_input_structure_has_correct_windows_size():
    import ctypes
    import sys
    from lingolite.windows import INPUT
    if sys.platform == "win32":
        assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)


def test_gui_sense_hint_save_and_clear(app, tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    popup = Popup(store)
    result = OfflineDictionary().lookup("curious")
    popup.set_result(result)
    document = QTextDocument()
    document.setHtml(popup.definition.text())
    assert document.toPlainText() == result.entries[0].senses[0].definition
    assert popup.hint.isHidden()
    popup.chinese.setChecked(True)
    assert not popup.hint.isHidden()
    assert "好奇" in popup.hint.text() and "语境" in popup.hint.toolTip()
    popup.sense_combo.setCurrentIndex(1)
    document.setHtml(popup.definition.text())
    assert document.toPlainText() == result.entries[0].senses[1].definition
    popup.save_current()
    assert store.vocabulary()[0]["sense_id"] == result.entries[0].senses[1].id
    popup.set_result(LookupResult("unknown", message="Missing"))
    assert not popup.save.isEnabled()
    popup.search.setText("private original selection")
    popup.dismiss()
    assert popup.search.text() == "" and popup.result.source_text == ""
    popup.deleteLater()
    store.close()

