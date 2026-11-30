"""Local, opt-in evaluation capture. Never opens a user store, GUI or remote provider."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import socket
import sqlite3
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SUITE = ROOT / "docs/evaluation/lexical-pilot-v1.json"
CONTRACT = "LL-LQ-1:dictionary-first-sense+all-candidates;direct-local-translation;no-context-routing"
DIMENSIONS = ("faithfulness", "naturalness", "completeness", "logic", "difficulty", "teaching")
SERIOUS = {"negation_reversal", "number_change", "unit_change", "condition_reversal", "unsupported_fact"}
FIELDS = ("sample_id", "lane", "assessment_status", *DIMENSIONS, "context_sense_present",
          "primary_context_fit", "serious_errors", "reviewer", "note")


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    def encode(item):
        if isinstance(item, (set, frozenset)):
            return sorted(item)
        raise TypeError(f"Unsupported snapshot value: {type(item).__name__}")
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=encode) + "\n", encoding="utf-8")


def load_suite(path=SUITE):
    suite = read_json(path)
    ids = [case["id"] for case in suite["cases"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate sample ID")
    for case in suite["cases"]:
        if case["task"] not in {"dictionary", "sentence"} or not case["input"].strip():
            raise ValueError("Invalid evaluation task or input")
        if not case["must_preserve"] or not case["reference"] or not case["difficulty"]:
            raise ValueError("Missing evaluation criteria")
        if suite["defaults"]["source_id"] not in suite["source_registry"]:
            raise ValueError("Unregistered source")
    return suite


@contextmanager
def no_network():
    def blocked(*args, **kwargs):
        raise RuntimeError("Evaluation forbids Python network access")
    with patch.object(socket.socket, "connect", blocked), patch.object(socket.socket, "connect_ex", blocked), \
            patch.object(socket, "create_connection", blocked), patch.object(socket, "getaddrinfo", blocked):
        yield


def query(data_dir, filename, sql, parameters):
    path = data_dir / filename
    if not path.is_file():
        return []
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute(sql, parameters)]


def sense_trace(data_dir, entry, sense):
    """Resolve actual text against the local row, rather than trusting a provider label."""
    ident = sense["id"]
    trace = {"sense_id": ident, "reported_source": sense["source"], "resolved": False}
    if ident.startswith("simple:"):
        name, table, key = "simple_english.sqlite3", "entries", ident.split(":", 1)[1]
    elif ident.startswith("wikdict:"):
        name, table, key = "multilingual.sqlite3", "senses", ident.split(":", 1)[1]
    elif ident.startswith("bilingual:"):
        from lingolite.dictionary import normalize
        key = normalize(entry["headword"])
        for name, sql in (("bilingual.sqlite3", "SELECT * FROM entries WHERE term=?"),
                          ("chinese_hints.sqlite3", "SELECT * FROM hints WHERE term=?")):
            for row in query(data_dir, name, sql, (key,)):
                lines = row.get("translation", "").replace("\\n", "\n").splitlines()
                if sense["definition"] in [line.strip() for line in lines] or sense["definition"] == row.get("simplified"):
                    return {**trace, "resolved": True, "database": name, "term": key, "row": row,
                            "examples_origin": "dictionary row; no generated examples"}
        return trace
    else:
        name, table, key = "wordnet.sqlite3", "senses", ident
    rows = query(data_dir, name, f"SELECT * FROM {table} WHERE id=?", (key,))
    if (rows and rows[0]["definition"] == sense["definition"]
            and ("examples" not in rows[0] or json.loads(rows[0]["examples"]) == list(sense.get("examples", ())))):
        return {**trace, "resolved": True, "database": name, "table": table, "row_id": key,
                "source_url": rows[0].get("source_url", ""),
                "examples_origin": "dictionary row; no generated examples"}
    return trace


def capture_rows(suite, dictionary, translator=None):
    rows = []
    for case in suite["cases"]:
        lanes = ("dictionary_en", "dictionary_zh") if case["task"] == "dictionary" else ("translation_zh", "explanation_en")
        for lane in lanes:
            row = {"sample_id": case["id"], "lane": lane, "input": case["input"], "status": "not_executed"}
            if lane == "explanation_en":
                row["reason"] = "No generated-explanation provider invoked; original-text reading is a different capability"
            elif lane == "translation_zh" and translator is None:
                row["reason"] = "Local translation not requested; no model is loaded by default"
            else:
                try:
                    if lane.startswith("dictionary"):
                        result = dictionary.lookup_languages(case["input"], "en", "zh" if lane.endswith("zh") else "en")
                        row["result"] = asdict(result)
                        row["status"] = "returned" if result.entries else "missing"
                        # English-entry Chinese hints are deliberately not rated as aligned sense translations.
                        for entry in row["result"]["entries"]:
                            entry["chinese_hints"] = ()
                            entry["sense_traces"] = [sense_trace(dictionary.data_dir, entry, s) for s in entry["senses"]]
                    else:
                        row["translation"] = translator.translate(case["input"], "zh", "en")
                        row["origin"] = "Generated by existing Argos en-zh 1.9 / CTranslate2 CPU int8; not dictionary text"
                        row["status"] = "returned"
                except Exception as error:
                    row.update(status="error", error_type=type(error).__name__)
            rows.append(row)
    return rows


def capture(output, include_translation=False):
    from lingolite import __version__
    from lingolite.dictionary import DATA_DIR
    from lingolite.local_dictionary import LocalDictionary
    suite = load_suite()
    # Fail before inference if a capture with this name already exists. No baseline overwrites.
    output.mkdir(parents=True, exist_ok=False)
    sources = [ROOT / "pyproject.toml", *sorted((ROOT / "lingolite").glob("*.py")), Path(__file__)]
    data = sorted(DATA_DIR.glob("*.sqlite3")) + sorted(DATA_DIR.glob("*.json"))
    model_files = sorted(p for p in (ROOT / "models/en-zh").rglob("*") if p.is_file()) if include_translation else []
    files = {p.relative_to(ROOT).as_posix(): sha256(p) for p in sources + data + model_files}
    run = {"suite_id": suite["suite_id"], "suite_sha256": sha256(SUITE), "contract": CONTRACT,
           "application_version": __version__, "created_utc": datetime.now(timezone.utc).isoformat(),
           "python": sys.version, "platform": platform.platform(), "file_sha256": files,
           "configuration": {"learner_first": True, "imports": [], "context_passed_to_dictionary": False,
                             "translation": include_translation, "cloud": False},
           "boundary": "Engine outputs only, no GUI or native network audit; no user paths/configuration read"}
    translator = None
    with no_network(), tempfile.TemporaryDirectory(prefix="ll-eval-") as temporary:
        if include_translation:
            from lingolite.sentences import OfflineSentenceTranslator
            translator = OfflineSentenceTranslator((ROOT / "models",))
            run["runtime_versions"] = {name: version(name) for name in ("ctranslate2", "sentencepiece")}
        dictionary = LocalDictionary(Path(temporary), config=(), data_dir=DATA_DIR, learner_first=True)
        try:
            run["outputs"] = capture_rows(suite, dictionary, translator)
        finally:
            if translator:
                translator.release_if_idle(now=float("inf"), idle_seconds=0)
    if any(sha256(ROOT / p) != digest for p, digest in files.items()) or sha256(SUITE) != run["suite_sha256"]:
        raise RuntimeError("Inputs changed during capture; do not use this run")
    (output / "suite.json").write_bytes(SUITE.read_bytes())
    write_json(output / "run.json", run)
    with (output / "reviews.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for row in run["outputs"]:
            writer.writerow({"sample_id": row["sample_id"], "lane": row["lane"], "assessment_status": "not_reviewed"})
    write_json(output / "review-binding.json", {"run_sha256": sha256(output / "run.json"), "review_file": "reviews.csv"})
    return {"output": str(output), "execution_counts": dict(Counter(r["status"] for r in run["outputs"]))}


def summarize(directory):
    run = read_json(directory / "run.json")
    binding = read_json(directory / "review-binding.json")
    if binding["run_sha256"] != sha256(directory / "run.json"):
        raise ValueError("Reviews are bound to a different capture")
    suite_path = directory / "suite.json"
    expected_missing = {c["id"] for c in read_json(suite_path)["cases"] if c.get("expect_missing")} if suite_path.is_file() else set()
    with (directory / "reviews.csv").open(encoding="utf-8-sig", newline="") as stream:
        reviews = list(csv.DictReader(stream))
    outputs = {(r["sample_id"], r["lane"]): r for r in run["outputs"]}
    keys = [(r["sample_id"], r["lane"]) for r in reviews]
    if len(keys) != len(set(keys)) or set(keys) != set(outputs):
        raise ValueError("Reviews must retain every output, including failures and non-executed rows")
    lanes = defaultdict(lambda: {"execution": Counter(), "assessment": Counter(), "scores": defaultdict(list),
                                 "serious_errors": Counter(), "serious_error_outputs": 0,
                                 "context_sense_present": Counter(), "primary_context_fit": Counter()})
    failures = []
    for review in reviews:
        key = review["sample_id"], review["lane"]
        out, lane = outputs[key], lanes[review["lane"]]
        status = review["assessment_status"]
        if status not in {"reviewed", "boundary_checked", "not_reviewed"}:
            raise ValueError("Unknown assessment status")
        lane["execution"][out["status"]] += 1
        lane["assessment"][status] += 1
        errors = set(filter(None, review["serious_errors"].split("|")))
        if not errors <= SERIOUS or (errors and status != "reviewed"):
            raise ValueError("Invalid serious error assessment")
        if status != "reviewed" and any(review[d] for d in DIMENSIONS):
            raise ValueError("Unreviewed or boundary outputs cannot receive quality scores")
        if out["status"] == "error" or (out["status"] == "missing" and key[0] not in expected_missing):
            failures.append({"sample_id": key[0], "lane": key[1], "kind": out["status"], "note": review["note"]})
        if status == "reviewed":
            if out["status"] != "returned" or not review["reviewer"] or not review["note"]:
                raise ValueError("Only returned, attributed reviews may receive quality scores")
            for dimension in DIMENSIONS:
                score = int(review[dimension])
                if not 1 <= score <= 5:
                    raise ValueError("Score out of range")
                lane["scores"][dimension].append(score)
            for field in ("context_sense_present", "primary_context_fit"):
                judgement = review[field] or "not_applicable"
                if judgement not in {"yes", "no", "uncertain", "not_applicable"}:
                    raise ValueError("Invalid contextual relevance judgement")
                lane[field][judgement] += 1
            if errors or any(int(review[d]) <= 2 for d in DIMENSIONS) or review["context_sense_present"] == "no":
                failures.append({"sample_id": key[0], "lane": key[1], "note": review["note"], "serious_errors": sorted(errors)})
        lane["serious_errors"].update(errors)
        lane["serious_error_outputs"] += bool(errors)
    result = {}
    for name, lane in lanes.items():
        scores = lane.pop("scores")
        lane["mean_scores"] = {d: {"mean": round(sum(v) / len(v), 3), "n": len(v)} for d, v in scores.items()}
        lane["serious_error_reviewed_denominator"] = lane["assessment"]["reviewed"]
        if not lane["assessment"]["reviewed"]:
            lane["serious_error_outputs"] = None  # Unexecuted/unreviewed is not zero errors.
        result[name] = lane
    return {"suite_sha256": run["suite_sha256"], "run_sha256": sha256(directory / "run.json"),
            "review_sha256": sha256(directory / "reviews.csv"), "lanes": result, "failure_samples": failures,
            "limitation": "Single assistant reviewer; no combined quality score; means are descriptive only"}


def compare(left, right):
    a, b = read_json(left / "run.json"), read_json(right / "run.json")
    if (a["suite_sha256"], a["contract"]) != (b["suite_sha256"], b["contract"]):
        raise ValueError("Comparison requires identical frozen inputs and evaluation contract")
    ka = {(r["sample_id"], r["lane"]): r for r in a["outputs"]}
    kb = {(r["sample_id"], r["lane"]): r for r in b["outputs"]}
    if set(ka) != set(kb):
        raise ValueError("Comparison must retain the same sample/lane pairs")
    return {"left": summarize(left), "right": summarize(right),
            "changed_outputs": [list(k) for k in ka if ka[k] != kb[k]],
            "configuration_changed": a["configuration"] != b["configuration"],
            "note": "Paired descriptive comparison only; changes in configuration/data must be disclosed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    cap = commands.add_parser("capture")
    cap.add_argument("--output", type=Path, required=True)
    cap.add_argument("--include-local-translation", action="store_true")
    summary = commands.add_parser("summarize")
    summary.add_argument("directory", type=Path)
    pair = commands.add_parser("compare")
    pair.add_argument("left", type=Path)
    pair.add_argument("right", type=Path)
    args = parser.parse_args()
    if args.command == "capture":
        result = capture(args.output, args.include_local_translation)
    elif args.command == "summarize":
        result = summarize(args.directory)
    else:
        result = compare(args.left, args.right)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
