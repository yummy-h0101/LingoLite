"""Resource paths shared by source runs and the standalone Windows bundle."""
from pathlib import Path
import sys


def application_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def portable_user_directory() -> Path | None:
    directory = application_directory()
    if getattr(sys, "frozen", False) and (directory / "portable.flag").is_file():
        return directory / "UserData"
    return None

