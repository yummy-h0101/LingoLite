import pytest
from PySide6.QtGui import QTextDocument

from lingolite.panel import Popup
from lingolite.sentences import LookupService
from lingolite.storage import UserStore


SENTENCE = "If the input voltage drops below 3.3 V, the regulator stops supplying current."


def test_selected_phrase_can_use_context_without_translation_model():
    class NoTranslation:
        def translate(self, *_):
            raise AssertionError("An attested phrase should not load the translation model")

    sentence = "The campaign gained momentum after the first debate."
    phrase = "gained momentum"
    start = sentence.index(phrase)
    service = LookupService(translator=NoTranslation())
    assert service.translate_fragment(
        phrase, "en", "zh", sentence, (start, start + len(phrase))
    ) == "逐渐形成势头"


def test_structure_and_fragments_keep_original_offsets():
    pytest.importorskip("en_core_web_sm")
    result = LookupService().lookup(SENTENCE, "zh", "structure")
    guide = result.reading_guide
    assert result.source_text == SENTENCE
    assert {SENTENCE[start:end] for start, end in guide.main_spans} >= {"regulator", "stops"}
    assert guide.connector_spans == ((0, 2),)
    assert LookupService().lookup(SENTENCE, "zh", "chunks").view == "structure"


def test_single_sentence_override_and_fragment_request(app, tmp_path):
    store = UserStore(tmp_path / "reading.sqlite3")
    store.set("sentence_view", "structure")
    popup = Popup(store)
    popup.set_result(LookupService().lookup(SENTENCE, "zh", "structure"))
    modes, spans = [], []
    popup.sentence_view_requested.connect(modes.append)
    popup.fragment_requested.connect(lambda start, end: spans.append((start, end)))
    try:
        popup.request_fragment()
        assert not spans
        phrase = "supplying current"
        popup.definition.setSelection(SENTENCE.index(phrase), len(phrase))
        popup.request_fragment()
        start, end = spans[-1]
        assert SENTENCE[start:end] == phrase
        popup.show_fragment_translation(spans[0], "提供电流")
        assert "提供电流" in popup.fragment_text.text()
        assert popup.result.source_text == SENTENCE
        popup.native_view.click()
        popup.english_view.click()
        assert modes == ["native", "structure"]
        assert store.get("sentence_view") == "structure"
    finally:
        popup.dismiss()
        store.close()


@pytest.mark.parametrize(("source", "anchor"), [(SENTENCE, "voltage#13"), ("The fan stopped.", "fan#4")])
def test_sentence_shows_original_before_structure_is_ready(app, tmp_path, source, anchor):
    store = UserStore(tmp_path / "preview.sqlite3")
    popup = Popup(store)
    try:
        popup.loading(source, "structure")
        document = QTextDocument()
        document.setHtml(popup.definition.text())
        assert document.toPlainText() == source
        assert f'href="word:{anchor}"' in popup.definition.text()
        assert not popup.sentence_switch.isHidden()
        assert popup.inline_gloss.isHidden() and popup.fragment_text.isHidden()
    finally:
        popup.dismiss()
        store.close()


def test_structure_result_does_not_erase_a_phrase_selected_in_the_preview(app, tmp_path):
    store = UserStore(tmp_path / "preview.sqlite3")
    popup = Popup(store)
    try:
        popup.loading(SENTENCE, "structure")
        phrase = "input voltage"
        start = SENTENCE.index(phrase)
        spans = []
        popup.fragment_requested.connect(lambda left, right: spans.append((left, right)))
        popup.definition.setSelection(start, len(phrase))
        popup.set_result(LookupService().lookup(SENTENCE, "zh", "structure"))
        popup.request_fragment()
        assert spans == [(start, start + len(phrase))]
        popup.show_fragment_translation(spans[0], "输入电压")
        assert popup.fragment_text.text() == "输入电压"
    finally:
        popup.dismiss()
        store.close()


def test_nonbreaking_space_in_repeated_fragment_and_back_cancels_pending_translation(app, tmp_path):
    store = UserStore(tmp_path / "reading.sqlite3")
    popup = Popup(store)
    source = "Try one unit; one\u00a0unit is required."
    spans, cancelled = [], []
    popup.loading(source, "structure")
    popup.fragment_requested.connect(lambda start, end: spans.append((start, end)))
    popup.internal_interaction.connect(lambda: cancelled.append(True))
    start = source.rindex("one")
    popup.definition.setSelection(start, len("one unit"))
    popup.request_fragment()
    assert spans == [(start, start + len("one unit"))]
    assert popup.fragment_text.isHidden() and popup._fragment_pending
    popup.go_back()
    assert cancelled == [True]
    assert popup._selected_span is None and not popup._fragment_pending
    assert not popup.definition.hasSelectedText() and popup.fragment_text.isHidden()
    popup.dismiss()
    store.close()


def test_short_sentence_popup_follows_layout_height(app, tmp_path):
    store = UserStore(tmp_path / "compact.sqlite3")
    popup = Popup(store)
    try:
        popup.set_result(LookupService().lookup("The fan stopped.", "zh", "structure"))
        assert popup.height() == popup.outer.sizeHint().height()
        assert not popup.definition.isHidden()
    finally:
        popup.dismiss()
        store.close()


def test_popup_corner_drag_restores_layout_after_restart_and_can_reset(app, tmp_path):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    store = UserStore(tmp_path / "resize.sqlite3")
    popup = Popup(store)
    try:
        popup.set_result(LookupService().lookup("The fan stopped.", "zh", "structure"))
        popup.show()
        app.processEvents()
        width, height = popup.width(), popup.height()
        corner = QPoint(width - 11, height - 11)
        QTest.mousePress(popup, Qt.MouseButton.LeftButton, pos=corner)
        QTest.mouseMove(popup, corner + QPoint(61, 43))
        QTest.mouseRelease(popup, Qt.MouseButton.LeftButton, pos=corner + QPoint(61, 43))
        assert (popup.width(), popup.height()) == (width + 61, height)
        popup.set_result(LookupService().lookup("The fan stopped.", "zh", "structure"))
        assert (popup.width(), popup.height()) == (width + 61, height)
        saved = store.get("popup_layout_size")
        assert saved == {"width": width + 61, "height": height + 43}
        with_restarted_store = UserStore(tmp_path / "resize.sqlite3")
        try:
            reopened = Popup(with_restarted_store)
            reopened.set_result(LookupService().lookup("The fan stopped.", "zh", "structure"))
            assert (reopened.width(), reopened.height()) == (width + 61, height)
            reopened.more.setChecked(True)
            reopened.more.setChecked(False)
            assert reopened._manual_size == saved
            reopened.dismiss()
        finally:
            with_restarted_store.close()
        popup.reset_size()
        assert (popup.width(), popup.height()) == (width, height)
        assert store.get("popup_layout_size") == {}
    finally:
        popup.dismiss()
        store.close()


def test_word_popup_reveals_optional_details_when_expanded(app, tmp_path):
    store = UserStore(tmp_path / "density.sqlite3")
    popup = Popup(store)
    try:
        popup.set_result(LookupService().lookup("code"))
        popup._manual_size = {"width": 260, "height": 96}
        popup.resize_to_content()
        assert popup.example.isHidden() and not popup.pronunciation.isHidden()
        assert not popup.definition.isHidden()
        popup._manual_size = {"width": 420, "height": 270}
        popup.resize_to_content()
        assert not popup.example.isHidden()
        assert not popup.pronunciation.isHidden()
        popup._manual_size = {"width": 1400, "height": 2000}
        popup.resize_to_content()
        assert popup.width() <= 600
        assert popup.height() < 300
    finally:
        popup.dismiss()
        store.close()


def test_small_popup_keeps_primary_answer_in_the_viewport(app, tmp_path):
    from lingolite.models import LookupResult, ReadingGuide

    store = UserStore(tmp_path / "core-visible.sqlite3")
    popup = Popup(store)
    popup.show()
    try:
        popup.set_result(LookupService().lookup("code"))
        popup._manual_size = {"width": 260, "height": 68}
        popup.resize_to_content()
        app.processEvents()
        assert popup.scroll.verticalScrollBar().maximum() == 0
        assert popup.definition.geometry().bottom() < popup.scroll.viewport().height()

        source = ("The control program checks the configuration and reports the current status "
                  "to the operator before it enables the output.")
        popup.set_result(LookupResult(source, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        popup.explain_expression(f"word:current#{source.index('current')}")
        app.processEvents()
        assert not popup.definition.isHidden()
        assert f'word:output#{source.index("output")}' in popup.definition.text()
        assert popup.scroll.verticalScrollBar().maximum() == 0
        assert popup.inline_gloss.geometry().bottom() < popup.scroll.viewport().height()
        popup.definition.linkActivated.emit(f"word:output#{source.index('output')}")
        app.processEvents()
        assert popup.trail.current.term == "output"
        assert not popup.definition.isHidden()
        assert popup.scroll.verticalScrollBar().maximum() == 0

        popup._manual_size = {"width": 420, "height": 350}
        popup.resize_to_content()
        app.processEvents()
        assert not popup.definition.isHidden()
        assert popup.scroll.verticalScrollBar().maximum() == 0

        popup._manual_size = {"width": 260, "height": 68}
        popup.set_result(LookupResult(source, kind="sentence", view="native",
                                      translation="控制程序检查配置，向操作员报告当前状态，然后启用输出。"))
        app.processEvents()
        assert popup.scroll.verticalScrollBar().maximum() == 0
        assert popup.definition.geometry().bottom() < popup.scroll.viewport().height()
    finally:
        popup.dismiss()
        store.close()
