"""Standalone GUI entry point; no system Python, pip, or network bootstrap."""
from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import traceback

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
    data = root / "UserData" if (root / "portable.flag").exists() else Path(os.environ.get("LOCALAPPDATA", str(root))) / "LingoLite"
    data.mkdir(parents=True, exist_ok=True)
    log = data / "startup-error.txt"
    log.write_text(traceback.format_exc(), encoding="utf-8")
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, "LingoLite 启动失败。错误记录：\n" + str(log), "LingoLite", 0x10)
    raise SystemExit(2)

