"""Evaluation integrity tests: synthetic data, no GUI, user database or inference."""
import csv
from dataclasses import asdict
import json
import socket
import sqlite3

import pytest

from lingolite.models import LookupResult
from scripts.evaluate_lexicon import (
    CONTRACT, DIMENSIONS, FIELDS, capture_rows, compare, load_suite, no_network,
    sense_trace, sha256, summarize, write_json,
)


def test_typed_result_is_serializable_with_deterministic_capabilities(tmp_path):
    path = tmp_path / "result.json"
    write_json(path, asdict(LookupResult("synthetic")))
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["available_capabilities"] == sorted(LookupResult("synthetic").available_capabilities)


def test_pilot_retains_stratification_and_original_source_metadata():
    from collections import Counter
    suite = load_suite()
    counts = Counter(c["stratum"] for c in suite["cases"])
    assert counts == dict.fromkeys(("function", "inflection", "phrase", "polysemy", "negation",
                                   "condition", "number", "unit", "idiom"), 4) | {"missing_control": 2}
    source = suite["source_registry"][suite["defaults"]["source_id"]]
    assert source["authorization_status"] and source["license_file"] and "AI-generated" in source["origin"]
    assert all(c["must_preserve"] and c["difficulty"] for c in suite["cases"])


def test_dictionary_receives_selected_input_only_and_does_not_run_translation_by_default(tmp_path):
    class Dictionary:
        data_dir = tmp_path
        calls = []

        def lookup_languages(self, text, source, target):
            self.calls.append((text, source, target))
            return LookupResult(text, message="Synthetic missing entry")

    dictionary = Dictionary()
    cases = {"cases": [{"id": "A", "task": "dictionary", "input": "bank", "context": "original context"},
                       {"id": "B", "task": "sentence", "input": "Do not stop."}]}
    outputs = capture_rows(cases, dictionary)
    assert dictionary.calls == [("bank", "en", "en"), ("bank", "en", "zh")]
    assert [r["status"] for r in outputs] == ["missing", "missing", "not_executed", "not_executed"]
    assert all("translation" not in r for r in outputs)


def test_actual_row_provenance_is_verified_without_modifying_data(tmp_path):
    path = tmp_path / "simple_english.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE entries(id INTEGER, definition TEXT, source_url TEXT)")
        db.execute("INSERT INTO entries VALUES(1, 'Synthetic original definition', 'https://example.invalid/entry')")
    before = sha256(path)
    sense = {"id": "simple:1", "definition": "Synthetic original definition", "source": "fixture"}
    assert sense_trace(tmp_path, {"headword": "fixture"}, sense)["resolved"] is True
    assert sense_trace(tmp_path, {"headword": "fixture"}, {**sense, "definition": "Fabricated"})["resolved"] is False
    assert sha256(path) == before


def make_run(tmp_path, outputs, reviews, suite_sha="fixed"):
    tmp_path.mkdir(exist_ok=True)
    write_json(tmp_path / "run.json", {"suite_sha256": suite_sha, "contract": CONTRACT,
                                      "configuration": {}, "outputs": outputs})
    write_json(tmp_path / "review-binding.json", {"run_sha256": sha256(tmp_path / "run.json")})
    with (tmp_path / "reviews.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(reviews)
    return tmp_path


def test_severe_errors_are_separate_and_unreviewed_is_not_zero(tmp_path):
    outputs = [{"sample_id": "A", "lane": "translation_zh", "status": "returned"},
               {"sample_id": "B", "lane": "explanation_en", "status": "not_executed"}]
    reviews = [{"sample_id": "A", "lane": "translation_zh", "assessment_status": "reviewed",
                **dict.fromkeys(DIMENSIONS, 1), "serious_errors": "number_change|negation_reversal",
                "reviewer": "synthetic-reviewer", "note": "Synthetic deliberately wrong output"},
               {"sample_id": "B", "lane": "explanation_en", "assessment_status": "not_reviewed"}]
    summary = summarize(make_run(tmp_path, outputs, reviews))
    translation = summary["lanes"]["translation_zh"]
    assert translation["serious_errors"] == {"number_change": 1, "negation_reversal": 1}
    assert translation["serious_error_outputs"] == translation["serious_error_reviewed_denominator"] == 1
    assert summary["lanes"]["explanation_en"]["serious_error_outputs"] is None
    assert summary["lanes"]["explanation_en"]["mean_scores"] == {}
    assert summary["failure_samples"][0]["sample_id"] == "A"


def test_dropping_failed_outputs_and_stale_review_bindings_are_rejected(tmp_path):
    directory = make_run(tmp_path, [{"sample_id": "X", "lane": "dictionary_en", "status": "error"}], [])
    with pytest.raises(ValueError, match="retain every output"):
        summarize(directory)
    write_json(directory / "run.json", {"outputs": []})
    with pytest.raises(ValueError, match="different capture"):
        summarize(directory)


def test_real_missing_entries_remain_failures_but_expected_missing_controls_do_not(tmp_path):
    outputs = [{"sample_id": ident, "lane": "dictionary_en", "status": "missing"} for ident in ("REAL", "CONTROL")]
    reviews = [{"sample_id": ident, "lane": "dictionary_en", "assessment_status": "boundary_checked",
                "note": "Synthetic boundary check"} for ident in ("REAL", "CONTROL")]
    directory = make_run(tmp_path, outputs, reviews)
    write_json(directory / "suite.json", {"cases": [{"id": "REAL"}, {"id": "CONTROL", "expect_missing": True}]})
    assert [f["sample_id"] for f in summarize(directory)["failure_samples"]] == ["REAL"]


def test_comparison_requires_same_frozen_suite_and_complete_pairs(tmp_path):
    left = make_run(tmp_path / "a", [], [])
    right = make_run(tmp_path / "b", [], [], suite_sha="edited-to-remove-a-failure")
    with pytest.raises(ValueError, match="identical frozen inputs"):
        compare(left, right)
    right = make_run(tmp_path / "b", [{"sample_id": "X", "lane": "dictionary_en"}], [])
    with pytest.raises(ValueError, match="same sample/lane"):
        compare(left, right)


def test_capture_guard_blocks_python_network_even_without_pytest_fixture():
    with no_network(), pytest.raises(RuntimeError, match="forbids Python network"):
        socket.create_connection(("example.invalid", 443))
