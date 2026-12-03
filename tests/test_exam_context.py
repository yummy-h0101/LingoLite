import pytest
from PySide6.QtGui import QTextDocument

from lingolite.contextual import clarify_relative_importance
from lingolite.dictionary import OfflineDictionary
from lingolite.models import LookupResult, ReadingGuide
from lingolite.navigation import DefinitionTrail
from lingolite.panel import Popup
from lingolite.sentences import LookupService
from lingolite.storage import UserStore


def explain(trail, source, word, **kwargs):
    start = source.index(word)
    return trail.resolve_in_context(word, source, (start, start + len(word)), "en", "en", **kwargs)


@pytest.mark.parametrize("source, word, expression, meaning", (
    ("The findings do not rule out a role for diet.", "rule", "rule out", "排除"),
    ("We cannot rule it out yet.", "rule", "rule it out", "排除"),
    ("We cannot rule anything out yet.", "rule", "rule anything out", "排除"),
    ("The report drew attention to the lack of evidence.", "drew", "drew attention to", "引起"),
    ("They reached an agreement on the understanding that it could be revised.",
     "understanding", "on the understanding that", "前提"),
))
def test_sentence_click_uses_the_complete_expression(source, word, expression, meaning):
    result = explain(DefinitionTrail(), source, word)
    start, end = result.context_span
    assert source[start:end] == expression
    assert meaning in result.context_chinese


def test_finance_in_sentence_uses_verb_without_rewriting_the_dictionary_lookup():
    trail = DefinitionTrail()
    reading = explain(trail, "She was able to finance her sister's studies.", "finance")
    assert reading.senses[reading.recommended_index].part_of_speech == "v"
    assert reading.context_chinese == "资助"
    assert trail.resolve("finance").senses[0].part_of_speech == "n"
    noun = explain(trail, "She transferred from statistics to finance.", "finance")
    assert noun.context_chinese == ""


def test_granular_part_of_speech_is_used_as_a_candidate_hint_only():
    source = "Experts record every change."
    result = explain(DefinitionTrail(), source, "record", part_of_speech="v")
    assert result.senses[0].part_of_speech == "v"
    assert any(sense.part_of_speech == "n" for sense in result.senses)
    assert result.recommended_index is None
    assert result.context_chinese == ""


def test_literal_draw_and_rule_are_not_expanded_to_an_unrelated_expression():
    trail = DefinitionTrail()
    draw = explain(trail, "They draw a diagram in class.", "draw")
    rule = explain(trail, "They adopted the rule out of concern for safety.", "rule")
    assert draw.key == "draw" and draw.context_span is None
    assert rule.key == "rule" and rule.context_span is None
    noun = explain(trail, "The rule out here is clear.", "rule")
    assert noun.key == "rule" and noun.context_span is None
    verb = explain(trail, "This rules out an alternative.", "rules", part_of_speech="v")
    assert verb.key == "rule out"
    principle = explain(trail, "We built on the understanding that stress affects sleep.", "understanding")
    assert principle.key == "understanding" and principle.context_span is None


def test_learner_rule_has_a_neutral_first_sense_in_every_dictionary_view():
    result = OfflineDictionary().lookup("rule")
    first = result.entries[0].senses[0]
    assert first.part_of_speech == "n" and "allowed" in first.definition
    assert "LingoLite 校订" in first.source
    assert all("master baiting" not in text.casefold()
               for entries in (result.entries, *(book.entries for book in result.alternate_sources))
               for entry in entries for sense in entry.senses for text in (sense.definition, *sense.examples))


def test_contextual_fragment_keep_its_complete_meaning_without_the_model():
    class UnavailableModel:
        def translate(self, *_):
            pytest.fail("A curated expression should not need the translation model")

    service = LookupService(translator=UnavailableModel())
    assert "排除" in service.translate_fragment("rule out", "en", "zh")
    assert "注意" in service.translate_fragment("draw attention to", "en", "zh")


@pytest.mark.parametrize("source,word,expression,meaning", (
    ("Other inventions pale in significance when compared to language.",
     "pale", "pale in significance", "不那么重要"),
    ("The authors could not account for the sudden drop in participation.",
     "account", "account for", "解释"),
    ("This accounts for the unexpected increase in attendance.",
     "accounts", "accounts for", "解释"),
    ("Women account for approximately 54% of applicants.",
     "account", "account for", "占"),
    ("Differences in sleep account for 20% of the variance in memory scores.",
     "account", "account for", "解释"),
))
def test_academic_phrases_use_the_same_meaning_for_click_and_drag(source, word, expression, meaning):
    entry = explain(DefinitionTrail(), source, word)
    start, end = entry.context_span
    assert source[start:end] == expression
    assert meaning in entry.context_chinese and entry.recommended_index is not None
    drag = LookupService().translate_fragment_result(expression, "en", "zh", source, (start, end))
    assert drag.span == (start, end) and meaning in drag.definition


def test_academic_phrase_does_not_override_literal_usage():
    trail = DefinitionTrail()
    face = explain(trail, "Her pale face suggested she was ill.", "pale")
    assert face.key == "pale" and face.context_span is None
    account = explain(trail, "I created an account for my colleague.", "account", part_of_speech="n")
    assert account.key == "account" and account.context_span is None
    source = "There is no account for my colleague yet."
    start = source.index("account")
    selected = "account for"
    fragment = LookupService().translate_fragment_result(selected, "en", "zh", source, (start, start + len(selected)))
    assert "账户" in fragment.definition and "可能义项" not in fragment.definition


def test_importance_comparison_rewrites_comparative_beside_only():
    source = "The immediate savings paled in significance beside the long-term costs."
    assert clarify_relative_importance(source) == (
        "The immediate savings seemed less important compared with the long-term costs."
    )
    literal = "Her pale face was visible beside the entrance."
    assert clarify_relative_importance(literal) == literal


def test_lexical_evidence_overrides_an_incorrect_academic_noun_tag():
    source = "Differences in sleep account for 20% of the variance in memory scores."
    entry = explain(DefinitionTrail(), source, "account", part_of_speech="n")
    assert "可解释" in entry.context_chinese and entry.recommended_index is not None


def test_percentage_alone_does_not_justify_proportion_after_inability():
    source = "The auditors could not account for 30% of the missing files."
    entry = explain(DefinitionTrail(), source, "account", part_of_speech="v")
    assert entry.key == "account for" and entry.recommended_index is None
    assert "可能义项" in entry.context_chinese


def test_account_for_senses_can_be_saved_independently(tmp_path):
    trail = DefinitionTrail()
    explanation = explain(trail, "The authors could not account for the sudden drop.", "account")
    proportion = explain(trail, "Women account for 54% of applicants.", "account")
    store = UserStore(tmp_path / "account-meanings.sqlite3")
    try:
        for entry in (explanation, proportion):
            store.save_sense(entry.key, entry.senses[entry.recommended_index])
        assert len(store.vocabulary()) == 2
    finally:
        store.close()


def test_uncertain_academic_phrase_displays_candidates_in_both_languages(app, tmp_path):
    store = UserStore(tmp_path / "phrase.sqlite3")
    popup = Popup(store)
    source = "The policy accounts for regional differences."
    try:
        popup.set_result(LookupResult(source, kind="sentence", view="structure", reading_guide=ReadingGuide()))
        popup.explain_expression(f"word:accounts#{source.index('accounts')}")
        popup.chinese.setChecked(True)
        entry = popup.trail.current.active_entry
        assert entry.key == "account for" and entry.recommended_index is None
        shown = QTextDocument()
        shown.setHtml(popup.gloss_definition.text())
        assert "Possible meanings" in shown.toPlainText()
        assert "解释" in popup.gloss_hint.text() and "占" in popup.gloss_hint.text()
        start = source.index("accounts for")
        result = LookupService().translate_fragment_result(
            "accounts for", "en", "zh", source, (start, start + len("accounts for")))
        assert "可能义项" in result.display and "解释" in result.display and "占" in result.display
    finally:
        popup.dismiss()
        store.close()
