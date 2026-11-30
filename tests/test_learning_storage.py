import json

from lingolite.dictionary import OfflineDictionary
from lingolite.learning import AdaptiveLearningEngine, ResultComposer
from lingolite.models import LearnerProfile, LookupResult
from lingolite.storage import UserStore


def test_default_is_english_first_without_native_hint():
    profile = LearnerProfile()
    result = OfflineDictionary().lookup("curious")
    presentation = ResultComposer().compose(result, profile, sense_index=1)
    assert presentation.primary is result.entries[0].senses[1]
    assert not presentation.show_native
    profile.explanation_level = 1
    assert ResultComposer().compose(result, profile).show_native


def test_no_result_composes_without_crashing():
    assert ResultComposer().compose(LookupResult("unknown"), LearnerProfile()) is None


def test_manual_override_and_explicit_feedback():
    engine = AdaptiveLearningEngine()
    profile = LearnerProfile(explanation_level=3)
    assert engine.level(profile, "difficult")[0] == 3  # manual wins
    profile.automatic = True
    assert engine.level(profile, "difficult")[0] == 0
    assert engine.level(profile, "learning")[0] == 1
    assert engine.level(profile, "known")[0] == 3


def test_save_deduplicate_restart_and_export(tmp_path):
    path = tmp_path / "user.sqlite3"
    result = OfflineDictionary().lookup("curious")
    entry, sense = result.entries[0], result.entries[0].senses[0]
    store = UserStore(path)
    store.save_word(entry, sense)
    store.save_word(entry, sense)
    store.set("hotkey", "Ctrl+Shift+E")
    store.set_profile(LearnerProfile(explanation_level=1))
    store.close()
    store = UserStore(path)
    assert len(store.vocabulary()) == 1
    assert store.get("hotkey") == "Ctrl+Shift+E"
    assert store.profile().explanation_level == 1
    output = tmp_path / "export.json"
    store.export(output)
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["vocabulary"][0]["definition"] == sense.definition
    assert "source_text" not in output.read_text(encoding="utf-8")
    store.remove_word(entry.headword, sense.id)
    assert not store.vocabulary()
    store.close()


def test_counts_do_not_imply_mastery_and_delete_all(tmp_path):
    store = UserStore(tmp_path / "user.sqlite3")
    for _ in range(50):
        store.record_lookup("hello")
    assert store.feedback("hello") is None
    assert AdaptiveLearningEngine().level(LearnerProfile(automatic=True), store.feedback("hello"))[0] == 2
    store.set_feedback("hello", "difficult")
    assert store.feedback("hello") == "difficult"
    entry = OfflineDictionary().lookup("hello").entries[0]
    store.save_word(entry, entry.senses[0])
    store.delete_learning_data()
    assert not store.vocabulary()
    assert store.feedback("hello") is None
    store.close()

