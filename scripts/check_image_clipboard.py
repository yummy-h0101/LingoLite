"""Round-trip a generated image through real Windows clipboard formats, then restore prior data."""
from pathlib import Path
import ctypes
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication, QWidget
from lingolite.windows import ClipboardAPI

app = QApplication([])
owner = QWidget()
api = ClipboardAPI(int(owner.winId()))
prior = api.snapshot()
prior_sequence = api.sequence()
owned_sequence = None
fixture = None
result = {"success": False}
try:
    if api.sequence() != prior_sequence:
        raise RuntimeError("Clipboard changed before test; leaving new data untouched")
    image = QImage(64, 64, QImage.Format.Format_ARGB32)
    image.fill(QColor("#36b5ac"))
    app.clipboard().setImage(image)
    app.processEvents()
    ctypes.WinDLL("ole32").OleFlushClipboard()
    owned_sequence = api.sequence()
    fixture = api.snapshot()
    mime_before = {fmt: hashlib.sha256(data).hexdigest() for fmt, data in fixture if fmt >= 0xC000 and isinstance(data, bytes)}
    if not api.restore(fixture, owned_sequence):
        raise RuntimeError("Clipboard changed during test")
    owned_sequence = api.sequence()
    mime_after = {}
    api._open()
    try:
        for fmt in mime_before:
            mime_after[fmt] = hashlib.sha256(api._read(fmt)).hexdigest()
    finally:
        api.user.CloseClipboard()
    restored = app.clipboard().image()
    pixels_ok = restored.size() == image.size() and restored.pixelColor(20, 20).name() == "#36b5ac"
    result = {"success": mime_before == mime_after and pixels_ok,
              "mime_payloads_verified": len(mime_before), "pixel_content_verified": pixels_ok,
              "note": "Native DIB headers may be synthesized by Windows; encoded MIME payloads compared byte-for-byte. No original user content saved."}
finally:
    if fixture is not None:
        api.release_snapshot(fixture)
    if owned_sequence is not None:
        result["prior_clipboard_restored"] = api.restore(prior, owned_sequence)
    api.release_snapshot(prior)
    (ROOT / "artifacts/v032-image-roundtrip.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
if not result["success"]:
    raise SystemExit(1)
