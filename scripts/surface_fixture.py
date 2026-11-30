"""Real top-level popup over a high-contrast QA window, not a desktop screenshot effect."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QApplication, QPushButton, QHBoxLayout, QVBoxLayout, QWidget
from lingolite.models import LookupResult
from lingolite.panel import Popup
from lingolite.storage import UserStore
from lingolite.theme import apply_theme

app = QApplication([])
store = UserStore(ROOT / "artifacts/surface-fixture.sqlite3")
panel = Popup(store)
panel.pin.setChecked(True)
panel.set_result(LookupResult("This reference manual is addressed to application developers.", kind="sentence",
                             translation="本参考手册面向应用开发人员。"))
class Background(QWidget):
    def paintEvent(self, event):
        p = QPainter(self)
        for x in range(0, self.width(), 20):
            for y in range(0, self.height(), 20):
                p.fillRect(x, y, 20, 20, QColor("#ec45ae" if (x+y)//20 % 2 else "#30c8ca"))
    def moveEvent(self, event):
        place()
    def closeEvent(self, event):
        panel.hide()
        app.quit()

def place():
    if background.isVisible():
        panel.move(background.x() + 110, background.y() + 140)

def theme(mode):
    apply_theme(app, mode, 35)
    panel.hide()
    place()
    panel.show()

background = Background()
background.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
background.setWindowTitle("LingoLite Corner QA")
background.resize(680, 540)
background.move(140, 140)
layout = QVBoxLayout(background)
controls = QHBoxLayout()
for name, mode in (("浅色", "light"), ("深色", "dark")):
    button = QPushButton(name)
    button.clicked.connect(lambda checked=False, mode=mode: theme(mode))
    controls.addWidget(button)
layout.addLayout(controls)
layout.addStretch()
background.show()
theme("light")
QTimer.singleShot(1000, place)
if "--verify" in sys.argv:
    import json
    results = []
    def capture(mode):
        origin = background.mapToGlobal(QPoint(0, 0))
        pix = background.screen().grabWindow(0, origin.x(), origin.y(), background.width(), background.height())
        image = pix.toImage()
        ratio = pix.devicePixelRatio()
        offset = panel.mapToGlobal(QPoint(0, 0)) - origin
        samples = []
        for x, y in ((2, 2), (panel.width()-3, 2), (2, panel.height()-3), (panel.width()-3, panel.height()-3)):
            bx, by = offset.x()+x, offset.y()+y
            expected = QColor("#ec45ae" if (bx//20+by//20) % 2 else "#30c8ca")
            actual = image.pixelColor(round(bx*ratio), round(by*ratio))
            samples.append({"expected": expected.name(), "actual": actual.name(),
                            "ok": max(abs(actual.red()-expected.red()), abs(actual.green()-expected.green()), abs(actual.blue()-expected.blue())) <= 4})
        target = ROOT / f"artifacts/v032-desktop-corners-{mode}.png"
        pix.save(str(target))
        results.append({"theme": mode, "pixel_ratio": ratio, "corners": samples, "success": all(s["ok"] for s in samples)})
        menu = QApplication.activePopupWidget()
        if menu is not None:
            menu_samples = []
            offset = menu.mapToGlobal(QPoint(0, 0)) - origin
            for x, y in ((1, 1), (menu.width()-2, 1), (1, menu.height()-2), (menu.width()-2, menu.height()-2)):
                bx, by = offset.x()+x, offset.y()+y
                expected = QColor("#ec45ae" if (bx//20+by//20) % 2 else "#30c8ca")
                actual = image.pixelColor(round(bx*ratio), round(by*ratio))
                menu_samples.append({"expected": expected.name(), "actual": actual.name(), "ok": actual == expected})
            results[-1]["menu_corners"] = menu_samples
            results[-1]["success"] &= all(s["ok"] for s in menu_samples)
    def menu_at_side():
        panel.open_menu(background.mapToGlobal(QPoint(470, 270)))
    def dark_stage():
        menu = QApplication.activePopupWidget()
        if menu:
            menu.close()
        theme("dark")
    if "--menu" in sys.argv:
        QTimer.singleShot(700, menu_at_side)
        QTimer.singleShot(1800, dark_stage)
        QTimer.singleShot(2200, menu_at_side)
    QTimer.singleShot(1600, lambda: capture("light"))
    QTimer.singleShot(1800, lambda: theme("dark"))
    QTimer.singleShot(3000, lambda: capture("dark"))
    def finish():
        menu = QApplication.activePopupWidget()
        if menu:
            menu.close()
        result = {"success": len(results)==2 and all(r["success"] for r in results), "results": results,
                  "method": "Actual desktop pixels over a topmost checkerboard; not QWidget.grab or a window-region check."}
        (ROOT / "artifacts/v032-desktop-corners.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
        background.close()
    QTimer.singleShot(3300, finish)
app.aboutToQuit.connect(store.close)
sys.exit(app.exec())
