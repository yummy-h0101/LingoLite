from lingolite.contextual import fragment_cue
from lingolite.models import LookupResult, ReadingGuide
from lingolite.navigation import DefinitionTrail
from lingolite.panel import Popup
from lingolite.storage import UserStore


def lookup_at(trail, text, term, start=None):
    start = text.index(term) if start is None else start
    return trail.resolve_in_context(term, text, (start, start + len(term)), "en", "en")


def test_current_occurrences_and_plain_dictionary_candidates():
    trail = DefinitionTrail()
    text = "The current version of the device draws less current."
    adjective = lookup_at(trail, text, "current")
    noun = lookup_at(trail, text, "current", text.rindex("current"))
    assert adjective.context_chinese == "当前的"
    assert adjective.senses[adjective.recommended_index].part_of_speech == "a"
    assert noun.context_chinese == "电流"
    assert "electric" in noun.senses[noun.recommended_index].definition
    uncertain = lookup_at(trail, "I wondered what current meant.", "current")
    assert uncertain.recommended_index is None
    assert "线索不足" in uncertain.context_reason
    assert trail.resolve("current").context_chinese == ""


def test_figural_and_literal_occurrences():
    trail = DefinitionTrail()
    figurative = lookup_at(trail, "The proposal gained momentum after the meeting.", "momentum")
    assert figurative.key == "gain momentum"
    assert figurative.context_chinese == "逐渐形成势头"
    literal = lookup_at(trail, "The rolling ball gained momentum.", "momentum")
    assert literal.key == "momentum"
    assert literal.context_chinese == ""
    idiom = lookup_at(trail, "He refused to spill the beans about the secret.", "beans")
    assert idiom.key == "spill the beans" and idiom.context_chinese == "泄露秘密"
    assert lookup_at(trail, "Please do not spill the beans on the kitchen floor.", "beans").key != "spill the beans"


def test_technical_clicks_use_context_without_replacing_plain_dictionary_senses():
    trail = DefinitionTrail()
    sentence = "After the supply exceeds 3.3 V, charge the battery and fit a pull-up resistor."
    supply = lookup_at(trail, sentence, "supply")
    assert supply.context_chinese == "供电电压"
    assert supply.recommended_index == 0 and "voltage" in supply.definition
    assert supply.other_books[0].definition == trail.resolve("supply").definition

    charge = lookup_at(trail, sentence, "charge")
    assert charge.context_chinese == "充电"
    assert "electrical energy" in charge.senses[charge.recommended_index].definition
    assert lookup_at(trail, "She charged her batteries before leaving.", "charged").context_chinese == "充电"

    resistor = lookup_at(trail, sentence, "pull-up")
    assert resistor.key == "pull-up resistor" and resistor.context_chinese == "上拉电阻"
    assert resistor.recommended_index == 0 and "defaults to a high level" in resistor.definition
    assert lookup_at(trail, sentence, "resistor").key == "resistor"
    start = sentence.index("pull-up")
    assert fragment_cue(sentence, (start, start + len("pull-up resistor"))) == ("pull-up resistor", "上拉电阻")

    for text, term in (("The supply exceeds 3 tons.", "supply"), ("They charge the customer.", "charge"),
                       ("She did a pull-up at the gym.", "pull-up")):
        assert lookup_at(trail, text, term).context_chinese == ""


def test_popup_reveals_context_reason_and_chinese_without_losing_sentence(app, tmp_path):
    store = UserStore(tmp_path / "context.sqlite")
    popup = Popup(store)
    sentence = "The current version of the device draws less current."
    try:
        popup.set_result(LookupResult(sentence, kind="sentence", view="english", reading_guide=ReadingGuide()))
        popup.explain_expression(f"word:current#{sentence.rindex('current')}")
        assert "electric" in popup.gloss_definition.text()
        assert popup.gloss_context.isEnabled() and not popup.gloss_context.isHidden()
        assert popup.gloss_reason.isHidden()
        popup.gloss_context.click()
        assert not popup.gloss_reason.isHidden() and "draw" in popup.gloss_reason.text()
        popup.chinese.setChecked(True)
        assert popup.gloss_hint.text() == "电流"
        assert popup.result.source_text == sentence
    finally:
        popup.dismiss()
        store.close()


def test_popup_switches_between_technical_words_in_the_same_sentence(app, tmp_path):
    store = UserStore(tmp_path / "technical-context.sqlite")
    popup = Popup(store)
    sentence = "After the supply exceeds 3.3 V, charge the battery and fit a pull-up resistor."
    try:
        popup.set_result(LookupResult(sentence, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        popup.chinese.setChecked(True)
        for term, meaning in (("supply", "供电电压"), ("charge", "充电"), ("pull-up", "上拉电阻"),
                              ("supply", "供电电压")):
            anchor = f"word:{term}#{sentence.index(term)}"
            assert anchor in popup.definition.text()
            popup.definition.linkActivated.emit(anchor)
            assert popup.gloss_hint.text() == meaning
            assert not popup.inline_gloss.isHidden()
            assert popup.result.source_text == sentence
    finally:
        popup.dismiss()
        store.close()


def test_sentence_only_displays_the_current_answer(app, tmp_path):
    store = UserStore(tmp_path / "answers.sqlite")
    popup = Popup(store)
    sentence = "A bug in the code caused the crash."
    try:
        popup.set_result(LookupResult(sentence, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        popup.show_fragment_translation((2, 17), "代码里的一个错误")
        assert not popup.fragment_text.isHidden()
        popup.explain_expression("word:in#6")
        assert popup.fragment_text.isHidden()
        assert not popup.inline_gloss.isHidden()
        assert popup.gloss_reason.isHidden()
        assert popup.gloss_context.isHidden()

        popup.definition.setSelection(2, 15)
        popup.request_fragment()
        assert popup.inline_gloss.isHidden()
        assert popup.trail.current is None
        popup.show_fragment_translation((2, 17), "代码里的一个错误")
        assert not popup.fragment_text.isHidden()
        popup.go_back()
        assert popup.fragment_text.isHidden()
        assert popup.result.source_text == sentence
    finally:
        popup.dismiss()
        store.close()
