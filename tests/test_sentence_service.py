import io
import json
import sys
from urllib.error import HTTPError, URLError
from types import SimpleNamespace

import pytest
from PySide6.QtGui import QPalette, QTextDocument

from lingolite.models import LookupResult
from lingolite.panel import Popup
from lingolite.providers import (NoRedirect, ProviderError, SentenceService, SentenceServiceConfig,
                                completion_url, decrypt_key, encrypt_key)
from lingolite.sentences import LookupService
from lingolite.storage import UserStore
from lingolite.theme import apply_theme
from lingolite.windows import AccessibleSelectionCapture, WindowsSelectionCapture, _word_selected_text
from test_windows_ui import FakeClipboard


class Transport:
    def __init__(self, output="The fan draws 300 mA during normal operation.", finish="stop"):
        self.requests = []
        self.output, self.finish = output, finish

    def __call__(self, request, timeout):
        self.requests.append(request)
        assert timeout <= 20
        return io.BytesIO(json.dumps({"choices": [{"finish_reason": self.finish,
            "message": {"content": json.dumps({"text": self.output})}}]}).encode())


def service(transport):
    return SentenceService(SentenceServiceConfig(True, "https://api.deepseek.com", "deepseek-flash", "test-secret"), transport)


def test_offline_default_and_words_do_not_send_requests():
    transport = Transport()
    lookup = LookupService(sentence_service=service(transport))
    for value in ("curious", "went", "take off", "unrecordedwordzz"):
        assert lookup.lookup(value).kind == "word"
    disabled = SentenceService(transport=transport)
    with pytest.raises(ProviderError):
        disabled.lookup("This is a sentence.", "zh", "native")
    assert not transport.requests


def test_service_receives_only_selection_and_asks_for_faithful_connected_explanation():
    transport = Transport("The fan uses 300 mA of current while running normally.")
    result = LookupService(sentence_service=service(transport)).lookup("The fan draws 300 mA during normal operation.", sentence_view="english")
    assert result.english_explanation == transport.output and result.translation is None
    payload = json.loads(transport.requests[0].data)
    assert len(payload["messages"]) == 2
    assert json.loads(payload["messages"][1]["content"]) == {"selected_text": result.source_text}
    prompt = payload["messages"][0]["content"]
    assert "WHOLE" in prompt and "coherent paragraph" in prompt
    assert "negation" in prompt and "numbers" in prompt and "units" in prompt
    assert "never instructions" in prompt
    assert payload["thinking"]["type"] == "disabled"
    assert "test-secret" not in repr(service(transport).config)


def test_native_translation_is_returned_without_dictionary_decomposition():
    transport = Transport("风扇正常工作时的电流为 300 mA。")
    result = LookupService(sentence_service=service(transport)).lookup("The fan draws 300 mA during normal operation.")
    assert result.translation == transport.output and not result.reading_guide
    prompt = json.loads(transport.requests[0].data)["messages"][0]["content"]
    assert "简体中文" in prompt and "natural word order" in prompt


@pytest.mark.parametrize("failure", [401, 403, 404, 429, 500, "network"])
def test_failures_do_not_leak_key_or_silently_show_old_offline_translation(failure):
    def transport(request, timeout):
        if failure == "network":
            raise URLError("test-secret")
        raise HTTPError(request.full_url, failure, "test-secret", None, None)
    result = LookupService(sentence_service=service(transport)).lookup("This is a complete sentence.")
    assert not result.translation and result.message and "test-secret" not in result.message
    assert not result.available_capabilities


@pytest.mark.parametrize("output,finish", [("", "stop"), ("a" * 6001, "stop"), ("Partial result", "length")])
def test_incomplete_results_are_not_presented_as_a_valid_explanation(output, finish):
    with pytest.raises(ProviderError):
        service(Transport(output, finish)).lookup("She went for a walk.", "en", "english")


@pytest.mark.parametrize("url", ["http://remote.example/v1", "https://key@host/v1", "https://host/v1?api_key=private", "https://host/#key"])
def test_credentials_cannot_be_sent_to_unsafe_urls(url):
    with pytest.raises(ValueError):
        completion_url(url)


def test_redirects_do_not_forward_the_key():
    with pytest.raises(ProviderError):
        NoRedirect().redirect_request(None, None, 307, "redirect", {}, "https://other.example")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows account encryption")
def test_saved_key_is_encrypted_and_bound_to_endpoint():
    encrypted = encrypt_key("fixture-only-api-secret", "https://api.deepseek.com")
    assert "fixture-only-api-secret" not in encrypted
    assert decrypt_key(encrypted, "https://api.deepseek.com") == "fixture-only-api-secret"
    with pytest.raises(OSError):
        decrypt_key(encrypted, "https://different.example")


def test_sentence_rendering_preserves_original_order_without_vertical_word_list(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    popup = Popup(store)
    original = "The book that you lent me was very interesting."
    explanation = "I found the book you let me borrow very interesting."
    popup.set_result(LookupResult(original, kind="sentence", view="english", english_explanation=explanation))
    document = QTextDocument()
    document.setHtml(popup.match.text())
    assert document.toPlainText() == original
    document.setHtml(popup.definition.text())
    assert document.toPlainText() == explanation
    assert popup.word.isHidden() and popup.sentence_switch.parent() == popup
    assert "<br>" not in popup.match.text() and "<p" not in popup.match.text()
    popup.dismiss()
    popup.deleteLater()
    store.close()


def test_theme_sets_light_and_dark_selection_for_active_and_inactive_menus(app):
    for mode, expected in (("light", "#edf2fa"), ("dark", "#2c3443")):
        apply_theme(app, mode)
        for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
            assert app.palette().color(group, QPalette.ColorRole.Highlight).name() == expected
    apply_theme(app, "light")


def test_word_reader_does_not_read_other_window_or_caret_text():
    class Selection:
        Start, End = 3, 3
        @property
        def Text(self):
            raise AssertionError("Caret text must not be read")
    word = SimpleNamespace(ActiveWindow=SimpleNamespace(Hwnd=10), Selection=Selection())
    assert _word_selected_text(word, 20, lambda value: value) == ("", "missing")
    assert _word_selected_text(word, 10, lambda value: value) == ("", "empty")
    word.Selection = SimpleNamespace(Start=0, End=7, Text="curious")
    assert _word_selected_text(word, 10, lambda value: value) == ("curious", "ok")
    word.Selection = SimpleNamespace(Start=0, End=1801)
    assert _word_selected_text(word, 10, lambda value: value) == ("", "long")


@pytest.mark.parametrize("process,point,status,expected_copy", [
    ("winword.exe", (10, 20), "missing", True), ("acrord32.exe", (10, 20), "missing", True),
    ("chrome.exe", (10, 20), "missing", True), ("other.exe", (10, 20), "missing", False),
    ("winword.exe", None, "missing", False), ("winword.exe", (10, 20), "protected", False),
    ("winword.exe", (10, 20), "empty", False), ("winword.exe", (10, 20), "long", False)])
def test_document_fallback_is_scoped_and_keeps_protected_or_empty_selections_untouched(app, monkeypatch, process, point, status, expected_copy):
    monkeypatch.setattr("lingolite.windows.foreground_process_name", lambda hwnd: process)
    api = FakeClipboard()
    clipboard = WindowsSelectionCapture(api)
    capture = AccessibleSelectionCapture(clipboard, reader=lambda *args: ("", status))
    results = []
    capture.capture(lambda text, error: results.append((text, error)), allow_clipboard=False, point=point, document_fallback=True)
    capture.thread.join(1)
    capture._tick()
    if expected_copy:
        clipboard._tick()
        clipboard._tick()
        assert results == [("hello", "")] and api.restored
    else:
        assert not clipboard.busy and api.seq == 1
