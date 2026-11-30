"""Prepare disposable reading fixtures and measure native cross-process UIA lookups."""
from __future__ import annotations

import argparse
from html import escape
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = (
    "The fan draws 300 mA during normal operation.",
    "Do not enable the output unless the supply exceeds 3.3 V.",
    "A developer fixed a bug in the code.",
    "The output remains disabled while ENABLE_PIN is low.",
)


def prepare(directory):
    from PySide6.QtGui import QGuiApplication, QPdfWriter, QTextDocument

    app = QGuiApplication.instance() or QGuiApplication([])
    title = "LingoLite public reading fixture"
    sample = "".join(f"<p>{escape(line)}</p>" for line in SAMPLES)
    filler = "".join(f'<p id="line-{number}">Reading position {number}: reference text.</p>'
                     for number in range(1, 43))
    content = f"<h1>{title}</h1><p>Start here. Select text on this page only.</p>{sample}{filler}{sample}"
    style = "body{font:19px system-ui;line-height:1.7;max-width:55em;margin:2em auto}p{margin:1.1em 0}"
    page = directory / "reading-fixture.html"
    page.write_text(f'<!doctype html><meta charset="utf-8"><title>{title}</title><style>{style}</style>{content}',
                    encoding="utf-8")
    ref = directory / "reading-fixture.pdf"
    printer = QPdfWriter(str(ref))
    printer.setTitle(title)
    document = QTextDocument()
    document.setHtml(content)
    document.print_(printer)
    print(page)
    print(ref)
    return app


def read_report(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, PermissionError, json.JSONDecodeError):
        # The application may still be replacing this snapshot at the polling instant.
        return {}


def native_check(directory):
    if sys.platform != "win32":
        raise SystemExit("Native check requires a Windows desktop session.")
    diagnostics = directory / "diagnostics.json"
    snapshots = {}
    flags = subprocess.CREATE_NO_WINDOW
    app_command = [sys.executable, "-m", "lingolite", "--autostart", "--exit-after-ms", "35000",
                   "--data-dir", str(directory / "user"), "--diagnostics", str(diagnostics)]
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)
    with (directory / "app.log").open("wb") as log:
        with subprocess.Popen(app_command, cwd=ROOT, creationflags=flags, env=env,
                              stdout=log, stderr=subprocess.STDOUT) as app:
            fixture = None
            try:
                deadline = time.monotonic() + 10
                while app.poll() is None and not read_report(diagnostics) and time.monotonic() < deadline:
                    time.sleep(.1)
                with (directory / "fixture.log").open("wb") as fixture_log:
                    fixture = subprocess.Popen([sys.executable, str(ROOT / "scripts/selection_fixture.py"),
                                                "--reading-self-test"], cwd=ROOT, creationflags=flags,
                                               env=env, stdout=fixture_log, stderr=subprocess.STDOUT)
                    deadline = time.monotonic() + 28
                    while app.poll() is None and time.monotonic() < deadline:
                        row = read_report(diagnostics)
                        count = row.get("automatic_rendered", row.get("word_results", 0) + row.get("sentence_results", 0))
                        if count and count not in snapshots:
                            snapshots[count] = {
                                "ordinal": count, "words": row["word_results"], "sentences": row["sentence_results"],
                                "render_ms": row.get("last_auto_render_ms", row.get("last_render_ms")),
                                "preview_ms": row.get("last_auto_preview_ms"),
                                "grammar_in_process": "en_core_web_sm" in row["heavy_modules_loaded"],
                            }
                        if fixture.poll() is not None:
                            break
                        time.sleep(.1)
            finally:
                for process in (fixture, app):
                    if process is not None and process.poll() is None:
                        process.terminate()
                        process.wait(timeout=5)
    final = read_report(diagnostics)
    rows = [snapshots[count] for count in sorted(snapshots)]
    report = {
        "observed": rows,
        "capture_attempts": final.get("capture_attempts"),
        "automatic_results": final.get("automatic_results"),
        "clipboard_results": final.get("clipboard_results"),
        "mouse_hook_installed": final.get("mouse_hook"),
        "accessibility_hook_installed": final.get("selection_hook"),
        "passed": (len(rows) == 3 and rows[-1]["words"] == 1 and rows[-1]["sentences"] == 2
                   and final.get("clipboard_results") == 0),
        "scope": "Separate Windows Qt editor; programmatic selection with real accessibility notification. "
                 "Timings omit external gesture time. Browser/PDF mouse, negative gestures, and reading position require manual validation.",
    }
    (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return report["passed"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "native"))
    args = parser.parse_args()
    scratch = ROOT / ".tmp"
    scratch.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="reading-flow-", dir=scratch))
    print(directory, flush=True)
    if args.mode == "prepare":
        prepare(directory)
        return 0
    return 0 if native_check(directory) else 1


if __name__ == "__main__":
    raise SystemExit(main())
