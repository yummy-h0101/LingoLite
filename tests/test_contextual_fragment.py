import pytest

from lingolite.sentences import LookupService, translation_warning


class UnexpectedModel:
    def translate(self, *_):
        raise AssertionError("Curated phrases should not require a model")


def test_unfinished_technical_phrase_uses_its_complement():
    reader = LookupService(translator=UnexpectedModel())
    sentence = "They fixed a bug in the code and restarted."
    start = sentence.index("bug")
    response = reader.translate_fragment("bug in", "en", "zh", sentence, (start, start + 6))
    assert response == "按原句：a bug in the code\n代码里的一个错误"
    assert reader.translate_fragment("a bug in the code", "en", "zh") == "代码里的一个错误"


def test_curated_electronics_phrase_preserves_comparison():
    reader = LookupService(translator=UnexpectedModel())
    assert reader.translate_fragment("draws less current", "en", "zh") == "吸取更少的电流"


def test_dependency_completion_provides_a_whole_phrase_to_the_model():
    pytest.importorskip("en_core_web_sm")

    class Translator:
        def translate(self, text, target, source):
            assert (text, target, source) == ("threshold of the device", "zh", "en")
            return "设备的阈值"

    reader = LookupService(translator=Translator())
    sentence = "The threshold of the device changed."
    reader.guide.structure(sentence)
    start = sentence.index("threshold")
    end = start + len("threshold of")
    assert reader.translate_fragment(sentence[start:end], "en", "zh", sentence, (start, end)) == (
        "按原句：threshold of the device\n设备的阈值"
    )


def test_warning_checks_quantities_registers_and_negation_without_changing_translation():
    source = "Do not set GPIOA_ODR outside 3.3 V or 20 mA."
    assert not translation_warning(source, "请勿将 GPIOA_ODR 设在 3.3 伏或 20 毫安之外。")
    warning = translation_warning(source, "将端口设在 3.3 毫安或 20 伏之外。")
    assert "3.3 V" in warning and "20 mA" in warning
    assert "GPIOA_ODR" in warning and "否定" in warning
    assert not translation_warning("Set the limit to 0x14.", "将上限设为 0x14。")
    assert "0x14" in translation_warning("Set the limit to 0x14.", "将上限设为 0x99。")
    assert "条件" in translation_warning("Enable output only if the switch is on.", "开关打开，启用输出。")
    assert not translation_warning("Enable the relay below 3.3 V.", "低于 3.3 伏时启用继电器。")
    assert "比较" in translation_warning("Enable the relay below 3.3 V.", "高于 3.3 伏时启用继电器。")
