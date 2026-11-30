"""Disposable native text surface for manual cross-application capture tests.

Does not modify the clipboard itself. Drag or double-click; no hotkey required.
"""
import sys
from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit, QVBoxLayout, QWidget
from PySide6.QtGui import QFont
from PySide6.QtCore import QTimer

app = QApplication(sys.argv)
window = QWidget()
window.setWindowTitle("LingoLite Selection Fixture")
window.resize(780, 380)
layout = QVBoxLayout(window)
layout.addWidget(QLabel("Drag over a word or sentence, then release. Do not press a hotkey. Test content only."))
editor = QPlainTextEdit("curious\nwent\ntake off\nAlthough it was raining, she went for a walk.\nThe book that you lent me was very interesting.")
editor.setFont(QFont("Segoe UI", 16))
layout.addWidget(editor)
window.show()
editor.setFocus()
cursor = editor.textCursor()
editor.setTextCursor(cursor)
if "--self-test" in sys.argv or "--reading-self-test" in sys.argv:
    def select_sample(text):
        found = editor.document().find(text)
        if found.isNull():
            raise RuntimeError("Fixture text missing")
        window.activateWindow()
        editor.setFocus()
        editor.setTextCursor(found)
        # Standard accessibility selection notification, not a simulated global mouse gesture.
        import ctypes
        user = ctypes.WinDLL("user32")
        user.GetForegroundWindow.restype = ctypes.c_void_p
        user.NotifyWinEvent.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_long, ctypes.c_long]
        hwnd = int(window.winId())
        print(f"selection={text!r} foreground={user.GetForegroundWindow() == hwnd} "
              f"focus={editor.hasFocus()} matched={editor.textCursor().selectedText() == text}", flush=True)
        user.NotifyWinEvent(0x8014, hwnd, -4, 0)
    QTimer.singleShot(1800, lambda: select_sample("curious"))
    QTimer.singleShot(6000, lambda: select_sample("Although it was raining, she went for a walk."))
    if "--reading-self-test" in sys.argv:
        QTimer.singleShot(15000, lambda: select_sample("The book that you lent me was very interesting."))
        QTimer.singleShot(21000, app.quit)
    else:
        QTimer.singleShot(12000, app.quit)
sys.exit(app.exec())

