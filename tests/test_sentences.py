import json
import re
import zipfile

import pytest

from lingolite.dictionary import OfflineDictionary
from lingolite.models import Capability
from lingolite.sentences import (
    DictionaryReadingGuide, LookupService, OfflineSentenceTranslator, PROJECT_MODELS,
    _mask_literals, _restore_literals, install_translation_package, translation_warning,
)


class FakeTranslator:
    def __init__(self):
        self.calls = []

    def translate(self, text, target):
        self.calls.append((text, target))
        return "测试译文"


def test_words_and_exact_phrases_never_call_sentence_engine():
    translator = FakeTranslator()
    service = LookupService(translator=translator)
    for text in ("curious", "went", "take off", "zznotaword"):
        assert service.lookup(text).kind == "word"
    assert not translator.calls
    assert Capability.SENTENCE_TRANSLATION not in OfflineDictionary.capabilities


def test_sentence_routes_to_configured_native_language():
    translator = FakeTranslator()
    result = LookupService(translator=translator).lookup("This is a complete sentence.", "ja")
    assert translator.calls == [("This is a complete sentence.", "ja")]
    assert result.translation == "测试译文" and not result.entries
    assert result.target_language == "ja" and result.kind == "sentence"


def test_missing_language_has_no_chinese_fallback(tmp_path):
    result = LookupService(translator=OfflineSentenceTranslator((tmp_path,))).lookup("This is a complete sentence.", "ja")
    assert result.kind == "sentence" and result.translation is None
    assert "ja" in result.message and not result.available_capabilities


def test_real_offline_chinese_sentence():
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh/metadata.json").is_file():
        pytest.skip("Optional translation data not installed")
    result = LookupService().lookup("Although it was raining, she went for a walk.")
    assert result.translation and "雨" in result.translation and "散步" in result.translation
    assert "▁" not in result.translation
    assert Capability.SENTENCE_TRANSLATION in result.available_capabilities


def test_real_offline_technical_chinese_sentences():
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh/metadata.json").is_file():
        pytest.skip("Optional translation data not installed")
    service = LookupService()
    current = service.lookup("The device draws less current in sleep mode.")
    assert all(term in current.translation for term in ("消耗", "电流", "睡眠"))
    ordinary = service.lookup("Draw the current configuration.")
    assert "绘制" in ordinary.translation
    fan = service.lookup("The fan draws 300 mA.")
    assert "风扇" in fan.translation and not fan.message
    supply = service.lookup("Do not enable the output unless the supply exceeds 3.3 V.")
    assert "供电电压" in supply.translation and "3.3" in supply.translation and not supply.message
    resistor = service.lookup("Connect a pull-up resistor to the input pin.")
    assert "上拉电阻" in resistor.translation and not resistor.message
    resistor = service.lookup("Connect a pull-down resistor to the input pin.")
    assert "下拉电阻" in resistor.translation and not resistor.message
    for bound, expected in (("no more than", "不超过"), ("less than", "不到")):
        board = service.lookup(f"The board draws {bound} 350 mA.")
        assert not board.message
        assert all(term in board.translation for term in ("电路板", "消耗", expected, "350"))
    register = service.lookup("Write 0x00000000 to GPIOA_ODR, then check whether it reads 0xFFFFFFFF.")
    assert all(term in register.translation for term in ("GPIOA_ODR", "0x00000000", "0xFFFFFFFF"))
    assert not register.message
    label = service.lookup("Click “高级设置” to continue.")
    assert label.source_language == "en" and "高级设置" in label.translation and not label.message
    short_label = service.lookup("Click “保存”。")
    assert short_label.source_language == "en" and not short_label.message
    assert "保存" in short_label.translation and any(verb in short_label.translation for verb in ("点击", "单击"))


def test_comparison_warning_accepts_connector_and_still_checks_direction():
    source = "The output is enabled only if the input voltage is at least 3.3 V."
    assert not translation_warning(source, "只有输入电压至少为3.3伏时，才启用输出。")
    assert "比较关系" in translation_warning(source, "只有输入电压至多为3.3伏时，才启用输出。")
    assert "比较关系" in translation_warning(source, "只有输入电压不至少为3.3伏时，才启用输出。")
    assert "取电含义" in translation_warning("The board draws no more than 350 mA.", "董事会的画幅不超过350mA。")


@pytest.mark.parametrize(("source", "state"), [
    ("Power must remain off until the test finishes.", r"关闭|断电"),
    ("Keep the power off until the test finishes.", r"关掉|关闭|断电"),
])
def test_offline_retains_power_off_in_instructions(source, state):
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh/metadata.json").is_file():
        pytest.skip("Optional translation data not installed")
    result = LookupService().lookup(source)
    assert not result.message
    assert "电源" in result.translation and "测试结束" in result.translation
    assert re.search(state, result.translation)


def test_power_off_warning_reaches_lookup_result():
    class IncorrectTranslator:
        def translate(self, text, target):
            return "电源必须保持开启直到测试结束，然后关闭指示灯。"

    source = "Power must remain off until the test finishes."
    service = LookupService(translator=IncorrectTranslator())
    assert "关闭状态" in service.lookup(source).message
    assert "关闭状态" in translation_warning(source, "电源必须保持到测试结束。")
    assert "关闭状态" in translation_warning(source, "不要保持断电。")
    assert "关闭状态" in translation_warning(source, "电源必须保持启动，测试结束后关闭电源。")
    assert "关闭状态" in translation_warning(source, "必须接通电源直到测试结束，然后关闭电源。")
    assert not translation_warning(source, "测试结束前保持断电。")
    assert not translation_warning(source, "测试结束前请勿接通电源。")
    assert not translation_warning(source, "电源在测试结束前必须关闭，之后可开启电源。")
    assert not translation_warning("Keep off the grass until noon.", "中午前请勿踩踏草地。")
    assert not translation_warning("Power must not remain off after the test.", "测试后电源不能一直关闭。")


def test_offline_distinguishes_wiring_and_airport_terminals():
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh/metadata.json").is_file():
        pytest.skip("Optional translation data not installed")
    service = LookupService()
    wiring = service.lookup("Connect the red wire to terminal 1 and the black wire to terminal 2.")
    assert not wiring.message
    assert re.search(r"红[^,，]*端子\s*1", wiring.translation)
    assert re.search(r"黑[^,，]*端子\s*2", wiring.translation)
    flight = service.lookup("Connect to Wi-Fi at terminal 2.")
    assert "航站楼" in flight.translation and "端子" not in flight.translation and not flight.message
    mixed = service.lookup("Connect the red wire to terminal 1 and wait at terminal 2 for the flight.")
    assert not mixed.message
    assert "端子 1" in mixed.translation and "2号航站楼" in mixed.translation


def test_wiring_warning_checks_terminal_labels_and_wire_pairing():
    source = "Connect the red wire to terminal 1 and the black wire to terminal 2."
    for incorrect in (
        "将红线接通1号航站楼，将黑线接通2号航站楼。",
        "将红线接至端子2，将黑线接至端子1。",
        "红线和黑线分别接到端子2和端子1。",
        "将红线接到1号端子，将黑线接到2号航站楼。",
    ):
        assert "端子" in translation_warning(source, incorrect)
    assert not translation_warning(source, "黑线接至2号端子，红线接至1号端子。")
    assert not translation_warning(source, "红线和黑线分别接到端子1和端子2。")
    assert "端子" in translation_warning("Connect the red wire to terminal 1.", "将红线接至端子10。")


def test_offline_wiring_keeps_passive_terminal_labels_and_ids():
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh/metadata.json").is_file():
        pytest.skip("Optional translation data not installed")
    service = LookupService()
    for source, label in (
        ("Terminal 1 is connected to the red wire.", "1"),
        ("The red wire must be connected to terminal 1.", "1"),
        ("Connect the red wire to terminal TB1.", "TB1"),
        ("Terminal TB1 is connected to the red wire.", "TB1"),
        ("Connect terminal TB1 to the red wire.", "TB1"),
    ):
        result = service.lookup(source)
        assert result.translation and "红线" in result.translation, source
        assert f"端子 {label}" in result.translation and not result.message, (source, result)
    negative = service.lookup("The red wire must not be connected to terminal TB1.")
    assert "端子 TB1" in negative.translation and "不得" in negative.translation and not negative.message
    reverse_negative = service.lookup("Terminal TB1 must not be connected to the red wire.")
    assert "端子 TB1" in reverse_negative.translation and "不得" in reverse_negative.translation and not reverse_negative.message
    mixed = service.lookup("Terminal TB1 is connected to the red wire, and terminal 2 is connected to the airport shuttle.")
    assert "端子 TB1" in mixed.translation and "2号航站楼" in mixed.translation and not mixed.message
    for transport in ("cable car station", "cable-car station"):
        shuttle = service.lookup(f"Terminal 2 is connected to the {transport}.")
        assert "航站楼" in shuttle.translation and "端子" not in shuttle.translation


def test_passive_wiring_warning_checks_exact_alphanumeric_label():
    source = "Terminal TB1 is connected to the red wire."
    assert "端子 TB1" in translation_warning(source, "TB1航站楼与红线相接。")
    assert "端子 TB1" in translation_warning(source, "端子TB10与红线相接。")
    assert "端子 TB1" in translation_warning("Connect the wire to terminal TB1.", "将电线接至端子TB1-2。")
    assert not translation_warning(source, "TB1接线端子与红线相接。")
    assert not translation_warning(
        "Terminal 2 is connected to the cable car station.", "2号航站楼与缆车站相连。"
    )


@pytest.mark.parametrize("psi", ["psi", "PSI"])
def test_pressure_warning_distinguishes_pressure_from_area(psi):
    source = f"Set the pressure to 30 {psi}."
    assert f"30 {psi}" in translation_warning(source, "将压力设为30平方厘米。")
    assert not translation_warning(source, "将压力设为30 psi。")
    assert not translation_warning(source, "将压力设为30磅力每平方英寸。")
    assert f"30 {psi}" in translation_warning(source, "压力应在20 psi，保持30秒。")


def test_bad_pressure_unit_and_missing_label_are_visible_in_lookup_results():
    class IncorrectTranslator:
        def translate(self, text, target):
            return "将压力设为30平方厘米。" if "pressure" in text else "退出前请点击关闭。"

    service = LookupService(translator=IncorrectTranslator())
    for text, missing in (("Set the pressure to 30 psi.", "30 psi"), ("Click 保存 before quitting.", "保存")):
        result = service.lookup(text)
        assert result.translation and missing in result.message


def test_offline_reading_preserves_menu_labels_and_device_meanings():
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh/metadata.json").is_file():
        pytest.skip("Optional translation data not installed")
    service = LookupService()
    for unit in ("30 psi", "30 PSI"):
        result = service.lookup(f"Set the pressure to {unit}.")
        assert unit in result.translation and "压力" in result.translation and not result.message
    for text, label in (("Click 保存 before quitting.", "保存"),
                        ("Select 设置 to continue.", "设置"),
                        ("Click “保存” before quitting.", "保存")):
        result = service.lookup(text)
        assert result.source_language == "en" and label in result.translation and not result.message
        assert any(verb in result.translation for verb in ("选择", "单击", "点击"))
    instruction = service.lookup("Select 设置 to continue.").translation
    assert instruction.index("继续") < instruction.index("选择") < instruction.index("设置")
    device = "The printer works out of the box."
    readiness = service.lookup(device).translation
    assert all(term in readiness for term in ("打印机", "立即", "没有任何设置", "工作"))
    start = device.index("out of the box")
    assert service.translate_fragment(device[start:-1], "en", "zh", device, (start, len(device) - 1)) == "开箱即用"
    literal = service.lookup("Take the printer out of the box.").translation
    assert ("盒" in literal or "箱" in literal) and "取" in literal and "开箱即用" not in literal
    puppy = service.lookup("The puppy runs out of the box.").translation
    assert "狗" in puppy and ("盒" in puppy or "箱" in puppy) and "开箱即用" not in puppy
    for text in ("Fan stopped.", "Fan stopped", "The fan stopped."):
        result = service.lookup(text)
        assert "风扇" in result.translation and "停" in result.translation and "stopped" not in result.translation


def test_restore_technical_literals_rejects_missing_and_duplicated_anchors():
    original = "Set GPIOA_ODR to 0xFF, then click “设置 0xFE”."
    masked, anchors = _mask_literals(original)
    assert len(anchors) == 3
    assert _restore_literals(masked, anchors) == original
    anchor = next(iter(anchors)).upper()
    assert _restore_literals(masked + " " + anchor, anchors) is None
    assert _restore_literals(masked.replace(anchor.replace("X", "x"), ""), anchors) is None
    assert "高级设置" in translation_warning("Click “高级设置” to continue.", "单击“选项”继续。")


def test_english_guide_uses_attested_dictionary_and_syntax():
    pytest.importorskip("spacy")
    pytest.importorskip("en_core_web_sm")
    translator = FakeTranslator()
    reader = DictionaryReadingGuide(OfflineDictionary())
    guide = reader.explain("Although it was raining, she went for a walk.")
    assert guide
    assert any(c.role == "Subject" and c.text == "she" for c in guide.clauses)
    assert any(c.role == "Adverbial clause" and "raining" in c.text for c in guide.clauses)
    assert any("contrast" in note for note in guide.grammar_notes)
    dictionary = OfflineDictionary()
    for item in guide.expressions:
        assert any(item.definition == sense.definition for entry in dictionary.lookup(item.term).entries for sense in entry.senses)


def test_relative_clause_explains_its_head_without_inventing_pronoun_reference():
    pytest.importorskip("en_core_web_sm")
    guide = DictionaryReadingGuide(OfflineDictionary()).explain("The book that you lent me was very interesting.")
    assert any(c.role == "Relative clause" and "lent" in c.text for c in guide.clauses)
    assert any("book" in note and "that" in note for note in guide.grammar_notes)
    assert "not a verified whole-sentence paraphrase" in guide.limitations


def test_dictionary_only_guide_survives_no_parser(monkeypatch):
    guide = DictionaryReadingGuide(OfflineDictionary())
    monkeypatch.setattr(guide, "_load_parser", lambda: None)
    result = guide.explain("She decided to give up the plan.")
    assert not result.clauses
    assert any(item.term == "give up" for item in result.expressions)
    assert any("not installed" in note for note in result.grammar_notes)


def test_english_native_goes_to_english_reading_guide(monkeypatch):
    guide = DictionaryReadingGuide(OfflineDictionary())
    monkeypatch.setattr(guide, "_load_parser", lambda: None)
    translator = FakeTranslator()
    result = LookupService(translator=translator, guide=guide).lookup("She decided to give up.", "en", "english")
    assert result.view == "english" and result.reading_guide and not translator.calls


def make_model(path, extra=()):
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in (("metadata.json", json.dumps({"from_code":"en", "to_code":"zh", "package_version":"1.9"})),
                           ("sentencepiece.model", b"fixture"), ("model/model.bin", b"fixture"),
                           ("model/config.json", "{}"), *extra):
            archive.writestr("pair/" + name, data)


def test_import_validates_data_and_keeps_attribution(tmp_path):
    archive = tmp_path / "model.argosmodel"
    make_model(archive, (("README.md", "Original model attribution"),))
    target = install_translation_package(archive, tmp_path / "models")
    assert (target / "sentencepiece.model").read_bytes() == b"fixture"
    assert (target / "README.md").read_text() == "Original model attribution"
    assert json.loads((target / "import.json").read_text())["archive_sha256"]
    with pytest.raises(ValueError, match="已经安装"):
        install_translation_package(archive, tmp_path / "models")


def test_model_archive_cannot_escape_destination(tmp_path):
    archive = tmp_path / "evil.argosmodel"
    make_model(archive, (("model/../../escape.txt", "bad"),))
    with pytest.raises(ValueError, match="非法路径"):
        install_translation_package(archive, tmp_path / "models")
    assert not (tmp_path / "escape.txt").exists()


def test_long_input_does_not_load_engine():
    translator = FakeTranslator()
    assert LookupService(translator=translator).lookup("x " * 1000).message
    assert not translator.calls

