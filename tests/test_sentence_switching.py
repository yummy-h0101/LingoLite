from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.sentences import LookupService
from lingolite.storage import UserStore


SOURCE = "These are useful expressions related to today's topic, not quotations from the talk."


def test_explicit_native_mode_is_not_overridden_by_english_native_language():
    result = LookupService().lookup(SOURCE, "en", "native")
    assert result.view == "native" and not result.reading_guide
    assert "母语当前设为 English" in result.message
    english = LookupService().lookup(SOURCE, "en", "english")
    assert english.view == "english" and english.reading_guide


def test_real_mode_button_clicks_switch_both_ways_after_nested_lookup(app, tmp_path):
    class Translator:
        def translate(self, text, target):
            assert text == SOURCE and target == "zh"
            return "这些是与今天主题相关的实用表达，并非讲座原话。"

    store = UserStore(tmp_path / "ui.sqlite3")
    panel = Popup(store)
    panel.pin.setChecked(True)
    service = LookupService(translator=Translator())
    requested = []
    def switch(view):
        requested.append(view)
        panel.loading(SOURCE, view=view)
        assert not panel.sentence_switch.isHidden()
        panel.set_result(service.lookup(SOURCE, "zh", view))
    panel.sentence_view_requested.connect(switch)
    panel.set_result(service.lookup(SOURCE, "zh", "english"))
    panel.show()
    app.processEvents()
    panel.explain_expression("word:expressions#17")
    for _ in range(4):
        QTest.mouseClick(panel.native_view, Qt.MouseButton.LeftButton)
        assert panel.result.view == "native" and panel.native_view.isChecked() and not panel.english_view.isChecked()
        assert panel.definition.text() == "这些是与今天主题相关的实用表达，并非讲座原话。"
        assert panel.inline_gloss.isHidden() and not panel.trail.pages
        QTest.mouseClick(panel.english_view, Qt.MouseButton.LeftButton)
        assert panel.result.view == "english" and panel.english_view.isChecked() and not panel.native_view.isChecked()
    assert requested == ["native", "english"] * 4
    assert panel.native_view.text() == "中文译文"
    panel.dismiss()
    store.close()


def test_structure_preview_can_lookup_before_analysis_and_keep_the_answer(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    popup = Popup(store)
    popup.loading(SOURCE, view="structure")
    assert popup.structure_preview and 'href="word:useful#10"' in popup.definition.text()
    popup.definition.linkActivated.emit("word:useful#10")
    assert popup.trail.current.term == "useful"
    assert not popup.inline_gloss.isHidden()
    popup.set_result(LookupResult(SOURCE, kind="sentence", view="structure",
                                  reading_guide=ReadingGuide(main_spans=((0, 5),))))
    assert not popup.structure_preview
    assert popup.trail.current.term == "useful"
    assert not popup.inline_gloss.isHidden()
    assert "font-weight:bold" in popup.definition.text()
    popup.definition.linkActivated.emit("word:expressions#17")
    assert popup.trail.current.term == "expressions"
    popup.dismiss()
    store.close()


def test_native_rendering_ignores_english_payload_and_loading_keeps_switches(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    panel = Popup(store)
    panel.set_result(LookupResult(SOURCE, kind="sentence", view="native", translation="中文译文",
                                 english_explanation="An English explanation.", reading_guide=ReadingGuide()))
    assert panel.definition.text() == "中文译文" and panel.match.isHidden()
    for view in ("english", "native"):
        panel.loading(SOURCE, view=view)
        assert not panel.sentence_switch.isHidden() and panel.word.isHidden()
        assert panel.definition.text() == "中文译文"
        assert panel.native_view.isChecked() and not panel.english_view.isChecked()
    panel.dismiss()
    store.close()


def test_pending_native_request_leaves_original_tab_selected_when_opening_word(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    panel = Popup(store)
    panel.loading(SOURCE, view="structure")
    panel.sentence_view_requested.connect(lambda view: panel.loading(SOURCE, view=view))
    panel.native_view.click()
    assert not panel.structure_preview
    panel.explain_expression("word:expressions#17")
    assert panel.english_view.isChecked() and not panel.native_view.isChecked()
    assert panel.trail.current.term == "expressions"
    panel.dismiss()
    store.close()


def test_reading_tab_honors_changed_preference_on_next_sentence(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    store.set("sentence_view", "english")
    panel = Popup(store)
    panel.set_result(LookupResult(SOURCE, kind="sentence", view="english", reading_guide=ReadingGuide()))
    store.set("sentence_view", "native")
    other = "Another test sentence."
    panel.loading(other, view="native")
    panel.set_result(LookupResult(other, kind="sentence", view="native", translation="另一句。"))
    requested = []
    panel.sentence_view_requested.connect(requested.append)
    panel.english_view.click()
    assert panel.english_view.text() == "原句" and requested == ["structure"]
    panel.dismiss()
    store.close()
