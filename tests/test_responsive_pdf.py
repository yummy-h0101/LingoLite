from types import SimpleNamespace

import pytest

from lingolite.dictionary import OfflineDictionary
from lingolite.sentences import DictionaryReadingGuide, LookupService
from lingolite.windows import AccessibleSelectionCapture, ClipboardAPI, WindowsSelectionCapture, normalize_document_selection
from test_windows_ui import FakeClipboard


def test_sumatra_canvas_does_not_start_or_wait_for_uia(app, monkeypatch):
    monkeypatch.setattr("lingolite.windows.foreground_process_name", lambda hwnd: "SumatraPDF-3.5.2-64.exe")
    api = FakeClipboard()
    api.is_pdf_canvas = lambda point, target: point == (10, 20) and target == 123
    def forbidden(*args):
        raise AssertionError("Direct PDF selection must not wait for UIA")
    clipboard = WindowsSelectionCapture(api)
    capture = AccessibleSelectionCapture(clipboard, reader=forbidden)
    values = []
    capture.capture(lambda text, error: values.append((text, error)), allow_clipboard=False,
                    document_fallback=True, point=(10, 20))
    assert capture.thread is None and clipboard.busy and capture.last_route == "pdf-direct"
    clipboard._tick()
    clipboard._tick()
    assert values == [("hello", "")] and api.restored


def test_sumatra_input_or_dialog_still_uses_protection_checks(app, monkeypatch):
    monkeypatch.setattr("lingolite.windows.foreground_process_name", lambda hwnd: "sumatrapdf.exe")
    api = FakeClipboard()
    api.is_pdf_canvas = lambda *args: False
    clipboard = WindowsSelectionCapture(api)
    capture = AccessibleSelectionCapture(clipboard, reader=lambda *args: ("", "protected"))
    values = []
    capture.capture(lambda text, error: values.append((text, error)), allow_clipboard=False,
                    document_fallback=True, point=(10, 20))
    capture.thread.join(1)
    capture._tick()
    assert values and not values[0][0] and not clipboard.busy and api.seq == 1


def test_ctrl_drag_capture_can_complete_before_user_releases_ctrl(app):
    api = FakeClipboard()
    api.modifiers_down = lambda: True
    api.control_only_down = lambda: True
    capture = WindowsSelectionCapture(api)
    values = []
    capture.capture(lambda text, error: values.append((text, error)), allow_control=True)
    capture._tick()
    capture._tick()
    assert values == [("hello", "")] and api.restored


def test_shift_or_alt_still_prevents_copy_even_on_pdf_fast_route(app):
    api = FakeClipboard()
    api.modifiers_down = lambda: True
    api.control_only_down = lambda: False
    capture = WindowsSelectionCapture(api)
    capture.capture(lambda *args: None, allow_control=True)
    capture._tick()
    assert api.seq == 1 and capture.stage == "release"
    capture._finish()


@pytest.mark.parametrize("held,expected", [(False, [(17, 0), (67, 0), (67, 2), (17, 2)]),
                                          (True, [(67, 0), (67, 2)])])
def test_copy_never_releases_the_users_held_control_key(held, expected):
    values = []
    def send(count, inputs, size):
        values.extend((event.ki.wVk, event.ki.dwFlags) for event in inputs)
        return count
    api = ClipboardAPI.__new__(ClipboardAPI)
    api.user = SimpleNamespace(GetAsyncKeyState=lambda key: 0x8000 if held else 0, SendInput=send)
    api.copy()
    assert values == expected


def test_compact_english_reading_does_not_load_parser_or_look_up_every_word(monkeypatch):
    dictionary = OfflineDictionary()
    guide = DictionaryReadingGuide(dictionary)
    def forbidden(*args):
        raise AssertionError("Unused grammar analysis must not delay the compact reading view")
    monkeypatch.setattr(guide, "_load_parser", forbidden)
    monkeypatch.setattr(guide, "explain", forbidden)
    result = LookupService(dictionary=dictionary, guide=guide).lookup(
        "The number of stop bits can be programmed in Control register 2.", sentence_view="english")
    assert result.reading_guide and not result.reading_guide.clauses and result.view == "english"


def test_pdf_line_wraps_join_without_reordering_text_or_losing_units():
    text = "The fan draws 300 mA\r\nduring normal operation.\r\n\r\nIt uses a single-\r\nwire interface and a 2 m² panel."
    assert normalize_document_selection(text) == "The fan draws 300 mA during normal operation.\n\nIt uses a single-wire interface and a 2 m² panel."
    assert normalize_document_selection("The ofﬁce uses soft\u00ad\nware.") == "The office uses software."


def test_backdrop_disables_both_native_rectangular_layers(monkeypatch):
    import ctypes
    from lingolite import glass
    values = []
    def set_dwm(hwnd, attribute, data, size):
        values.append(("dwm", attribute, data._obj.value))
        return 0
    def set_accent(hwnd, data):
        state = ctypes.cast(data._obj.data, ctypes.POINTER(ctypes.c_int)).contents.value
        values.append(("accent", state))
        return 1
    dwm = SimpleNamespace(DwmSetWindowAttribute=set_dwm, DwmExtendFrameIntoClientArea=lambda *args: 0)
    user = SimpleNamespace(SetWindowCompositionAttribute=set_accent)
    monkeypatch.setattr(glass.ctypes, "WinDLL", lambda name, **kwargs: dwm if name == "dwmapi" else user)
    assert glass.apply_backdrop(123, False) == "translucent"
    assert ("dwm", 38, 1) in values and ("accent", 0) in values
    assert not any(value == ("accent", 4) for value in values)


def test_image_snapshot_eagerly_copies_payload_and_never_copies_ole_pointers():
    names = {50000: "DataObject", 50001: "Ole Private Data", 50002: "image/png", 50003: "WeChatScreenshotFormat"}
    ordered = [50000, 8, 2, 17, 50001, 50002, 50003]
    def enum(previous):
        index = ordered.index(previous)+1 if previous else 0
        return ordered[index] if index < len(ordered) else 0
    def name(fmt, buffer, size):
        buffer.value = names.get(fmt, "")
    read = []
    api = ClipboardAPI.__new__(ClipboardAPI)
    api.user = SimpleNamespace(EnumClipboardFormats=enum, GetClipboardFormatNameW=name, CloseClipboard=lambda: None)
    api._open = lambda: None
    api.sequence = lambda: 10
    def payload(fmt):
        read.append(fmt)
        return b"independent-data-copy"
    api._read = payload
    snapshot = api.snapshot()
    assert [fmt for fmt, data in snapshot] == [8, 17, 50002, 50003]
    assert read == [8, 17, 50002, 50003]

