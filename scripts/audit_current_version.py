"""Reproduce audit observations using synthetic data only; never touches user settings.

Run from the project root with .venv/Scripts/python.exe scripts/audit_current_version.py.
This is an audit probe, not a passing regression suite or a production feature fix.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main():
    from PySide6.QtCore import QRunnable, QThreadPool
    from PySide6.QtWidgets import QApplication
    from lingolite.autostart import startup_command
    from lingolite.dictionary import OfflineDictionary
    from lingolite.dialogs import SettingsDialog
    from lingolite.models import LearnerProfile
    from lingolite.panel import Popup
    from lingolite.storage import UserStore

    app = QApplication.instance() or QApplication([])
    (ROOT / ".tmp").mkdir(exist_ok=True)
    observations = {}
    with tempfile.TemporaryDirectory(prefix="au15-", dir=ROOT / ".tmp") as folder:
        base = Path(folder)
        path = base / "schema.sqlite3"
        connection = sqlite3.connect(path)
        connection.execute("PRAGMA user_version=99")
        connection.close()
        store = UserStore(path)
        observations["future_schema_version_after_open"] = store.db.execute("PRAGMA user_version").fetchone()[0]
        store.close()

        store = UserStore(base / "ui.sqlite3")
        profile = LearnerProfile(explanation_level=0)
        store.set_profile(profile)
        dialog = SettingsDialog(store, lambda _: None)
        observations["visible_explanation_choices"] = [dialog.mode.itemText(i) for i in range(dialog.mode.count())]
        observations["feedback_buttons_in_settings"] = any(
            text in " ".join(child.text() for child in dialog.findChildren(__import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton))
            for text in ("Known", "Learning", "Difficult")
        )
        popup = Popup(store, OfflineDictionary())
        result = OfflineDictionary().lookup("curious")
        definitions = {}
        for level in (0, 3):
            store.set_profile(LearnerProfile(explanation_level=level))
            popup.set_result(result)
            definitions[str(level)] = popup.definition.text()
        observations["l0_l3_same_primary_definition"] = definitions["0"] == definitions["3"]
        popup.deleteLater()
        dialog.deleteLater()
        app.processEvents()
        store.close()

        long_base = base / ("long-segment-" * 10)
        try:
            startup_command(long_base, frozen=False, executable=long_base / "python.exe", root=long_base)
            observations["long_startup_path_rejected"] = False
        except ValueError:
            observations["long_startup_path_rejected"] = True

    pool = QThreadPool()
    pool.setMaxThreadCount(1)
    active, release, next_started = threading.Event(), threading.Event(), threading.Event()

    class Slow(QRunnable):
        def run(self):
            active.set()
            release.wait(3)

    class Fast(QRunnable):
        def run(self):
            next_started.set()

    pool.start(Slow())
    if not active.wait(2):
        raise RuntimeError("Audit worker did not start")
    try:
        pool.clear()
        pool.start(Fast())
        observations["new_job_blocked_by_running_job_after_clear"] = not next_started.wait(0.15)
    finally:
        release.set()
        if not pool.waitForDone(5000):
            raise RuntimeError("Audit workers did not finish")
    observations["new_job_runs_after_old_job_finishes"] = next_started.is_set()
    report = {"date": "2026-11-15", "version": "0.3.7", "kind": "synthetic_audit_observations",
              "note": "Observed gaps; true values are not proof of release acceptance. No external applications or network used.",
              "observations": observations}
    output = ROOT / "artifacts" / "audit-20261115-probes.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
