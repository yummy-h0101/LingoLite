import html
import io
import json
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lingolite.dialogs import SettingsDialog
from lingolite.languages import is_supported_selection, selection_language
from lingolite.local_dictionary import LocalDictionary, import_dictionary
from lingolite.models import LearnerProfile, LookupResult, ReadingGuide
from lingolite.navigation import DefinitionTrail
from lingolite.panel import Popup
from lingolite.providers import SentenceService, SentenceServiceConfig
from lingolite.sentences import LookupService, OfflineSentenceTranslator, install_translation_package
from lingolite.storage import UserStore
from dictionary_fixtures import mdx


def test_mixed_script_selection_uses_dominant_language():
    sample = "put useful reasoning behind an optional 「为什么？」 that appears only when the app has a specific clue to share."
    assert selection_language(sample, "en", "zh") == "en"
    assert selection_language("这是一个用于阅读注释的 API。", "en", "zh") == "zh"
    assert selection_language("点击 Settings → Dictionary", "en", "zh") == "zh"
    assert selection_language("请安装 Microsoft Visual C++ Redistributable。", "en", "zh") == "zh"
    assert selection_language("このアプリでAPIをテストします。", "en", "zh") == "ja"

    class Translator:
        def translate(self, text, target):
            assert text == sample and target == "zh"
            return "把有用的判断依据放在可选的「为什么？」入口中。"

    result = LookupService(translator=Translator()).lookup(sample, "zh", "native")
    assert result.source_language == "en"
    assert result.translation


def test_short_command_with_quoted_cjk_control_label_is_english():
    assert selection_language('Click “保存”。', "de", "zh") == "en"
    assert selection_language('Click on “保存”。', "en", "zh") == "en"
    assert selection_language('点击 “Save”。', "en", "zh") == "zh"
    assert selection_language('“保存”ボタンを押します。', "en", "zh") == "ja"


def test_english_menu_commands_accept_unquoted_labels_without_reclassifying_cjk():
    for source in ("Click 保存 before quitting.", "Select 设置 to continue.", "Please click 保存.", "Click on 保存."):
        assert selection_language(source, "en", "zh") == "en"
    assert selection_language("退出前请点击保存。", "en", "zh") == "zh"
    assert selection_language("保存ボタンをクリックします。", "en", "zh") == "ja"
    assert selection_language("Click 保存按钮来继续。", "en", "zh") == "zh"
    assert selection_language("Click 是要點擊的意思。", "en", "zh") == "zh"
    assert selection_language("Click 是点击。", "en", "zh") == "zh"


@pytest.mark.parametrize("source,word", [("zh", "语言"), ("ja", "言語"), ("de", "Sprache"), ("en", "language")])
@pytest.mark.parametrize("target", ["zh", "ja", "de", "en"])
def test_bundled_dictionaries_query_each_language_direction(tmp_path, source, word, target):
    result = LocalDictionary(tmp_path).lookup_languages(word, source, target)
    assert result.entries, (source, target, result.message)
    assert result.source_language == source and result.target_language == target
    assert all(s.definition.strip() and s.source for e in result.entries for s in e.senses)


def test_imported_german_and_japanese_are_isolated_by_language_and_legacy_english_still_works(tmp_path):
    directory = tmp_path / "dictionaries"
    de = import_dictionary(mdx(tmp_path / "de.mdx", {"Gift": "Eine gesundheitsschädliche Substanz."}), directory,
                           kind="multilingual", source_language="de", target_language="de")
    dezh = import_dictionary(mdx(tmp_path / "dezh.mdx", {"Gift": "毒物；毒药。"}), directory,
                           kind="multilingual", source_language="de", target_language="zh")
    ja = import_dictionary(mdx(tmp_path / "ja.mdx", {"学校": "教育を行う施設。"}), directory,
                           kind="multilingual", source_language="ja", target_language="ja")
    legacy = import_dictionary(mdx(tmp_path / "en.mdx", {"gift": "A thing given freely."}), directory)
    dictionary = LocalDictionary(directory, [de, dezh, ja, legacy])
    assert dictionary.lookup_languages("Gift", "de", "de").entries[0].senses[0].definition == "Eine gesundheitsschädliche Substanz."
    assert dictionary.native_hints("Gift", "de", "zh")[0] == "毒物；毒药。"
    assert dictionary.lookup_languages("学校", "ja", "ja").entries[0].senses[0].definition == "教育を行う施設。"
    assert dictionary.lookup("gift").entries[0].senses[0].definition == "A thing given freely."
    de["enabled"] = False
    dictionary.config = (de, dezh, ja, legacy)
    assert dictionary.lookup_languages("Gift", "de", "de").entries[0].senses[0].definition != "Eine gesundheitsschädliche Substanz."


def test_lookup_and_navigation_cache_keep_source_and_definition_languages_separate(tmp_path):
    dictionary = LocalDictionary(tmp_path)
    trail = DefinitionTrail(dictionary)
    german = trail.resolve("Gift", "de", "de")
    english = trail.resolve("gift", "en", "en")
    assert german.found and english.found and german.definition != english.definition
    assert len(trail.cache) == 2
    assert (german.source_language, english.source_language) == ("de", "en")


def test_sentence_prompts_and_results_follow_learning_language_in_both_views():
    requests = []
    def transport(request, timeout):
        requests.append(json.loads(request.data))
        return io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": '{"text":"result"}'}}]}).encode())
    remote = SentenceService(SentenceServiceConfig(True, "https://example.com/v1", "fixture", "fixture"), transport)
    service = LookupService(sentence_service=remote)
    native = service.lookup("Das ist ein vollständiger Satz.", "zh", "native", "de")
    learning = service.lookup("Das ist ein vollständiger Satz.", "zh", "learning", "de")
    assert native.target_language == "zh" and native.source_language == "de" and native.translation == "result"
    assert learning.target_language == "de" and learning.learning_explanation == "result"
    assert learning.english_explanation is None
    assert "简体中文" in requests[0]["messages"][0]["content"]
    assert "B1 German" in requests[1]["messages"][0]["content"]
    assert "B1 English" not in requests[1]["messages"][0]["content"]


def test_non_english_offline_reading_and_missing_translation_are_explicit(tmp_path):
    service = LookupService(translator=OfflineSentenceTranslator((tmp_path,)))
    reading = service.lookup("私は毎日日本語を勉強しています。", "de", "learning", "ja")
    assert reading.kind == "sentence" and reading.reading_guide and reading.target_language == "ja"
    missing = service.lookup("私は毎日日本語を勉強しています。", "de", "native", "ja")
    assert missing.translation is None and "ja" in missing.message and "de" in missing.message
    assert not missing.available_capabilities


def test_model_import_accepts_non_english_source_and_preserves_pair(tmp_path):
    file = tmp_path / "de-ja.argosmodel"
    with zipfile.ZipFile(file, "w") as archive:
        for name, value in [("metadata.json", json.dumps({"from_code": "de", "to_code": "ja"})),
                            ("sentencepiece.model", "test"), ("model/model.bin", "test"), ("model/config.json", "{}")]:
            archive.writestr("pair/" + name, value)
    path = install_translation_package(file, tmp_path / "models")
    translator = OfflineSentenceTranslator((tmp_path / "models",))
    assert path.name == "de-ja" and translator.find_package("ja", "de") == path
    assert translator.find_package("ja", "en") is None


def test_settings_persist_independent_languages_and_reject_equal_pair_before_writing(app, tmp_path):
    class Startup:
        def is_enabled(self): return False
        def set_enabled(self, enabled): pass
    store = UserStore(tmp_path / "user.sqlite3")
    dialog = SettingsDialog(store, lambda key: None, startup=Startup())
    dialog.native_language.setCurrentIndex(dialog.native_language.findData("ja"))
    dialog.learning_language.setCurrentIndex(dialog.learning_language.findData("de"))
    dialog.sentence_mode.setCurrentIndex(dialog.sentence_mode.findData("learning"))
    dialog.apply()
    assert store.profile().native_language == "ja"
    assert store.profile().target_language == store.profile().explanation_language == "de"
    assert store.get("sentence_view") == "learning"
    dialog = SettingsDialog(store, lambda key: None, startup=Startup())
    dialog.native_language.setCurrentIndex(dialog.native_language.findData("de"))
    dialog.apply()
    assert "不同" in dialog.error.text() and store.profile().native_language == "ja"
    dialog.close()
    store.close()


def test_popup_german_switch_and_japanese_native_assistance(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    store.set_profile(LearnerProfile(native_language="ja", target_language="de", explanation_language="de"))
    popup = Popup(store)
    popup.pin.setChecked(True)
    popup.set_result(LookupService().lookup("Das ist eine Sprache.", "ja", "learning", "de"))
    popup.show()
    requested = []
    popup.sentence_view_requested.connect(requested.append)
    QTest.mouseClick(popup.native_view, Qt.MouseButton.LeftButton)
    QTest.mouseClick(popup.english_view, Qt.MouseButton.LeftButton)
    assert requested == ["native", "learning"]
    assert popup.native_view.text() == "日语译文" and popup.english_view.text() == "德语阅读"
    assert popup.chinese.text() == popup.gloss_chinese.text() == "日"
    popup.set_result(LookupService().lookup("Sprache", "ja", "learning", "de"))
    popup.chinese.setChecked(True)
    assert "言語" in popup.hint.text() or "言葉" in popup.hint.text()
    popup.dismiss()
    store.close()


def test_unicode_links_preserve_german_words_and_segment_japanese(app, tmp_path):
    store = UserStore(tmp_path / "ui.sqlite3")
    store.set_profile(LearnerProfile(native_language="zh", target_language="ja", explanation_language="ja"))
    popup = Popup(store)
    popup.set_result(LookupResult("私は学校に行きます。", source_language="ja", target_language="ja",
                                kind="sentence", view="learning", reading_guide=ReadingGuide()))
    links = [(html.unescape(u), html.unescape(v)) for u,v in re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', popup.definition.text())]
    school = next(u for u,v in links if v == "学校")
    popup.explain_expression(school)
    assert popup.trail.current.entry.found and popup.trail.current.entry.source_language == "ja"
    german = popup.linked_text("größer für Straße", "definition")
    assert all(term in german for term in ["größer", "für", "Straße"])
    popup.dismiss()
    store.close()


@pytest.mark.parametrize("text", ["Das ist schön.", "日本語の勉強", "学习德语", "English words", "größer"])
def test_automatic_selection_accepts_all_priority_languages(text):
    assert is_supported_selection(text)


def test_selection_scripts_and_latin_sentence_hints():
    assert selection_language("Das ist eine Sprache.", "en", "de") == "de"
    assert selection_language("The house is small.", "de", "en") == "en"
    assert selection_language("私は学生です。", "de", "zh") == "ja"
    assert not is_supported_selection("123 -- 😀")


def test_offline_pivot_passes_intermediate_text_and_unloads_unrelated_models(tmp_path):
    class Engine:
        released = False
        def __init__(self, value): self.value = value
        def translate_batch(self, tokens, **kwargs):
            return [SimpleNamespace(hypotheses=[[self.value]]) for _ in tokens]
        def unload_model(self, **kwargs): self.released = True
    class Tokenizer:
        def __init__(self): self.inputs = []
        def encode(self, text, out_type=str):
            self.inputs.append(text)
            return [text]
        def decode(self, tokens): return " ".join(tokens)
    translator = OfflineSentenceTranslator((tmp_path,))
    installed = {("de", "en"), ("en", "ja")}
    translator.find_package = lambda target, source="en": Path("fixture") if (source,target) in installed else None
    german, japanese, unused = Tokenizer(), Tokenizer(), Engine("unused")
    translator._loaded = {"de-en": (Engine("The house is small."), german, ""),
                          "en-ja": (Engine("家は小さいです。"), japanese, ""), "zh-en": (unused, Tokenizer(), "")}
    assert translator.translate("Das Haus ist klein.", "ja", "de") == "家は小さいです。"
    assert japanese.inputs == ["The house is small."] and unused.released
    assert set(translator._loaded) == {"de-en", "en-ja"}


def test_pivot_translation_is_identified_in_result():
    class Translator:
        def translate(self, text, target, source="en"): return "家は小さいです。"
        def route(self, target, source="en"): return (source,"en",target)
    result = LookupService(translator=Translator()).lookup("Das Haus ist klein.", "ja", "native", "de")
    assert "de→en→ja" in result.source_provider and "中转" in result.message
    assert result.source_language == "de" and result.target_language == "ja"
