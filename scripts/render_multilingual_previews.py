"""Render genuine Qt panels with disposable profiles and bundled dictionary data."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont, QFontDatabase
from lingolite.storage import UserStore
from lingolite.models import LearnerProfile
from lingolite.panel import Popup
from lingolite.dialogs import SettingsDialog
from lingolite.sentences import LookupService
from lingolite.theme import apply_theme

app = QApplication([])
if not QFontDatabase.families():
    for name in ("segoeui.ttf", "msyh.ttc", "YuGothM.ttc"):
        QFontDatabase.addApplicationFont(str(Path("C:/Windows/Fonts") / name))
app.setFont(QFont("Segoe UI", 10))
apply_theme(app, "light", 35)
output = ROOT / "artifacts/v040-preview"
output.mkdir(parents=True, exist_ok=True)
store = UserStore(output / "user.sqlite3")
service = LookupService()
for name, native, learning, text in (("de-word", "zh", "de", "Haus"),
                                      ("de-reading", "zh", "de", "Das Haus ist größer als die Schule."),
                                      ("ja-word", "de", "ja", "学校"),
                                      ("zh-word", "ja", "zh", "语言")):
    store.set_profile(LearnerProfile(native_language=native, target_language=learning,
                                    explanation_language=learning))
    store.set("chinese_assistance", True)
    panel = Popup(store)
    panel.pin.setChecked(True)
    panel.set_result(service.lookup(text, native, "learning", learning))
    panel.show()
    app.processEvents()
    panel.resize_to_content()
    app.processEvents()
    panel.grab().save(str(output / (name + ".png")))
    panel.dismiss()
store.set_profile(LearnerProfile(native_language="zh", target_language="de", explanation_language="de"))

class Startup:
    def is_enabled(self): return False

dialog = SettingsDialog(store, lambda value: None, startup=Startup())
dialog.show()
app.processEvents()
dialog.grab().save(str(output / "settings.png"))
dialog.close()
store.close()
print(str(output))
