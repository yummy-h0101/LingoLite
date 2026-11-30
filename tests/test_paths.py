from pathlib import Path
import sys

from lingolite.paths import application_directory, portable_user_directory


def test_source_runs_keep_standard_user_directory():
    assert portable_user_directory() is None
    assert (application_directory() / "lingolite").is_dir()


def test_frozen_portable_paths_follow_executable(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "LingoLite.exe"))
    assert application_directory() == tmp_path
    assert portable_user_directory() is None
    (tmp_path / "portable.flag").write_text("portable")
    assert portable_user_directory() == tmp_path / "UserData"

