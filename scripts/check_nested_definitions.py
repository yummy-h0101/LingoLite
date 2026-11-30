"""Exercise actual QLabel links and the back button without desktop or clipboard access."""
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lingolite.models import LookupResult, ReadingGuide
from lingolite.panel import Popup
from lingolite.storage import UserStore
from lingolite.theme import apply_theme


def click_word(widget, term):
    hovered = [""]
    def track(href):
        hovered[0] = href
    widget.linkHovered.connect(track)
    try:
        for y in range(5, widget.height(), 6):
            for x in range(3, widget.width(), 5):
                point = QPoint(x, y)
                QTest.mouseMove(widget, point)
                app.processEvents()
                if f":{term}#" in hovered[0] or f"word:{term}#" in hovered[0]:
                    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=point)
                    QTest.qWait(30)
                    return
    finally:
        widget.linkHovered.disconnect(track)
    raise AssertionError(f"Link for {term} was not reachable by mouse")


app = QApplication([])
# The headless Qt plugin does not discover Windows fonts automatically.
for name in ("segoeui.ttf", "msyh.ttc"):
    font = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / name
    if font.is_file():
        QFontDatabase.addApplicationFont(str(font))
app.setFont(QFont("Segoe UI", 10))
output = ROOT / "artifacts"
output.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix="nested-", dir=ROOT / ".tmp") as temporary:
    store = UserStore(Path(temporary) / "user.sqlite3")
    store.set("chinese_assistance", True)
    panel = Popup(store)
    panel.pin.setChecked(True)
    source = "There are numerous useful expressions."
    checks = []
    for mode in ("light", "dark"):
        apply_theme(app, mode)
        panel.set_result(LookupResult(source, kind="sentence", view="english", reading_guide=ReadingGuide()))
        panel.show()
        app.processEvents()
        click_word(panel.definition, "numerous")
        assert panel.gloss_term.text() == "numerous"
        click_word(panel.gloss_definition, "amount")
        assert panel.gloss_term.text() == "amount" and len(panel.trail.pages) == 2
        panel.grab().save(str(output / f"nested-definitions-{mode}.png"))
        QTest.mouseClick(panel.gloss_back, Qt.MouseButton.LeftButton)
        QTest.qWait(30)
        assert panel.gloss_term.text() == "numerous" and "background-color:" in panel.gloss_definition.text()
        assert not panel.gloss_hint.isHidden() and ("众多" in panel.gloss_hint.text() or "许多" in panel.gloss_hint.text())
        panel.grab().save(str(output / f"nested-definitions-back-{mode}.png"))
        QTest.mouseClick(panel.gloss_back, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert panel.inline_gloss.isHidden() and not panel.trail.pages
        checks.append({"theme": mode, "nested_click": True, "back_button": True, "original_preserved": panel.result.source_text == source})
    panel.dismiss()
    panel.deleteLater()
    store.close()
print(json.dumps({"success": True, "checks": checks}, indent=2))
