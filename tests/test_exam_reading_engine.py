import pytest

from lingolite.dictionary import OfflineDictionary
from lingolite.sentences import DictionaryReadingGuide, LookupService, PROJECT_MODELS, translation_warning


FESTIVAL = (
    "The coastal athletic festival held every two years in honor of Amina, founder of the sailing club, "
    "eventually lost its local character, became first a national event and then, after the rules against "
    "foreign competitors had been abolished, international."
)
FINDINGS = "The findings do not rule out a role for diet, but they suggest that sleep is a stronger predictor of attention."
EMPHASIS = "It was not until the spring of that year that she was introduced to Pierre Curie."
FORMAL_LANGUAGE = "In both oral and written English, talking is triumphing over speaking, spontaneity over craft."
PURPOSE = "The policy was introduced not so much to save money as to give local schools more control."
WHETHER_CONTRAST = "What matters is not whether the policy is popular, but whether it can be put into practice."
LOW_CHANCE = "Both you and she know that if you are not sure what you want, you are not likely to find it."


@pytest.fixture(scope="module")
def guide():
    pytest.importorskip("en_core_web_sm")
    return DictionaryReadingGuide(OfflineDictionary())


def span_text(text, spans):
    return {text[start:end] for start, end in spans}


def test_main_predicates_exclude_reduced_relative_and_include_coordinates(guide):
    festival = guide.structure(FESTIVAL)
    assert {"festival", "lost", "became"} <= span_text(FESTIVAL, festival.main_spans)
    assert not {"held", "abolished"} & span_text(FESTIVAL, festival.main_spans)

    findings = guide.structure(FINDINGS)
    assert {"findings", "rule", "out", "they", "suggest"} <= span_text(FINDINGS, findings.main_spans)
    assert not {"role", "sleep"} & span_text(FINDINGS, findings.main_spans)
    assert "but" in span_text(FINDINGS, findings.connector_spans)
    assert (FINDINGS.index("rule"), "v") in findings.word_parts
    assert (FINDINGS.index("role"), "n") in findings.word_parts

    published = "The study published last year changed the debate and reshaped policy."
    main = span_text(published, guide.structure(published).main_spans)
    assert {"study", "changed", "reshaped"} <= main
    assert "published" not in main


def test_emphasis_marks_time_connector_and_content_predicate(guide):
    reading = guide.structure(EMPHASIS)
    assert "not until" in span_text(EMPHASIS, reading.connector_spans)
    assert {"she", "introduced"} <= span_text(EMPHASIS, reading.main_spans)


def test_missing_model_keeps_safe_lexical_connectors(monkeypatch):
    reading = DictionaryReadingGuide(OfflineDictionary())
    monkeypatch.setattr(reading, "_load_parser", lambda: None)
    result = reading.structure(FINDINGS)
    assert not result.main_spans and "句法模型" in result.structure_notice
    assert "but" in span_text(FINDINGS, result.connector_spans)


def test_time_focus_and_comparison_checks_distinguish_meaning_from_word_forms():
    assert not translation_warning(EMPHASIS, "直到当年春天，她才认识皮埃尔·居里。")
    assert "时间范围" in translation_warning(EMPHASIS, "她在当年春天之前就认识了皮埃尔·居里。")
    assert not translation_warning("not until", "直到...才...")
    limited = "The changed policy led to no more than a slight improvement."
    assert not translation_warning(limited, "改变后的政策只带来了轻微的改善。")
    assert not translation_warning(PURPOSE, "这项政策与其说是为了省钱，不如说是为了让各地学校获得更多自主权。")
    assert "侧重关系" in translation_warning(PURPOSE, "实施这项政策是为了省钱，也是为了让地方学校有更多自主权。")
    assert "侧重关系" in translation_warning(PURPOSE, "这项政策与其说是为了让地方学校获得更多自主权，不如说是为了省钱。")
    assert "对比关系" in translation_warning(FORMAL_LANGUAGE, "随意说话和讲究的表达都受到欢迎，自发发挥和精心推敲也一样。")
    assert "对比关系" in translation_warning(FORMAL_LANGUAGE, "讲究的表达胜过随意说话，精心推敲则胜过即兴发挥。")
    compound = "It was not until spring that she started, and she never received an invitation."
    assert not translation_warning(compound, "春天之前她一直未开始，而且她从未收到邀请。")
    assert "否定关系" in translation_warning(compound, "春天之前她一直未开始，而且她收到了邀请。")
    repeated = "She did not start until spring. It was not until autumn that the team joined."
    assert not translation_warning(repeated, "她直到春天才开始。团队直到秋天才加入。")
    assert "时间范围" in translation_warning(repeated, "她直到春天才开始。团队在秋天之前就加入了。")


def test_temporal_months_and_parallel_negations_stay_assigned_to_the_right_clauses():
    timing = "She did not start until May. It was not until October that the team joined."
    assert not translation_warning(timing, "她直到五月才开始。团队直到10月才加入。")
    assert "时间范围" in translation_warning(timing, "她直到十月才开始。团队直到五月才加入。")

    parallel = "The scientists did not reject the idea, but they did not accept it either."
    assert not translation_warning(parallel, "科学家既没有拒绝这个观点，也没有接受它。")
    assert not translation_warning(parallel, "科学家没有表示拒绝或接受。")
    assert "并列否定" in translation_warning(parallel, "科学家拒绝了这个观点，但也没接受它。")


def test_whether_focus_and_low_chance_have_specific_translation_checks():
    assert "取舍关系" in translation_warning(WHETHER_CONTRAST, "重要的是政策是否受到欢迎，能否付诸实践。")
    assert not translation_warning(WHETHER_CONTRAST, "关键不在于政策是否受欢迎，而在于能否付诸实践。")
    assert not translation_warning(WHETHER_CONTRAST, "关键是能否付诸实践，而非政策是否受欢迎。")
    neutral = "The review considered whether the material was cheap or whether it would last."
    assert not translation_warning(neutral, "审查考虑了材料便宜与否，或者它是否耐用。")

    assert "可能性程度" in translation_warning(LOW_CHANCE, "你和她都知道，如果你不确定自己想要什么，你就不可能找到它。")
    assert not translation_warning(LOW_CHANCE, "你和她都知道，如果你不确定自己想要什么，就很难找到它。")
    assert not translation_warning("not likely to find it", "很难找到它。")
    assert not translation_warning("It is not likely to be impossible.", "这不太可能是无法完成的。")
    assert "可能性程度" in translation_warning("It is not likely to be impossible.", "这不可能是无法完成的。")
    assert "可能性程度" in translation_warning("not likely to be impossible to fix", "很可能无法修复")
    assert not translation_warning("not likely to be impossible to fix", "很可能可以修复")
    assert not translation_warning("It is not likely to fail, but repair is impossible.", "它不太可能出故障，但无法维修。")
    assert "否定关系" in translation_warning("They do not agree and are not likely to return.", "他们同意，也很难回来。")


@pytest.fixture(scope="module")
def service():
    pytest.importorskip("ctranslate2")
    pytest.importorskip("sentencepiece")
    if not (PROJECT_MODELS / "en-zh" / "metadata.json").is_file():
        pytest.skip("local English to Chinese model is missing")
    return LookupService()


def test_offline_translation_preserves_exam_comparisons(service):
    language = service.lookup(FORMAL_LANGUAGE).translation
    assert all(word in language for word in ("随意", "讲究", "自发", "推敲"))
    assert sum(language.count(word) for word in ("胜过", "战胜", "压过")) == 2
    assert "飞行器" not in language and "说话胜过说话" not in language

    purpose = service.lookup(PURPOSE).translation
    assert ("部分" in purpose and "主要" in purpose) or ("与其说" in purpose and "不如说" in purpose)
    assert purpose.index("主要" if "主要" in purpose else "不如说") < purpose.index("学校")

    festival = service.lookup(FESTIVAL).translation
    assert "地方特色" in festival and "参赛限制" in festival
    assert festival.index("全国") < festival.index("国际")
    assert not translation_warning(FESTIVAL, festival)


def test_fragment_uses_the_source_comparison_or_word_sense(service):
    for source, fragment, key in (
        (FORMAL_LANGUAGE, "spontaneity over craft", "精心推敲"),
        (FESTIVAL, "local character", "地方特色"),
        (PURPOSE, "not so much", "不如说"),
    ):
        start = source.index(fragment)
        actual = service.translate_fragment(source[start:start + len(fragment)], "en", "zh", source,
                                            (start, start + len(fragment)))
        assert key in actual


@pytest.mark.parametrize("source", [
    WHETHER_CONTRAST,
    "The relevant question is not whether the material is cheap but whether it will last.",
    "What matters is not whether it is popular, but whether, as critics put it, it works.",
])
def test_argos_preserves_both_options_and_the_focus(source, service):
    result = service.lookup(source)
    assert not result.message
    assert any(word in result.translation for word in ("不是", "而非", "不在于", "并非"))
    assert any(word in result.translation for word in ("而是", "而在于", "而不是", "而非"))
    assert "是否" in result.translation or "能否" in result.translation

    expression = source[source.index("not whether"):].rstrip(".")
    start = source.index(expression)
    fragment = service.translate_fragment_result(expression, "en", "zh", source, (start, start + len(expression)))
    assert any(word in fragment.definition for word in ("不是", "不在于"))
    assert any(word in fragment.definition for word in ("而是", "而在于"))


def test_argos_keeps_low_probability_instead_of_impossibility(service):
    result = service.lookup(LOW_CHANCE)
    assert "不可能" not in result.translation and not result.message
    assert "不确定" in result.translation
    assert any(word in result.translation for word in ("不大可能", "不太可能", "可能找不到", "可能不会", "很难"))

    expression = "not likely to find it"
    start = LOW_CHANCE.index(expression)
    fragment = service.translate_fragment_result(expression, "en", "zh", LOW_CHANCE, (start, start + len(expression)))
    assert "不可能" not in fragment.definition and "核对" not in fragment.display

    for variant in ("They are not likely to return.", "It is not likely that they will return."):
        result = service.lookup(variant)
        assert "不可能" not in result.translation and not result.message
        assert "很小" in result.translation or "可能不会" in result.translation

    nested = service.lookup("The device is not likely to be impossible to fix.")
    assert not nested.message and "不太可能" in nested.translation and "无法修复" in nested.translation

    source = nested.source_text
    expression = "not likely to be impossible to fix"
    start = source.index(expression)
    snippet = service.translate_fragment_result(expression, "en", "zh", source, (start, start + len(expression)))
    assert "不是无法修复" in snippet.definition
    assert "核对" not in snippet.display


def test_argos_keeps_completion_and_the_current_state(service):
    arrival = service.lookup("She is not likely to have arrived by now.")
    assert not arrival.message and "可能" in arrival.translation
    assert "没" in arrival.translation and "到" in arrival.translation and "不会" not in arrival.translation

    report = service.lookup("He was not likely to have completed the report before Monday.")
    assert not report.message and "星期一之前" in report.translation
    assert "没有完成" in report.translation and "不会" not in report.translation

    state = service.lookup("He is not likely to be at home.")
    assert not state.message and "不在家" in state.translation and "不会" not in state.translation


def test_selected_modal_fragments_use_adjacent_english_context(service):
    cases = (
        ("The teacher suspected that she was not likely to have completed the assignment.",
         "not likely to have completed the assignment", "she was ", ("没有完成", "尚未完成")),
        ("It was not likely that she did not receive the invitation.",
         "not likely that she did not receive the invitation", "It was ", ("机会很小", "可能性很小", "很小的机会")),
    )
    for source, expression, left_context, meanings in cases:
        start = source.index(expression)
        result = service.translate_fragment_result(expression, "en", "zh", source, (start, start + len(expression)))
        assert source[slice(*result.span)] == left_context + expression
        assert any(meaning in result.definition for meaning in meanings)
        assert "核对" not in result.display

    standalone = service.translate_fragment_result(cases[0][1], "en", "zh")
    assert not standalone.definition and "原句" in standalone.display and "此前" in standalone.display
    embedded = service.translate_fragment_result(cases[1][1], "en", "zh")
    assert "很小" in embedded.definition and ("没有接到" in embedded.definition or "没有收到" in embedded.definition)


def test_modal_fragment_with_detected_wrong_scope_is_not_a_definition():
    class FaultyTranslation:
        def translate(self, *_):
            return "她可能没有收到邀请"

    source = "It was not likely that she did not receive the invitation."
    start = source.index("not likely")
    end = source.index(".")
    fragment = LookupService(translator=FaultyTranslation()).translate_fragment_result(
        source[start:end], "en", "zh", source, (start, end),
    )
    assert not fragment.definition and "待核对" in fragment.display and "原句" in fragment.display


def test_argos_comparison_of_relative_importance(service):
    result = service.lookup("The effect paled in significance beside the main treatment effect.")
    assert "重大意义" not in result.translation
    assert any(text in result.translation for text in ("不那么重要", "不太重要", "没有那么重要", "逊色", "次要"))
