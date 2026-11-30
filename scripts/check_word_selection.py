"""Bounded integration check using only a new disposable public-sample document."""
import ctypes
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import comtypes.client
from lingolite.windows import _word_selected_text, _user32

output = ROOT / "artifacts/document-fixtures"
output.mkdir(parents=True, exist_ok=True)
sample = "Although it was raining, she went for a walk.\rThe fan draws 300 mA during normal operation."
word = document = None
try:
    # CreateObject starts an isolated Office automation instance. Never modify
    # documents discovered through GetActiveObject or an existing user's window.
    word = comtypes.client.CreateObject("Word.Application", dynamic=True)
    word.Visible = False
    document = word.Documents.Add()
    document.Content.Text = sample
    document.SaveAs2(str(output / "selection-sample.docx"), 12)
    document.ExportAsFixedFormat(str(output / "selection-sample.pdf"), 17)
    user = _user32()
    from ctypes import wintypes as w
    user.GetAncestor.argtypes = [w.HWND, w.UINT]
    user.GetAncestor.restype = w.HWND
    root = lambda hwnd: user.GetAncestor(hwnd, 2)
    hwnd = int(word.ActiveWindow.Hwnd)
    checks = {}
    for name, start, end, expected in (("word", 0, 8, "Although"),
                                      ("sentence", 0, len(sample.split("\r")[0]), sample.split("\r")[0])):
        document.Range(start, end).Select()
        value, status = _word_selected_text(word, hwnd, root)
        checks[name] = status == "ok" and value == expected
    document.Range(0, 0).Select()
    checks["caret_not_read"] = _word_selected_text(word, hwnd, root) == ("", "empty")
    result = {"checks": checks, "success": all(checks.values()),
              "note": "Real Microsoft Word COM selected-range test, plus selectable PDF fixture export. PDF viewer mouse selection not covered."}
    (output / "word-selection-result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result))
    if not result["success"]:
        raise AssertionError("Word selected-range integration failed")
finally:
    if document is not None:
        document.Close(False)
    if word is not None:
        word.Quit(False)
