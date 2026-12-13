"""Standalone GUI entry point; no system Python, pip, or network bootstrap."""
from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import traceback

from lingolite.brand import NAME_EN, STORAGE_NAME

if sys.stdout is None:
    sys.stdout = io.StringIO()
if sys.stderr is None:
    sys.stderr = io.StringIO()

try:
    if len(sys.argv) == 3 and sys.argv[1] == "--portable-check":
        from lingolite.portable_check import run
        raise SystemExit(run(Path(sys.argv[2])))
    from lingolite.app import main
    raise SystemExit(main())
except Exception:
    root = Path(sys.executable).resolve().parent
    data = root / "UserData" if (root / "portable.flag").exists() else Path(os.environ.get("LOCALAPPDATA", str(root))) / STORAGE_NAME
    data.mkdir(parents=True, exist_ok=True)
    log = data / "startup-error.txt"
    log.write_text(traceback.format_exc(), encoding="utf-8")
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, f"{NAME_EN} 启动失败。错误记录：\n" + str(log), NAME_EN, 0x10)
    raise SystemExit(2)

